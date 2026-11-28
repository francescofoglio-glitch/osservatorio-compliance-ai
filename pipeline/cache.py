"""Stato della pipeline tra un'esecuzione e l'altra (CLAUDE.md, sezione 11, punto 2).

Evita di pagare due volte la stessa notizia: gli id già visti (non pertinenti,
scartate o da rivedere) e le notizie già classificate nell'archivio non vengono
rielaborati. data/cache_pipeline.json contiene solo ciò che non sta già
nell'archivio mensile.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

GIORNI_NON_PERTINENTI = 45


def _leggi(percorso, predefinito):
    p = Path(percorso)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else predefinito


def carica_archivio(cartella_dati):
    """Restituisce (notizie_per_id, id_scartati) letti da data/news/*.json."""
    notizie, scartate = {}, set()
    for f in sorted((Path(cartella_dati) / "news").glob("*.json")):
        d = _leggi(f, {})
        if d.get("prova"):
            continue  # i dati di prova non entrano mai nella cache reale
        notizie.update({n["id"]: n for n in d.get("notizie", [])})
        scartate.update(s["id"] for s in d.get("scartate", []))
    return notizie, scartate


class StatoPipeline:
    def __init__(self, percorso):
        self.percorso = Path(percorso)
        d = _leggi(self.percorso, {})
        self.non_pertinenti = dict(d.get("non_pertinenti", {}))   # id -> "AAAA-MM-GG"
        self.da_rivedere = dict(d.get("da_rivedere", {}))          # id -> {url, motivo, data}

    def ids_visti(self):
        return set(self.non_pertinenti) | set(self.da_rivedere)

    def aggiorna(self, risultato, oggi):
        for id_ in risultato.get("nuovi_non_pertinenti", []):
            self.non_pertinenti[id_] = oggi
        for r in risultato["da_rivedere"]:
            self.da_rivedere.setdefault(r["id"], {"url": r["url"], "motivo": r["motivo"], "data": oggi})
        limite = (datetime.strptime(oggi, "%Y-%m-%d") - timedelta(days=GIORNI_NON_PERTINENTI)).strftime("%Y-%m-%d")
        self.non_pertinenti = {k: v for k, v in self.non_pertinenti.items() if v >= limite}

    def salva(self):
        self.percorso.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.percorso.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"versione": 1, "non_pertinenti": self.non_pertinenti, "da_rivedere": self.da_rivedere},
                       ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        tmp.replace(self.percorso)
