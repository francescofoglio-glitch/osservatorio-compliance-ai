"""Validazione delle notizie contro lo schema (CLAUDE.md, sezione 3)."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from . import impatto
from .pulizia import contiene_trattini_lunghi, valida_url

_PERCORSO_SCHEMA = Path(__file__).with_name("schema_notizia.json")
_VALIDATORE = Draft202012Validator(json.loads(_PERCORSO_SCHEMA.read_text(encoding="utf-8")))

_CAMPI_TESTUALI = ("titolo", "sintesi", "perche_conta", "nota")


def errori_notizia(notizia):
    """Restituisce l'elenco (vuoto se valida) degli errori di una notizia.

    Oltre allo schema controlla: URL delle fonti, livello coerente con i
    cinque punteggi, assenza di trattini lunghi nei testi, e la regola
    per cui l'azione è ammessa solo con confidenza non bassa.
    """
    errori = [
        f"{'/'.join(str(p) for p in e.absolute_path) or '(radice)'}: {e.message}"
        for e in sorted(_VALIDATORE.iter_errors(notizia), key=lambda e: list(e.absolute_path))
    ]
    if errori:
        return errori

    for fonte in notizia["fonti"]:
        if valida_url(fonte["url"]) is None:
            errori.append(f"fonti: URL non accettabile ({fonte['url']})")

    criteri = notizia["impatto"]["criteri"]
    atteso = impatto.livello(criteri)
    if notizia["impatto"]["livello"] != atteso:
        errori.append(
            f"impatto/livello: è {notizia['impatto']['livello']} ma i criteri danno {atteso}"
        )

    for campo in _CAMPI_TESTUALI:
        if contiene_trattini_lunghi(notizia.get(campo, "")):
            errori.append(f"{campo}: contiene trattini lunghi")
    azione = notizia.get("azione")
    if azione:
        for campo in ("testo", "scadenza"):
            if contiene_trattini_lunghi(azione.get(campo, "")):
                errori.append(f"azione/{campo}: contiene trattini lunghi")
        if notizia["confidenza"] == "bassa":
            errori.append("azione: non ammessa con confidenza bassa")

    return errori


def valida_notizia(notizia):
    """Solleva ValueError se la notizia non è valida."""
    errori = errori_notizia(notizia)
    if errori:
        raise ValueError("; ".join(errori))
    return notizia
