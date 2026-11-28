import copy

import pytest

from pipeline import impatto, schema


def notizia_valida():
    criteri = {"giuridico": 3, "soggetti": 2, "urgenza": 2, "fonte": 3, "novita": 1}
    return {
        "id": "3f2a9c1d5e7b8a60",
        "pubblicata": "2026-11-25T08:30:00Z",
        "raccolta": "2026-11-25T09:10:00Z",
        "titolo": "Il Garante pubblica una guida sull'uso dell'AI nei luoghi di lavoro",
        "sintesi": "Il Garante descrive come trattare i dati dei lavoratori con strumenti di AI. Indica le basi giuridiche e le cautele.",
        "perche_conta": "Chi usa strumenti di AI su dati dei dipendenti deve rivedere informative e valutazioni d'impatto.",
        "azione": {"testo": "Verificare le informative ai lavoratori.", "scadenza": "entro il 31 gennaio 2027"},
        "categoria": "privacy",
        "giurisdizioni": ["Italia"],
        "tipo": "ufficiale",
        "fonti": [{"nome": "Garante privacy", "url": "https://www.garanteprivacy.it/home/docweb/-/docweb-display/docweb/1"}],
        "impatto": {"criteri": criteri, "livello": impatto.livello(criteri), "nota": "Indica obblighi per molti titolari, con una data."},
        "confidenza": "alta",
        "correlate": [],
        "stato": "automatica",
        "evidenza": False,
        "nota": "",
    }


def test_notizia_valida():
    assert schema.errori_notizia(notizia_valida()) == []
    assert schema.valida_notizia(notizia_valida())


def test_campo_obbligatorio_mancante():
    n = notizia_valida()
    del n["perche_conta"]
    assert any("perche_conta" in e for e in schema.errori_notizia(n))


def test_campo_sconosciuto_rifiutato():
    n = notizia_valida()
    n["rilevanza"] = 5
    assert schema.errori_notizia(n)


@pytest.mark.parametrize(
    "campo,valore",
    [("titolo", "x" * 111), ("sintesi", "x" * 321), ("perche_conta", "x" * 221)],
)
def test_limiti_di_lunghezza(campo, valore):
    n = notizia_valida()
    n[campo] = valore
    assert schema.errori_notizia(n)


def test_nota_impatto_max_160():
    n = notizia_valida()
    n["impatto"]["nota"] = "x" * 161
    assert schema.errori_notizia(n)


@pytest.mark.parametrize(
    "campo,valore",
    [
        ("categoria", "gossip"),
        ("tipo", "blog"),
        ("confidenza", "altissima"),
        ("stato", "pubblicata"),
        ("giurisdizioni", ["Marte"]),
        ("giurisdizioni", []),
    ],
)
def test_valori_fuori_elenco(campo, valore):
    n = notizia_valida()
    n[campo] = valore
    assert schema.errori_notizia(n)


def test_fonte_obbligatoria():
    n = notizia_valida()
    n["fonti"] = []
    assert schema.errori_notizia(n)


def test_url_fonte_non_sicuro_rifiutato():
    n = notizia_valida()
    n["fonti"][0]["url"] = "http://127.0.0.1/segreto"
    assert any("URL" in e for e in schema.errori_notizia(n))


def test_livello_incoerente_con_i_criteri():
    n = notizia_valida()
    n["impatto"]["livello"] = 1
    assert any("livello" in e for e in schema.errori_notizia(n))


def test_criterio_fuori_scala():
    n = notizia_valida()
    n["impatto"]["criteri"]["urgenza"] = 4
    assert schema.errori_notizia(n)


@pytest.mark.parametrize("campo", ["titolo", "sintesi", "perche_conta"])
def test_trattini_lunghi_rifiutati(campo):
    n = notizia_valida()
    n[campo] = "prima — dopo"
    assert any("trattini" in e for e in schema.errori_notizia(n))


def test_trattini_lunghi_nell_azione():
    n = notizia_valida()
    n["azione"]["testo"] = "a – b"
    assert any("trattini" in e for e in schema.errori_notizia(n))


def test_azione_non_ammessa_con_confidenza_bassa():
    n = notizia_valida()
    n["confidenza"] = "bassa"
    assert any("azione" in e for e in schema.errori_notizia(n))


def test_senza_azione_con_confidenza_bassa_e_valida():
    n = notizia_valida()
    n["confidenza"] = "bassa"
    del n["azione"]
    assert schema.errori_notizia(n) == []


def test_valida_notizia_solleva():
    n = notizia_valida()
    n["id"] = "non esadecimale"
    with pytest.raises(ValueError):
        schema.valida_notizia(n)


def test_la_funzione_non_modifica_l_input():
    n = notizia_valida()
    copia = copy.deepcopy(n)
    schema.errori_notizia(n)
    assert n == copia
