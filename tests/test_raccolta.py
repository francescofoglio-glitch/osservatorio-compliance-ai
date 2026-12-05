import pytest

from pipeline import raccolta

UA = "TestBot/1.0 (contatto di prova)"
ORA = "2026-11-28T09:00:00Z"
FONTE = {"id": "f1", "nome": "Fonte uno", "tipo": "ufficiale", "giurisdizione": "UE", "categorie": ["regolazione"],
         "feed": "https://f1.example.org/feed.xml", "attiva": True}

FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>  Titolo &amp; <b>uno</b> </title><link>https://f1.example.org/a?utm_source=x</link>
<pubDate>Fri, 27 Nov 2026 10:00:00 +0000</pubDate><description><![CDATA[<p>Testo</p><script>evil()</script>]]></description></item>
<item><title>Link cattivo</title><link>javascript:alert(1)</link></item>
<item><title></title><link>https://f1.example.org/senza-titolo</link></item>
<item><title>Senza data</title><link>https://f1.example.org/senza-data</link></item>
</channel></rss>"""


def test_voci_da_feed_pulisce_e_scarta_voci_non_valide():
    voci = raccolta.voci_da_feed(FEED, FONTE, ORA)
    assert [v["titolo"] for v in voci] == ["Titolo & uno", "Senza data"]
    assert voci[0]["testo"] == "Testo" and "evil" not in voci[0]["testo"]
    assert voci[0]["pubblicata"] == "2026-11-27T10:00:00Z"
    assert voci[1]["pubblicata"] == ORA  # senza data: si usa la data di raccolta
    assert voci[0]["fonte_id"] == "f1" and voci[0]["tipo"] == "ufficiale"


def test_max_voci():
    assert len(raccolta.voci_da_feed(FEED, FONTE, ORA, max_voci=1)) == 1


def test_feed_malformato_non_solleva():
    assert raccolta.voci_da_feed(b"non e' xml <<<", FONTE, ORA) == []


def finta_rete(risposte):
    def scarica(url):
        r = risposte[url]
        if isinstance(r, Exception):
            raise r
        return r
    return scarica


def test_robots_consente_e_vieta():
    rete = finta_rete({"https://e.org/robots.txt": b"User-agent: *\nDisallow: /feed/\n"})
    assert raccolta.robots_consente("https://e.org/rss.xml", UA, rete)
    assert not raccolta.robots_consente("https://e.org/feed/", UA, rete)


def test_robots_assente_consente_robots_negato_o_errore_vieta():
    assert raccolta.robots_consente("https://e.org/f", UA, finta_rete({"https://e.org/robots.txt": raccolta.ErroreRete("x", 404)}))
    assert not raccolta.robots_consente("https://e.org/f", UA, finta_rete({"https://e.org/robots.txt": raccolta.ErroreRete("x", 403)}))
    assert not raccolta.robots_consente("https://e.org/f", UA, finta_rete({"https://e.org/robots.txt": raccolta.ErroreRete("rete")}))


def test_errore_di_rete_su_una_fonte_non_ferma_le_altre():
    f2 = {**FONTE, "id": "f2", "feed": "https://f2.example.org/feed.xml"}
    rete = finta_rete(
        {
            "https://f1.example.org/robots.txt": b"User-agent: *\nAllow: /\n",
            "https://f1.example.org/feed.xml": raccolta.ErroreRete("HTTP 500", 500),
            "https://f2.example.org/robots.txt": b"User-agent: *\nAllow: /\n",
            "https://f2.example.org/feed.xml": FEED,
        }
    )
    voci, errori = raccolta.raccogli([FONTE, f2], rete, UA, ORA)
    assert len(voci) == 2 and all(v["fonte_id"] == "f2" for v in voci)
    assert errori == [{"fonte": "f1", "errore": "HTTP 500"}]


def test_fonte_vietata_da_robots_viene_saltata_e_segnalata():
    rete = finta_rete({"https://f1.example.org/robots.txt": b"User-agent: *\nDisallow: /\n"})
    voci, errori = raccolta.raccogli([FONTE], rete, UA, ORA)
    assert voci == [] and "robots" in errori[0]["errore"]


def test_pausa_tra_le_richieste():
    attese = []
    f2 = {**FONTE, "id": "f2", "feed": "https://f2.example.org/feed.xml"}
    rete = finta_rete({f"https://{h}.example.org/{p}": c for h in ("f1", "f2") for p, c in
                       (("robots.txt", b"User-agent: *\nAllow: /\n"), ("feed.xml", FEED))})
    raccolta.raccogli([FONTE, f2], rete, UA, ORA, pausa=2, dormi=attese.append)
    assert attese and all(a == 2 for a in attese)


def test_scarica_rifiuta_url_non_sicuri():
    with pytest.raises(raccolta.ErroreRete):
        raccolta.scarica("http://127.0.0.1/segreto", UA)


def test_carica_fonti_solo_attive_con_feed():
    fonti = raccolta.carica_fonti("sources.yaml")
    assert "fr-cnil" in {f["id"] for f in fonti}
    assert all(f["attiva"] is True and f["feed"].startswith("https://") for f in fonti)
    ids = {f["id"] for f in fonti}
    assert not ids & {"it-acn", "st-euractiv", "com-iapp"}  # scartate
