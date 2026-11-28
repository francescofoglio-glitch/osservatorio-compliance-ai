import json

import pytest

from pipeline import costi


def budget(tmp_path, **kw):
    args = dict(percorso=tmp_path / "costi.json", oggi="2026-11-28", tetto_giornaliero=0.33, budget_mensile=10.0, margine=0.10)
    args.update(kw)
    return costi.Budget(**args)


def test_costo_haiku_e_sonnet():
    assert costi.costo("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
    assert costi.costo("claude-sonnet-5-5", 1000, 500) == pytest.approx(0.007)


def test_modello_senza_prezzo_non_si_usa():
    with pytest.raises(KeyError):
        costi.costo("claude-inventato", 1, 1)


def test_stima_token_prudente():
    assert costi.stima_token("a" * 280) >= 100


def test_tetto_effettivo_con_margine(tmp_path):
    assert budget(tmp_path).tetto_effettivo == pytest.approx(0.297)


def test_verifica_passa_sotto_il_tetto(tmp_path):
    assert budget(tmp_path).verifica("claude-haiku-5-5", "testo breve", 700) > 0


def test_verifica_blocca_sopra_il_tetto(tmp_path):
    b = budget(tmp_path, tetto_giornaliero=0.001)
    with pytest.raises(costi.BudgetEsaurito):
        b.verifica("claude-sonnet-5-5", "x" * 4000, 2500)
    assert b.interrotta


def test_registra_accumula_per_modello_e_giorno(tmp_path):
    b = budget(tmp_path)
    b.registra("claude-haiku-5-5", 1000, 100)
    b.registra("claude-sonnet-5-5", 2000, 400)
    assert b.chiamate == 2
    assert b.speso_oggi == pytest.approx(0.00015 + 0.008, abs=1e-6)
    v = b._voce_oggi()
    assert set(v["per_modello"]) == {"claude-haiku-5-5", "claude-sonnet-5-5"} and v["chiamate"] == 2


def test_il_consumo_gia_registrato_oggi_conta_nel_tetto(tmp_path):
    b = budget(tmp_path)
    b.registra("claude-sonnet-5-5", 20000, 8000)  # 0,12 EUR
    b.salva()
    b2 = budget(tmp_path)
    assert b2.speso_oggi == pytest.approx(0.12)
    b2.registra("claude-sonnet-5-5", 20000, 8000)
    b2.registra("claude-sonnet-5-5", 10000, 4000)  # arriva a 0,26
    with pytest.raises(costi.BudgetEsaurito):
        b2.verifica("claude-sonnet-5-5", "x" * 20000, 2500)


def test_tetto_mensile(tmp_path):
    b = budget(tmp_path, budget_mensile=0.01, tetto_giornaliero=5)
    b.registra("claude-sonnet-5-5", 4000, 200)  # 0,01
    with pytest.raises(costi.BudgetEsaurito):
        b.verifica("claude-haiku-5-5", "testo", 100)


def test_un_altro_giorno_riparte_da_zero_ma_il_mese_conta(tmp_path):
    b = budget(tmp_path)
    b.registra("claude-haiku-5-5", 1_000_000, 0)
    b.salva()
    domani = budget(tmp_path, oggi="2026-11-29")
    assert domani.speso_oggi == 0 and domani.speso_mese == pytest.approx(0.10)


def test_salva_e_rilegge(tmp_path):
    b = budget(tmp_path)
    b.registra("claude-haiku-5-5", 10, 10)
    b.salva()
    d = json.loads((tmp_path / "costi.json").read_text(encoding="utf-8"))
    assert d["budget_mensile"] == 10.0 and d["tetto_giornaliero"] == 0.33 and d["consumo"][0]["data"] == "2026-11-28"
    assert not (tmp_path / "costi.json.tmp").exists()


def test_riepilogo_dice_se_interrotta(tmp_path):
    b = budget(tmp_path, tetto_giornaliero=0.0001)
    with pytest.raises(costi.BudgetEsaurito):
        b.verifica("claude-sonnet-5-5", "x" * 4000, 2500)
    assert "Interrotta per tetto raggiunto" in b.riepilogo()
