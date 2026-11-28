import json
from pathlib import Path

import pytest

from pipeline import costi
from pipeline.deduplica import id_da_url
from pipeline.esegui import esegui
from pipeline.llm import ErroreModello
from pipeline.notizie import costruisci_notizia

RISPOSTA = {
    "pertinente": True, "categoria": "privacy", "giurisdizioni": ["Italia"], "titolo": "Titolo di prova",
    "sintesi": "Sintesi di prova.", "perche_conta": "Perché conta, di prova.",
    "criteri": {"giuridico": 2, "soggetti": 2, "urgenza": 1, "fonte": 3, "novita": 1}, "nota_impatto": "Nota.",
    "confidenza": "alta", "delicata": False,
}


def voce(i, **kw):
    v = {"fonte_nome": "Fonte", "tipo": "ufficiale", "giurisdizione": "Italia", "titolo": f"Argomento numero {i} diverso {'x'*i}",
         "testo": "t", "url": f"https://example.org/p/{i}", "pubblicata": "2026-11-27T10:00:00Z",
         "raccolta": "2026-11-28T09:00:00Z", "collegamenti": []}
    v.update(kw)
    return v


class Finto:
    def __init__(self, risposte=None, pertinente=True, blocca_dopo=None, errore_prefiltro=None):
        self.risposte = risposte or {}
        self.pertinente = pertinente
        self.blocca_dopo = blocca_dopo
        self.errore_prefiltro = errore_prefiltro
        self.chiamate_classifica = []
        self.chiamate_prefiltro = 0

    def prefiltro_lotto(self, voci):
        self.chiamate_prefiltro += len(voci)
        if self.errore_prefiltro:
            raise self.errore_prefiltro
        return [{"pertinente": self.pertinente, "categoria": None} for _ in voci]

    def classifica(self, v, errori=None):
        self.chiamate_classifica.append((v["url"], errori))
        if self.blocca_dopo is not None and len([c for c in self.chiamate_classifica if c[1] is None]) > self.blocca_dopo:
            raise costi.BudgetEsaurito("tetto")
        r = self.risposte.get(v["url"], RISPOSTA)
        if callable(r):
            return r(errori)
        if isinstance(r, Exception):
            raise r
        return dict(r)


def test_flusso_base():
    r = esegui([voce(1), voce(2)], Finto())
    assert r["riepilogo"]["classificate"] == 2 and r["riepilogo"]["pubblicate"] == 2
    assert len(r["archivio"]) == 2


def test_non_pertinenti_si_ricordano_e_non_si_classificano():
    m = Finto(pertinente=False)
    r = esegui([voce(1), voce(2)], m)
    assert r["riepilogo"]["non_pertinenti"] == 2 and m.chiamate_classifica == []
    assert sorted(r["nuovi_non_pertinenti"]) == sorted(id_da_url(f"https://example.org/p/{i}") for i in (1, 2))


def test_voci_gia_viste_non_costano_niente():
    m = Finto()
    visti = {id_da_url("https://example.org/p/1")}
    r = esegui([voce(1), voce(2)], m, visti=visti)
    assert m.chiamate_prefiltro == 1 and len(m.chiamate_classifica) == 1 and r["riepilogo"]["classificate"] == 1


def test_cache_non_rielabora_le_notizie_gia_classificate():
    primo = esegui([voce(1)], Finto())
    cache = {n["id"]: n for n in primo["archivio"]}
    m = Finto()
    r = esegui([voce(1), voce(2)], m, cache=cache)
    assert m.chiamate_prefiltro == 1 and len(m.chiamate_classifica) == 1
    assert r["riepilogo"]["da_cache"] == 1 and r["riepilogo"]["classificate"] == 1


def test_tetto_raggiunto_ferma_in_modo_ordinato_e_non_segna_le_voci_come_viste():
    m = Finto(blocca_dopo=1)
    r = esegui([voce(1), voce(2), voce(3)], m)
    assert r["riepilogo"]["interrotta_per_budget"] is True
    assert r["riepilogo"]["classificate"] == 1 and len(r["notizie"]) == 1
    assert r["nuovi_non_pertinenti"] == [] and r["da_rivedere"] == []  # le altre tornano alla prossima esecuzione


def test_tetto_raggiunto_gia_al_prefiltro():
    m = Finto(errore_prefiltro=costi.BudgetEsaurito("tetto"))
    r = esegui([voce(1)], m)
    assert r["riepilogo"]["interrotta_per_budget"] is True and m.chiamate_classifica == []


