from pipeline import deduplica as d


def voce(titolo, url, tipo="ufficiale", pubblicata="2026-11-27T10:00:00Z"):
    return {"titolo": titolo, "url": url, "tipo": tipo, "pubblicata": pubblicata}


def test_url_canonico_toglie_tracciamento_frammento_e_slash():
    a = d.url_canonico("HTTPS://Example.org/a/b/?utm_source=rss&utm_medium=x&id=3#top")
    assert a == "https://example.org/a/b?id=3"


def test_url_canonico_ordina_i_parametri():
    assert d.url_canonico("https://e.org/a?b=1&a=2") == d.url_canonico("https://e.org/a?a=2&b=1")


def test_id_stabile_e_uguale_per_url_equivalenti():
    assert d.id_da_url("https://e.org/a/?utm_source=x") == d.id_da_url("https://e.org/a")
    assert len(d.id_da_url("https://e.org/a")) == 16


def test_titolo_normalizzato_ignora_accenti_maiuscole_e_parole_vuote():
    assert d.titolo_normalizzato("Il Garante: l'AI nei luoghi di lavoro") == d.titolo_normalizzato(
        "garante l ai nei luoghi LAVORO"
    )


def test_titoli_simili_e_diversi():
    assert d.simili("Garante, nuove linee guida sull'AI", "Garante: nuove linee guida sull'AI")
    assert not d.simili("Garante, nuove linee guida sull'AI", "La Corte decide sul copyright")
    assert not d.simili("", "qualcosa")


def test_deduplica_stesso_url_un_solo_elemento():
    gruppi = d.deduplica([voce("A uno", "https://e.org/a"), voce("A uno", "https://e.org/a/?utm_x=1")])
    assert len(gruppi) == 1 and len(gruppi[0]) == 1


def test_deduplica_raggruppa_titoli_simili_e_preferisce_ufficiale():
    gruppi = d.deduplica(
        [
            voce("Nuove linee guida sull'AI nei luoghi di lavoro", "https://c.org/x", "commento", "2026-11-26T08:00:00Z"),
            voce("Nuove linee guida sull'AI nei luoghi di lavoro", "https://u.org/y", "ufficiale", "2026-11-27T08:00:00Z"),
            voce("Sentenza sul diritto d'autore e l'addestramento", "https://z.org/z"),
        ]
    )
    assert len(gruppi) == 2
    gruppo = next(g for g in gruppi if len(g) == 2)
    assert gruppo[0]["tipo"] == "ufficiale"  # la principale è l'ufficiale anche se più recente
    assert all("id" in v for g in gruppi for v in g)
