"""Punto d'ingresso: python -m pipeline --dry-run

In --dry-run non si usa la rete né i modelli: i feed vengono letti da
tests/fixtures/feeds e le risposte del modello da tests/fixtures/risposte_modello.json.
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import dati, llm, overrides, raccolta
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

    if not args.dry_run:
        print("La modalità reale richiede i modelli (fase 2). Usare --dry-run.", file=sys.stderr)
        return 2

    ora = args.ora or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cfg = _config(args.config)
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


if __name__ == "__main__":
    sys.exit(principale())
