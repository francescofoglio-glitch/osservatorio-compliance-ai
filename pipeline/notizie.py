"""Dalla risposta del modello alla notizia (CLAUDE.md, sezioni 2, 3, 3.1 e 11).

Il modello fornisce testi e cinque punteggi; il livello di impatto, le
regole su azione e confidenza e il blocco delle notizie delicate sono
applicati qui, nel codice.
"""

from . import impatto, schema
from .pulizia import valida_url

MOTIVO_SCARTO = "impatto 1 e confidenza bassa"


def costruisci_notizia(voce, risposta):
    """Restituisce (notizia, errori). `notizia` è None se la risposta non è valida."""
    fonti = [{"nome": voce["fonte_nome"], "url": voce["url"]}]
    primaria = risposta.get("fonte_primaria")
    if primaria and valida_url(primaria.get("url", "")):
        fonti.append({"nome": primaria["nome"], "url": valida_url(primaria["url"])})

    try:
        calcolo = impatto.calcola(
            risposta["criteri"],
            tipo=voce["tipo"],
            rimanda_a_ufficiale=bool(risposta.get("rimanda_a_ufficiale") or primaria),
        )
    except (KeyError, impatto.ErroreImpatto) as e:
        return None, [f"impatto: {e}"]

    confidenza = risposta.get("confidenza", "bassa")
    notizia = {
        "id": voce["id"],
        "pubblicata": voce["pubblicata"],
        "raccolta": voce["raccolta"],
        "titolo": risposta.get("titolo", ""),
        "sintesi": risposta.get("sintesi", ""),
        "perche_conta": risposta.get("perche_conta", ""),
        "categoria": risposta.get("categoria"),
        "giurisdizioni": risposta.get("giurisdizioni") or [voce["giurisdizione"]],
        "tipo": voce["tipo"],
        "fonti": fonti,
        "impatto": {
            "criteri": calcolo["criteri"],
            "livello": calcolo["livello"],
            "nota": risposta.get("nota_impatto", ""),
        },
        "confidenza": confidenza,
        "correlate": [],
        "stato": "automatica",
        "evidenza": False,
        "nota": "",
    }
    # Regola 4 e 6: l'azione c'è solo se la fonte la indica e la confidenza non è bassa.
    azione = risposta.get("azione")
    if azione and confidenza != "bassa":
        notizia["azione"] = {"testo": azione["testo"], "scadenza": azione.get("scadenza", "")}

    # Sezione 11, punto 4: notizie delicate nascoste finché l'autore non le verifica.
    if risposta.get("da_verificare_prima") or calcolo["livello"] == 5:
        notizia["da_verificare_prima"] = True
        notizia["stato"] = "nascosta"

    errori = schema.errori_notizia(notizia)
    if errori:
        return None, errori
    return notizia, []


def e_scartata(notizia):
    """Livello 1 con confidenza bassa: non si pubblica, resta in archivio."""
    return notizia["impatto"]["livello"] == 1 and notizia["confidenza"] == "bassa"
