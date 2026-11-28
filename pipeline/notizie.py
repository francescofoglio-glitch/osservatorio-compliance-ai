"""Dalla risposta del modello alla notizia (CLAUDE.md, sezioni 2, 3, 3.1 e 11).

Il modello fornisce testi e cinque punteggi; il livello di impatto, le
regole su azione e confidenza e il blocco delle notizie delicate sono
applicati qui, nel codice.
"""

from urllib.parse import urlsplit

from . import impatto, schema
from .pulizia import valida_url

MOTIVO_SCARTO = "impatto 1 e confidenza bassa"


def costruisci_notizia(voce, risposta):
    """Restituisce (notizia, errori). `notizia` è None se la risposta non è valida."""
    fonti = [{"nome": voce["fonte_nome"], "url": voce["url"]}]
    primaria = risposta.get("fonte_primaria")
    url_primaria = valida_url(primaria.get("url", "")) if primaria else None
    # La fonte primaria deve essere un link presente nel testo raccolto: mai un URL inventato.
    if url_primaria and "collegamenti" in voce and url_primaria not in voce["collegamenti"]:
        url_primaria = None
    if url_primaria and url_primaria != voce["url"]:
        nome = primaria.get("nome") or urlsplit(url_primaria).hostname
        fonti.append({"nome": nome, "url": url_primaria})
    else:
        primaria = None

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

    # Sezione 11, punto 4: notizie delicate nascoste finché l'autore non le verifica:
    # sentenze, provvedimenti sanzionatori, norme appena pubblicate, impatto Critico,
    # stampa o commento che attribuiscono un obbligo di legge.
    delicata = (
        risposta.get("delicata")
        or risposta.get("da_verificare_prima")
        or notizia["categoria"] == "giurisprudenza"
        or calcolo["livello"] == 5
        or (voce["tipo"] in impatto.TIPI_SENZA_FONTE_PRIMARIA and risposta.get("attribuisce_obbligo"))
    )
    if delicata:
        notizia["da_verificare_prima"] = True
        notizia["stato"] = "nascosta"

    errori = schema.errori_notizia(notizia)
    if errori:
        return None, errori
    return notizia, []


def e_scartata(notizia):
    """Livello 1 con confidenza bassa: non si pubblica, resta in archivio."""
    return notizia["impatto"]["livello"] == 1 and notizia["confidenza"] == "bassa"
