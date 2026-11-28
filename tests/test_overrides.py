import copy

from pipeline import overrides as o
from tests.test_schema import notizia_valida


def test_nessun_override():
    n = notizia_valida()
    assert o.applica_override(n, None) == (n, [])


def test_verifica_sblocca_notizia_nascosta():
    n = notizia_valida()
    n["stato"], n["da_verificare_prima"] = "nascosta", True
    nuova, errori = o.applica_override(n, {"stato": "verificata"})
    assert errori == [] and nuova["stato"] == "verificata" and "da_verificare_prima" not in nuova


def test_nascondere_evidenza_e_nota():
    nuova, errori = o.applica_override(notizia_valida(), {"stato": "nascosta", "evidenza": True, "nota": "Verificata il 28 novembre"})
    assert errori == [] and nuova["stato"] == "nascosta" and nuova["evidenza"] is True and nuova["nota"].startswith("Verificata")


def test_correzione_di_titolo():
    nuova, errori = o.applica_override(notizia_valida(), {"titolo": "Titolo corretto"})
    assert errori == [] and nuova["titolo"] == "Titolo corretto"


def test_override_non_modifica_l_originale():
    n = notizia_valida()
    copia = copy.deepcopy(n)
    o.applica_override(n, {"titolo": "Altro"})
    assert n == copia


def test_override_non_valido_viene_ignorato_e_segnalato():
    n = notizia_valida()
    nuova, errori = o.applica_override(n, {"titolo": "x" * 200})
    assert nuova == n and errori and "ignorato" in errori[0]


def test_override_con_trattino_lungo_ignorato():
    n = notizia_valida()
    nuova, errori = o.applica_override(n, {"sintesi": "uno — due"})
    assert nuova == n and errori


def test_stato_non_ammesso():
    n = notizia_valida()
    nuova, errori = o.applica_override(n, {"stato": "automatica"})
    assert nuova == n and errori


def test_carica_overrides_file_assente_e_vuoto(tmp_path):
    assert o.carica_overrides(tmp_path / "non_esiste.yaml") == {}
    f = tmp_path / "o.yaml"
    f.write_text("versione: 1\nnotizie: {}\n", encoding="utf-8")
    assert o.carica_overrides(f) == {}


def test_correzioni_pubblicate_solo_con_data_e_motivo():
    righe = o.correzioni_pubblicate(
        {"a": {"correzione": {"data": "2026-11-20", "motivo": "Errore di data"}},
         "b": {"correzione": {"data": "2026-11-25", "motivo": "Titolo impreciso"}},
         "c": {"correzione": {"motivo": "senza data"}}, "d": {"stato": "verificata"}}
    )
    assert [r["id"] for r in righe] == ["b", "a"]