def test_un_solo_nuovo_tentativo_poi_da_rivedere():
    cattiva = {**RISPOSTA, "titolo": "x" * 200}
    m = Finto({"https://example.org/p/1": cattiva})
    r = esegui([voce(1)], m)
    assert len(m.chiamate_classifica) == 2 and m.chiamate_classifica[1][1]  # il secondo riceve gli errori
    assert r["da_rivedere"][0]["id"] == id_da_url("https://example.org/p/1") and r["notizie"] == []


def test_nuovo_tentativo_che_corregge():
    def risposta(errori):
        return RISPOSTA if errori else {**RISPOSTA, "titolo": "x" * 200}
    m = Finto({"https://example.org/p/1": risposta})
    r = esegui([voce(1)], m)
    assert r["riepilogo"]["classificate"] == 1 and r["da_rivedere"] == []


def test_errore_del_modello_va_in_da_rivedere_senza_fermare_le_altre():
    m = Finto({"https://example.org/p/1": ErroreModello("JSON non valido")})
    r = esegui([voce(1), voce(2)], m)
    assert len(r["da_rivedere"]) == 1 and r["riepilogo"]["classificate"] == 1


def test_il_modello_dice_non_pertinente_dopo_la_sintesi():
    m = Finto({"https://example.org/p/1": {"pertinente": False}})
    r = esegui([voce(1)], m)
    assert r["nuovi_non_pertinenti"] and r["notizie"] == [] and r["da_rivedere"] == []


def test_scartata_non_si_pubblica_e_resta_tracciata():
    bassa = {**RISPOSTA, "criteri": {"giuridico": 0, "soggetti": 1, "urgenza": 0, "fonte": 0, "novita": 0}, "confidenza": "bassa"}
    r = esegui([voce(1)], Finto({"https://example.org/p/1": bassa}))
    assert len(r["scartate"]) == 1 and r["notizie"] == []


def test_correlate_per_stesso_documento_ufficiale():
    ufficiale = voce(1, url="https://example.org/ufficiale")
    commento = voce(2, tipo="commento", collegamenti=["https://example.org/ufficiale"])
    m = Finto({"https://example.org/p/2": {**RISPOSTA, "rimanda_a_ufficiale": True, "fonte_primaria": {"nome": "", "url": "https://example.org/ufficiale"}}})
    r = esegui([ufficiale, commento], m)
    per_id = {n["id"]: n for n in r["notizie"]}
    a, b = id_da_url("https://example.org/ufficiale"), id_da_url("https://example.org/p/2")
    assert per_id[a]["correlate"] == [b] and per_id[b]["correlate"] == [a]


# --- regole sulle notizie delicate (sezione 11, punto 4) -------------------------

def costruisci(v, **extra):
    return costruisci_notizia({**voce(1), "id": "a" * 16, **v}, {**RISPOSTA, **extra})[0]


@pytest.mark.parametrize("extra", [{"categoria": "giurisprudenza"}, {"delicata": True}])
def test_giurisprudenza_e_delicate_nascoste(extra):
    n = costruisci({}, **extra)
    assert n["stato"] == "nascosta" and n["da_verificare_prima"] is True


def test_impatto_critico_nascosto():
    n = costruisci({}, criteri={"giuridico": 3, "soggetti": 3, "urgenza": 3, "fonte": 3, "novita": 3})
    assert n["impatto"]["livello"] == 5 and n["stato"] == "nascosta"


def test_stampa_che_attribuisce_un_obbligo_nascosta_ma_ufficiale_no():
    assert costruisci({"tipo": "stampa"}, attribuisce_obbligo=True)["stato"] == "nascosta"
    assert costruisci({"tipo": "commento"}, attribuisce_obbligo=True)["stato"] == "nascosta"
    assert costruisci({"tipo": "ufficiale"}, attribuisce_obbligo=True)["stato"] == "automatica"


def test_notizia_normale_resta_visibile():
    assert costruisci({})["stato"] == "automatica"


def test_fonte_primaria_deve_stare_tra_i_collegamenti():
    v = {"tipo": "commento", "collegamenti": ["https://example.org/ufficiale"]}
    ok = costruisci(v, rimanda_a_ufficiale=True, fonte_primaria={"nome": "", "url": "https://example.org/ufficiale"})
    inventata = costruisci(v, rimanda_a_ufficiale=True, fonte_primaria={"nome": "", "url": "https://example.org/inventato"})
    assert len(ok["fonti"]) == 2 and ok["fonti"][1]["nome"] == "example.org"
    assert len(inventata["fonti"]) == 1


def test_azione_assente_con_confidenza_bassa():
    n = costruisci({}, confidenza="bassa", azione={"testo": "Fare qualcosa", "scadenza": ""},
                   criteri={"giuridico": 2, "soggetti": 2, "urgenza": 0, "fonte": 1, "novita": 0})
    assert "azione" not in n
