import json
from pathlib import Path

import pytest

from pipeline import __main__ as cli
from pipeline import raccolta
from pipeline.llm import ModelloProva

ORA = "2026-11-28T09:00:00Z"
FIX = Path("tests/fixtures")


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    """Esecuzione reale con rete e modello simulati: nessuna chiamata esterna."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chiave-finta")
    feed = {f"https://feed.example.org/{p.stem}": p.read_bytes() for p in (FIX / "feeds").glob("*.xml")}

    def scarica(url, user_agent, timeout=20):
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n"
        return feed[url]
    monkeypatch.setattr(raccolta, "scarica", scarica)
    monkeypatch.setattr(raccolta, "carica_fonti", lambda *_a, **_k: [
        {"id": p.stem, "nome": p.stem, "tipo": {"ue-presscorner": "ufficiale", "it-garante": "ufficiale"}.get(p.stem, "commento"),
         "giurisdizione": "Italia", "categorie": [], "feed": f"https://feed.example.org/{p.stem}", "attiva": True}
        for p in (FIX / "feeds").glob("*.xml")])
    monkeypatch.setattr(cli, "llm_anthropic", lambda client, budget, cfg: ModelloProva(FIX / "risposte_modello.json"))
    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: object())
    originale = cli._config

    def config_veloce(percorso):
        c = originale(percorso)
        c["raccolta"]["pausa_tra_richieste_secondi"] = 0
        return c
    monkeypatch.setattr(cli, "_config", config_veloce)
    return tmp_path


def esegui(tmp_path, *extra):
    return cli.principale(["--ora", ORA, "--output", str(tmp_path / "data"), "--overrides", str(tmp_path / "ov.yaml"), *extra])


def test_senza_chiave_esce_con_errore(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert cli.principale(["--ora", ORA, "--output", str(tmp_path)]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_esecuzione_reale_scrive_dati_non_di_prova_e_costi(ambiente, capsys):
    assert esegui(ambiente) == 0
    dati = ambiente / "data"
    latest = json.loads((dati / "latest.json").read_text(encoding="utf-8"))
    assert latest["prova"] is False and len(latest["notizie"]) == 3
    assert (dati / "costi.json").exists() and (dati / "cache_pipeline.json").exists()
    assert "Consumo di oggi" in capsys.readouterr().out


def test_seconda_esecuzione_non_riclassifica_nulla(ambiente, monkeypatch):
    esegui(ambiente)
    chiamate = []
    originale = ModelloProva.classifica
    monkeypatch.setattr(ModelloProva, "classifica", lambda self, v, errori=None: chiamate.append(v["url"]) or originale(self, v))
    monkeypatch.setattr(ModelloProva, "prefiltro_lotto", lambda self, voci: chiamate.append("prefiltro") or [self.prefiltro(v) for v in voci])
    assert esegui(ambiente) == 0
    assert chiamate == []  # tutto è in archivio, scartato o già visto: costo zero


def test_i_dati_di_prova_non_entrano_nell_archivio_reale(ambiente):
    dati = ambiente / "data"
    (dati / "news").mkdir(parents=True)
    (dati / "news" / "2026-11.json").write_text(json.dumps({"prova": True, "notizie": [{"id": "0" * 16}], "scartate": []}), encoding="utf-8")
    esegui(ambiente)
    arch = json.loads((dati / "news" / "2026-11.json").read_text(encoding="utf-8"))
    assert arch["prova"] is False and "0" * 16 not in {n["id"] for n in arch["notizie"]}


def test_tutte_le_fonti_in_errore_da_codice_uno(ambiente, monkeypatch):
    def scarica(url, user_agent, timeout=20):
        raise raccolta.ErroreRete("HTTP 500", 500)
    monkeypatch.setattr(raccolta, "scarica", scarica)
    assert esegui(ambiente) == 1


def test_il_consumo_si_salva_anche_se_la_pipeline_si_ferma(ambiente, monkeypatch):
    def rotto(*a, **k):
        raise RuntimeError("guasto")
    monkeypatch.setattr(cli, "esegui", rotto)
    with pytest.raises(RuntimeError):
        esegui(ambiente)
    assert (ambiente / "data" / "costi.json").exists()
