import json
import re
from pathlib import Path

import pytest

from pipeline import build

SITO = Path("site")


def test_pagina_ha_lingua_e_collega_css_e_js():
    html = (SITO / "index.html").read_text(encoding="utf-8")
    assert '<html lang="it">' in html
    assert re.search(r'href="style\.css(?:\?v=\d+)?"', html) and re.search(r'src="app\.js(?:\?v=\d+)?"', html)
    assert (SITO / "style.css").exists() and (SITO / "app.js").exists()


def test_solo_google_fonts_come_risorsa_esterna():
    for nome in ("index.html", "style.css", "app.js"):
        testo = (SITO / nome).read_text(encoding="utf-8")
        if nome == "index.html":
            # I link di navigazione si aprono solo su richiesta del lettore.
            testo = re.sub(r'<a\b[^>]*>', '', testo)
        esterni = set(re.findall(r"https?://([^/\"')\s]+)", testo))
        assert esterni <= {"fonts.googleapis.com", "fonts.gstatic.com"}, (nome, esterni)


def test_nessun_cookie_ne_tracciamento():
    js = (SITO / "app.js").read_text(encoding="utf-8")
    assert "document.cookie" not in js
    assert "sessionStorage" not in js


def test_avvertenza_legale_del_prototipo_presente():
    proto = Path("prototype/osservatorio-prototipo.html").read_text(encoding="utf-8")
    sito = (SITO / "index.html").read_text(encoding="utf-8")
    frase = "Informazione di orientamento, non consulenza legale."
    assert frase in proto and frase in sito


def test_controlli_di_accessibilita_di_base_nel_codice():
    js = (SITO / "app.js").read_text(encoding="utf-8")
    for tocca in ('role="tooltip"', "aria-describedby", "aria-pressed", "aria-expanded", "aria-busy", '"Escape"'):
        assert tocca in js, tocca
    assert 'cache:"no-cache"' in js.replace(" ", "")


def test_testi_dell_interfaccia_senza_trattini_lunghi():
    for nome in ("index.html", "app.js", "style.css"):
        t = (SITO / nome).read_text(encoding="utf-8")
        assert "—" not in t and "–" not in t, nome


def test_build_copia_latest_json(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "latest.json").write_text(json.dumps({"notizie": []}), encoding="utf-8")
    dest = build.costruisci(tmp_path)
    assert json.loads(dest.read_text(encoding="utf-8")) == {"notizie": []}


def test_build_senza_dati_solleva(tmp_path):
    with pytest.raises(FileNotFoundError):
        build.costruisci(tmp_path)


def test_dati_del_sito_uguali_a_quelli_della_pipeline():
    assert (SITO / "data" / "latest.json").read_text(encoding="utf-8") == Path("data/latest.json").read_text(encoding="utf-8")
