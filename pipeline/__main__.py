"""Punto d'ingresso: python -m pipeline --dry-run

In --dry-run non si usa la rete né i modelli: i feed vengono letti da
tests/fixtures/feeds e le risposte del modello da tests/fixtures/risposte_modello.json.
"""

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import cache, dati, llm, overrides, raccolta
from .costi import Budget
from .esegui import esegui


def _config(percorso):
    return yaml.safe_load(Path(percorso).read_text(encoding="utf-8"))


def principale(argv=None):
    ap = argparse.ArgumentParser(prog="pipeline")
    ap.add_argument("--dry-run", action="store_true", help="nessuna rete, nessun modello, dati di prova")
    ap.add_argument("--ora", help="data e ora UTC fissate, formato AAAA-MM-GGTHH:MM:SSZ (per i test)")
    ap.add_argument("--output", default="data")
    ap.add_argument("--fonti", default="sources.yaml")
    ap.add_argument("--config", default="pipeline/config.yaml")
    ap.add_argument("--overrides", default="data/overrides.yaml")
    ap.add_argument("--fixtures", default="tests/fixtures")
    args = ap.parse_args(argv)

    ora = args.ora or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cfg = _config(args.config)
    if not args.dry_run:
        return reale(args, cfg, ora)
    fixtures = Path(args.fixtures)

    fonti = raccolta.carica_fonti(args.fonti)
    voci, errori_raccolta = [], []
    for fonte in fonti:
        percorso = fixtures / "feeds" / f"{fonte['id']}.xml"
        if not percorso.exists():
            continue  # nessun dato di prova per questa fonte
        try:
            voci.extend(
                raccolta.voci_da_feed(
                    percorso.read_bytes(), fonte, ora, cfg["raccolta"]["max_voci_per_fonte"]
                )
            )
        except Exception as e:
            errori_raccolta.append({"fonte": fonte["id"], "errore": f"{type(e).__name__}: {e}"})

    modello = llm.ModelloProva(fixtures / "risposte_modello.json")
    risultato = esegui(voci, modello, overrides.carica_overrides(args.overrides))
    scritti = dati.scrivi(args.output, risultato, ora, prova=True)

    r = risultato["riepilogo"]
    print(
        f"Dry-run: {r['raccolte']} voci raccolte, {r['non_pertinenti']} non pertinenti, "
        f"{r['classificate']} classificate, {r['pubblicate']} pubblicate, {r['nascoste']} nascoste, "
        f"{r['scartate']} scartate, {r['da_rivedere']} da rivedere. "
        f"Chiamate ai modelli: 0. Costo: 0,00 EUR."
    )
    for e in errori_raccolta + [{"fonte": "override", "errore": x} for x in risultato["errori"]]:
        print(f"Avviso ({e['fonte']}): {e['errore']}", file=sys.stderr)
    print(f"Scritti: data/latest.json ({scritti['latest']} notizie), archivi {', '.join(scritti['mesi'])}")
    return 0


def _riassunto(righe):
    """Stampa il riepilogo e, in GitHub Actions, lo aggiunge al riepilogo dell'esecuzione."""
    testo = "\n".join(righe)
    print(testo)
    percorso = os.environ.get("GITHUB_STEP_SUMMARY")
    if percorso:
        with open(percorso, "a", encoding="utf-8") as f:
            f.write("### Pipeline Osservatorio Compliance AI\n\n" + "\n".join(f"- {r}" for r in righe) + "\n")


def reale(args, cfg, ora):
    """Esecuzione quotidiana: rete, modelli Anthropic, tetto di spesa, scrittura dei dati."""
    chiave = os.environ.get("ANTHROPIC_API_KEY")
    if not chiave:
        print("Manca ANTHROPIC_API_KEY: nelle Actions va nei secret del repository.", file=sys.stderr)
        return 2
    import anthropic

    cartella = Path(args.output)
    b = cfg["budget"]
    budget = Budget(cartella / "costi.json", ora[:10], b["tetto_giornaliero_eur"], b["mensile_eur"], b.get("margine_picchi", 0.1))
    modello = llm_anthropic(anthropic.Anthropic(max_retries=2, timeout=120.0), budget, cfg.get("modelli"))

    ua, rac = cfg["raccolta"]["user_agent"], cfg["raccolta"]
    fonti = raccolta.carica_fonti(args.fonti)
    voci, errori_raccolta = raccolta.raccogli(
        fonti, lambda url: raccolta.scarica(url, ua, rac["timeout_secondi"]), ua, ora,
        pausa=rac["pausa_tra_richieste_secondi"], max_voci=rac["max_voci_per_fonte"],
    )
    limite = (datetime.strptime(ora, "%Y-%m-%dT%H:%M:%SZ") - timedelta(days=rac.get("giorni_max", 30))).strftime("%Y-%m-%dT%H:%M:%SZ")
    voci = [v for v in voci if v["pubblicata"] >= limite]

    archivio, scartate_ids = cache.carica_archivio(cartella)
    stato = cache.StatoPipeline(cartella / "cache_pipeline.json")
    try:
        risultato = esegui(voci, modello, overrides.carica_overrides(args.overrides), cache=archivio,
                           visti=stato.ids_visti() | scartate_ids)
    finally:
        budget.salva()  # il consumo si registra anche se la pipeline si ferma con un errore
    dati.scrivi(cartella, risultato, ora, prova=False)
    stato.aggiorna(risultato, ora[:10])
    stato.salva()

    r = risultato["riepilogo"]
    righe = [
        f"{len(fonti)} fonti attive, {len(errori_raccolta)} con errori, {r['raccolte']} voci raccolte negli ultimi {rac.get('giorni_max', 30)} giorni.",
        f"{r['non_pertinenti']} non pertinenti, {r['classificate']} classificate, {r['da_cache']} dalla cache, "
        f"{r['pubblicate']} pubblicate, {r['nascoste']} nascoste in attesa di verifica, {r['scartate']} scartate, {r['da_rivedere']} da rivedere.",
        budget.riepilogo(),
    ]
    righe += [f"Errore fonte {e['fonte']}: {e['errore']}" for e in errori_raccolta]
    righe += [f"Da rivedere {x['id']}: {x['motivo']}" for x in risultato["da_rivedere"]]
    righe += [f"Avviso: {x}" for x in risultato["errori"]]
    _riassunto(righe)
    if fonti and len(errori_raccolta) == len(fonti):
        print("Tutte le fonti sono in errore.", file=sys.stderr)
        return 1
    return 0


def llm_anthropic(client, budget, config):
    from .anthropic_llm import ModelloAnthropic
    return ModelloAnthropic(client, budget, config)


if __name__ == "__main__":
    sys.exit(principale())
