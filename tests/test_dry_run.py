import json
import urllib.request

import pytest

from pipeline import impatto, schema
from pipeline.__main__ import principale

ORA = "2026-11-28T09:00:00Z"


@pytest.fixture
def senza_rete(monkeypatch):
    def vietato(*a, **k):
        raise AssertionError("il dry-run non deve usare la rete")
    monkeypatch.setattr(urllib.request, "urlopen", vietato)


def esegui(tmp_path, extra=()):
    out = tmp_path / "out"
    codice = principale(["--dry-run", "--ora", ORA, "--output", str(out), *extra])
    return codice, out


def test_dry_run_senza_rete_scrive_dati_validi(tmp_path, senza_rete, capsys):
    codice, out = esegui(tmp_path)
    assert codice == 0
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert latest["generato"] == ORA and latest["prova"] is True
    assert len(latest["notizie"]) == 3
    for n in latest["notizie"]:
        assert schema.errori_notizia(n) == []
        assert n["impatto"]["livello"] == impatto.livello(n["impatto"]["criteri"])
    assert "Chiamate ai modelli: 0" in capsys.readouterr().out


def test_notizia_delicata_nascosta_e_non_in_latest(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    archivio = json.loads((out / "news" / "2026-11.json").read_text(encoding="utf-8"))
    titoli_latest = {n["titolo"] for n in latest["notizie"]}
    nascosta = [n for n in archivio["notizie"] if n["stato"] == "nascosta"]
    assert len(nascosta) == 1 and nascosta[0]["da_verificare_prima"] is True
    assert nascosta[0]["titolo"] not in titoli_latest


def test_scartata_resta_in_archivio_con_motivo(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    archivio = json.loads((out / "news" / "2026-11.json").read_text(encoding="utf-8"))
    assert len(archivio["scartate"]) == 1 and "impatto 1" in archivio["scartate"][0]["motivo"]


def test_correlate_simmetriche_tra_ufficiale_e_commento(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    per_id = {n["id"]: n for n in latest["notizie"]}
    legate = [n for n in per_id.values() if n["correlate"]]
    assert len(legate) == 2
    for n in legate:
        assert all(n["id"] in per_id[c]["correlate"] for c in n["correlate"])


def test_commento_con_fonte_primaria_ha_due_fonti(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    commento = next(n for n in latest["notizie"] if n["tipo"] == "commento")
    assert len(commento["fonti"]) == 2 and commento["impatto"]["criteri"]["fonte"] == 3


def test_override_verificata_sblocca_la_notizia_nascosta(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    nascosta = next(
        n for n in json.loads((out / "news" / "2026-11.json").read_text(encoding="utf-8"))["notizie"]
        if n["stato"] == "nascosta"
    )
    ov = tmp_path / "ov.yaml"
    ov.write_text(f"versione: 1\nnotizie:\n  {nascosta['id']}:\n    stato: verificata\n", encoding="utf-8")
    _, out2 = esegui(tmp_path / "due", ["--overrides", str(ov)])
    latest = json.loads((out2 / "latest.json").read_text(encoding="utf-8"))
    assert nascosta["id"] in {n["id"] for n in latest["notizie"]} and len(latest["notizie"]) == 4


def test_esecuzione_ripetuta_da_lo_stesso_risultato(tmp_path, senza_rete):
    _, a = esegui(tmp_path / "a")
    _, b = esegui(tmp_path / "b")
    assert (a / "latest.json").read_text(encoding="utf-8") == (b / "latest.json").read_text(encoding="utf-8")


def test_modalita_reale_senza_chiave(capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert principale(["--ora", ORA]) == 2


def test_nessun_trattino_lungo_nei_dati(tmp_path, senza_rete):
    _, out = esegui(tmp_path)
    for f in out.rglob("*.json"):
        t = f.read_text(encoding="utf-8")
        assert "—" not in t and "–" not in t
