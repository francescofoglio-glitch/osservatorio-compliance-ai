"""Override manuali (CLAUDE.md, sezione 6).

Si applicano a ogni esecuzione e non vengono mai sovrascritti. Una
correzione non valida viene ignorata e segnalata, senza fermare la pipeline.
"""

import copy
from pathlib import Path

import yaml

from . import schema

CAMPI_CORREGGIBILI = ("titolo", "sintesi", "perche_conta", "azione", "correlate", "nota", "evidenza")
STATI_AMMESSI = ("verificata", "nascosta")


def carica_overrides(percorso):
    p = Path(percorso)
    if not p.exists():
        return {}
    dati = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return dati.get("notizie") or {}


def applica_override(notizia, override):
    """Restituisce (notizia_modificata, errori). L'originale non cambia."""
    if not override:
        return notizia, []
    nuova = copy.deepcopy(notizia)

    stato = override.get("stato")
    if stato is not None:
        if stato not in STATI_AMMESSI:
            return notizia, [f"{notizia['id']}: stato {stato!r} non ammesso"]
        nuova["stato"] = stato
        if stato == "verificata":
            nuova.pop("da_verificare_prima", None)
    for campo in CAMPI_CORREGGIBILI:
        if campo in override:
            nuova[campo] = override[campo]

    errori = schema.errori_notizia(nuova)
    if errori:
        return notizia, [f"{notizia['id']}: override ignorato ({'; '.join(errori)})"]
    return nuova, []


def correzioni_pubblicate(overrides):
    """Elenco per la pagina "Correzioni": solo gli override con data e motivo."""
    righe = []
    for id_, ov in overrides.items():
        c = (ov or {}).get("correzione")
        if c and c.get("data") and c.get("motivo"):
            righe.append({"id": id_, "data": str(c["data"]), "motivo": c["motivo"]})
    return sorted(righe, key=lambda r: r["data"], reverse=True)
