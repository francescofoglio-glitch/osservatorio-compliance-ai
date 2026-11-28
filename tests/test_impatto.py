import pytest

from pipeline import impatto

TUTTI = lambda v: {k: v for k in impatto.PESI}


def test_pesi_sommano_cento():
    assert sum(impatto.PESI.values()) == 100


def test_pesi_come_da_specifica():
    assert impatto.PESI == {"giuridico": 30, "soggetti": 25, "urgenza": 20, "fonte": 15, "novita": 10}


def test_punteggio_minimo_e_massimo():
    assert impatto.punteggio(TUTTI(0)) == 0
    assert impatto.punteggio(TUTTI(3)) == 1


@pytest.mark.parametrize(
    "valore,atteso",
    [(0, 1), (1, 2), (2, 4), (3, 5)],
)
def test_livello_con_criteri_uniformi(valore, atteso):
    # 1/3 = 0,333 -> livello 2; 2/3 = 0,667 -> livello 4
    assert impatto.livello(TUTTI(valore)) == atteso


@pytest.mark.parametrize(
    "p300,atteso",
    [(0, 1), (59, 1), (60, 2), (119, 2), (120, 3), (179, 3), (180, 4), (239, 4), (240, 5), (300, 5)],
)
def test_soglie_esatte(monkeypatch, p300, atteso):
    monkeypatch.setattr(impatto, "punteggio_300", lambda criteri: p300)
    assert impatto.livello(TUTTI(0)) == atteso


def test_soglia_esatta_al_limite_con_criteri_reali():
    # 30*2 = 60 -> esattamente 0,2 -> livello 2 (sotto 0,2 sarebbe 1)
    criteri = {"giuridico": 2, "soggetti": 0, "urgenza": 0, "fonte": 0, "novita": 0}
    assert impatto.punteggio_300(criteri) == 60
    assert impatto.livello(criteri) == 2
    # 25*2 + 10 = 60 non è raggiungibile con interi diversi; controllo 59
    criteri = {"giuridico": 1, "soggetti": 1, "urgenza": 0, "fonte": 0, "novita": 0}
    assert impatto.punteggio_300(criteri) == 55
    assert impatto.livello(criteri) == 1


def test_etichette():
    assert [impatto.etichetta(n) for n in range(1, 6)] == [
        "Marginale", "Da monitorare", "Rilevante", "Alto", "Critico",
    ]


def test_criteri_mancanti():
    with pytest.raises(impatto.ErroreImpatto):
        impatto.livello({"giuridico": 3})


def test_criteri_in_piu():
    criteri = TUTTI(1)
    criteri["altro"] = 1
    with pytest.raises(impatto.ErroreImpatto):
        impatto.livello(criteri)


@pytest.mark.parametrize("valore", [-1, 4, 1.5, "2", True, None])
def test_valori_fuori_scala(valore):
    criteri = TUTTI(1)
    criteri["urgenza"] = valore
    with pytest.raises(impatto.ErroreImpatto):
        impatto.livello(criteri)


def test_stampa_senza_ufficiale_tetto_due_su_fonte():
    criteri = TUTTI(3)
    risultato = impatto.applica_regole(criteri, "stampa", rimanda_a_ufficiale=False)
    assert risultato["fonte"] == 2
    assert criteri["fonte"] == 3  # l'originale non cambia


def test_commento_senza_ufficiale_tetto_due_su_fonte():
    assert impatto.applica_regole(TUTTI(3), "commento", False)["fonte"] == 2


def test_stampa_con_ufficiale_nessun_tetto():
    assert impatto.applica_regole(TUTTI(3), "stampa", True)["fonte"] == 3


def test_ufficiale_nessun_tetto():
    assert impatto.applica_regole(TUTTI(3), "ufficiale", False)["fonte"] == 3


def test_calcola_restituisce_tutto():
    r = impatto.calcola(TUTTI(3), tipo="stampa", rimanda_a_ufficiale=False)
    assert r["criteri"]["fonte"] == 2
    assert r["livello"] == 5  # 285/300 = 0,95
    assert r["etichetta"] == "Critico"
    assert r["versione_metodo"] == impatto.VERSIONE_METODO
