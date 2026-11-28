"""Scrittura dei dati (CLAUDE.md, sezione 3).

data/latest.json: ultimi 90 giorni, senza le notizie nascoste, usato dal sito.
data/news/AAAA-MM.json: archivio mensile, con le scartate e le nascoste.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

GIORNI_LATEST = 90


def _scrivi_json(percorso, dati):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    tmp = percorso.with_suffix(percorso.suffix + ".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(percorso)  # scrittura atomica: un errore non lascia file a metà


def _analizza(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def scrivi(cartella, risultato, ora_iso, prova=False):
    cartella = Path(cartella)
    ora = _analizza(ora_iso)
    limite = ora - timedelta(days=GIORNI_LATEST)

    visibili = [
        n for n in risultato["notizie"]
        if n["stato"] != "nascosta" and _analizza(n["pubblicata"]) >= limite
    ]
    _scrivi_json(
        cartella / "latest.json",
        {"generato": ora_iso, "prova": prova, "notizie": visibili},
    )

    per_mese = {}
    for n in risultato.get("archivio", risultato["notizie"]):
        per_mese.setdefault(n["pubblicata"][:7], {"notizie": [], "scartate": []})["notizie"].append(n)
    mese_corrente = ora_iso[:7]
    per_mese.setdefault(mese_corrente, {"notizie": [], "scartate": []})["scartate"] = risultato["scartate"]

    for mese, contenuto in per_mese.items():
        percorso = cartella / "news" / f"{mese}.json"
        notizie = {n["id"]: n for n in contenuto["notizie"]}
        scartate = {s["id"]: s for s in contenuto["scartate"]}
        esistente = json.loads(percorso.read_text(encoding="utf-8")) if percorso.exists() else {}
        if not prova and esistente and not esistente.get("prova"):  # in esecuzione reale si unisce all'archivio; i dati di prova no
            notizie = {**{n["id"]: n for n in esistente.get("notizie", [])}, **notizie}
            scartate = {**{s["id"]: s for s in esistente.get("scartate", [])}, **scartate}
        _scrivi_json(
            percorso,
            {
                "mese": mese,
                "generato": ora_iso,
                "prova": prova,
                "notizie": sorted(notizie.values(), key=lambda n: n["pubblicata"], reverse=True),
                "scartate": list(scartate.values()),
            },
        )
    return {"latest": len(visibili), "mesi": sorted(per_mese)}
