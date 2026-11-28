"""Controlli prima di ogni merge (CLAUDE.md, sezione 9).

    python -m pipeline.controlli

1. nessun trattino lungo (em dash, en dash) in dati, sito, documenti e fonti;
2. ogni notizia di data/latest.json e dell'archivio è valida rispetto allo schema.
Esce con codice 1 se trova un problema.
"""

import json
import sys
from pathlib import Path

from . import schema
from .pulizia import contiene_trattini_lunghi

ESTENSIONI = {".json", ".html", ".css", ".js", ".md", ".yaml", ".yml", ".xml", ".txt"}
CARTELLE = ("data", "site", "docs")
FILE = ("sources.yaml",)  # CLAUDE.md è escluso: la regola 9 cita i due caratteri


def file_con_trattini(radice="."):
    radice = Path(radice)
    candidati = [radice / f for f in FILE]
    for c in CARTELLE:
        base = radice / c
        if base.exists():
            candidati += [p for p in base.rglob("*") if p.is_file() and p.suffix in ESTENSIONI]
    return [
        str(p.relative_to(radice))
        for p in candidati
        if p.exists() and contiene_trattini_lunghi(p.read_text(encoding="utf-8", errors="ignore"))
    ]


def errori_dati(radice="."):
    radice = Path(radice)
    percorsi = [radice / "data" / "latest.json", *sorted((radice / "data" / "news").glob("*.json"))]
    errori = []
    for p in percorsi:
        if not p.exists():
            continue
        contenuto = json.loads(p.read_text(encoding="utf-8"))
        for n in contenuto.get("notizie", []):
            for e in schema.errori_notizia(n):
                errori.append(f"{p.name} {n.get('id', '?')}: {e}")
    return errori


def principale(radice="."):
    problemi = [f"trattini lunghi in {f}" for f in file_con_trattini(radice)] + errori_dati(radice)
    for p in problemi:
        print(p, file=sys.stderr)
    print("Controlli superati." if not problemi else f"{len(problemi)} problemi.")
    return 1 if problemi else 0


if __name__ == "__main__":
    sys.exit(principale())
