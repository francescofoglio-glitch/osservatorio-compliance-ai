"""Orchestrazione della pipeline (CLAUDE.md, sezione 4)."""

from .deduplica import deduplica, url_canonico, id_da_url
from .notizie import MOTIVO_SCARTO, costruisci_notizia, e_scartata
from .overrides import applica_override


def esegui(voci, modello, overrides=None, cache=None):
    """Applica prefiltro, deduplica, classificazione, correlate e override.

    `cache` è un dizionario id -> notizia già classificata: quelle voci non
    vengono rielaborate (sezione 11, punto 2, cache per URL canonico).
    Restituisce un dizionario con le notizie e il riepilogo.
    """
    overrides = overrides or {}
    cache = cache or {}
    riepilogo = {"raccolte": len(voci), "non_pertinenti": 0, "da_cache": 0, "classificate": 0}
    errori, da_rivedere, scartate = [], [], []

    # Passo 3: prefiltro (solo sulle voci non già in cache).
    pertinenti = []
    visti = set()
    for v in voci:
        id_ = id_da_url(v["url"])
        if id_ in visti:
            continue
        visti.add(id_)
        if id_ in cache:
            pertinenti.append(v)
        elif modello.prefiltro(v)["pertinente"]:
            pertinenti.append(v)
        else:
            riepilogo["non_pertinenti"] += 1

    # Passo 2: deduplica per URL e titoli simili.
    gruppi = deduplica(pertinenti)
    voci_uniche = {v["id"]: v for g in gruppi for v in g}

    # Passo 4: classificazione, sintesi e punteggi.
    notizie = {}
    suggerimenti_correlate = {}
    for id_, v in voci_uniche.items():
        if id_ in cache:
            notizie[id_] = cache[id_]
            riepilogo["da_cache"] += 1
            continue
        risposta = modello.classifica(v)
        if not risposta:
            da_rivedere.append({"id": id_, "url": v["url"], "motivo": "nessuna risposta del modello"})
            continue
        notizia, errs = costruisci_notizia(v, risposta)
        if notizia is None:
            da_rivedere.append({"id": id_, "url": v["url"], "motivo": "; ".join(errs)})
            continue
        riepilogo["classificate"] += 1
        suggerimenti_correlate[id_] = [
            id_da_url(u) for u in risposta.get("correlate_url", [])
        ]
        if e_scartata(notizia):
            scartate.append(
                {"id": id_, "url": v["url"], "titolo": notizia["titolo"], "motivo": MOTIVO_SCARTO}
            )
            continue
        notizie[id_] = notizia

    # Passo 5: raggruppamento (titoli simili e suggerimenti del modello), sempre simmetrico.
    legami = {i: set() for i in notizie}
    for g in gruppi:
        ids = [v["id"] for v in g if v["id"] in notizie]
        for a in ids:
            legami[a].update(b for b in ids if b != a)
    for a, altri in suggerimenti_correlate.items():
        for b in altri:
            if a in notizie and b in notizie and a != b:
                legami[a].add(b)
                legami[b].add(a)
    for id_, n in notizie.items():
        n["correlate"] = sorted(legami[id_])

    # Passo 6: override manuali.
    finali = []
    for id_, n in notizie.items():
        n, errs = applica_override(n, overrides.get(id_))
        errori.extend(errs)
        finali.append(n)
    finali.sort(key=lambda n: n["pubblicata"], reverse=True)

    riepilogo.update(
        {
            "scartate": len(scartate),
            "da_rivedere": len(da_rivedere),
            "pubblicate": sum(1 for n in finali if n["stato"] != "nascosta"),
            "nascoste": sum(1 for n in finali if n["stato"] == "nascosta"),
            "errori_override": len(errori),
        }
    )
    return {
        "notizie": finali,
        "scartate": scartate,
        "da_rivedere": da_rivedere,
        "errori": errori,
        "riepilogo": riepilogo,
    }
