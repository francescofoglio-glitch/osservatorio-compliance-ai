import json

from pipeline import controlli
from tests.test_schema import notizia_valida


def test_trova_trattino_lungo(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("uno — due", encoding="utf-8")
    (tmp_path / "docs" / "b.md").write_text("uno, due", encoding="utf-8")
    assert controlli.file_con_trattini(tmp_path) == ["docs/a.md"]


def test_dati_validi_e_non_validi(tmp_path):
    (tmp_path / "data").mkdir()
    buona, cattiva = notizia_valida(), notizia_valida()
    cattiva["impatto"]["livello"] = 1
    (tmp_path / "data" / "latest.json").write_text(json.dumps({"notizie": [buona]}), encoding="utf-8")
    assert controlli.errori_dati(tmp_path) == []
    (tmp_path / "data" / "latest.json").write_text(json.dumps({"notizie": [cattiva]}), encoding="utf-8")
    assert len(controlli.errori_dati(tmp_path)) == 1


def test_repository_attuale_passa_i_controlli():
    assert controlli.principale(".") == 0
