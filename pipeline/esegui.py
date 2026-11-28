"""Orchestrazione della pipeline (CLAUDE.md, sezione 4)."""

import copy

from .costi import BudgetEsaurito
from .deduplica import deduplica, id_da_url, url_canonico
from .llm import ErroreModello
from .notizie import MOTIVO_SCARTO, costruisci_notizia, e_scartata
from .overrides import applica_override

_PESO_TIPO = {"ufficiale": 0, "ricerca": 1, "stampa": 2, "commento": 3}


def _in_lotti(modello, voci):
    """Prefiltro con la stessa interfaccia per i modelli a lotti e per quelli singoli."""
    if hasattr(modello, "prefiltro_lotto"):
        return modello.prefiltro_lotto(voci)
    return [modello.prefiltro(v) for v in voci]


def esegui(voci, modello, overrides=None, cache=None, visti=None):
    """Applica prefiltro, deduplica, classificazione, correlate e override.

    - `cache`: id -> notizia già classificata (archivio). Non si rielaborano.
    - `visti`: id già valutati (non pertinenti, scartate, da rivedere). Si saltano.
    Se il tetto di spesa viene raggiunto la pipeline si ferma in modo ordinato:
    le voci non ancora elaborate non vengono segnate come viste e tornano alla prossima esecuzione.
    """
    overrides = overrides or {}
    cache = cache or {}
    visti = visti or set()
    riepilogo = {"raccolte": len(voci), "non_pertinenti": 0, "da_cache": 0, "classificate": 0,
                 "interrotta_per_budget": False}
    errori, da_rivedere, scartate, nuovi_non_pertinenti = [], [], [], []

    # Voci uniche per URL canonico, già viste escluse.
    uniche, ids = [], set()
    for v in voci:
        id_ = id_da_url(v["url"])
        if id_ in ids or id_ in visti:
            continue
        ids.add(id_)
        uniche.append({**v, "id": id_})

    da_valutare = [v for v in uniche if v["id"] not in cache]
    pertinenti = [v for v in uniche if v["id"] in cache]

    # Passo 3: prefiltro, a lotti, con il modello piccolo.
    try:
        esiti = _in_lotti(modello, da_valutare) if da_valutare else []
    except BudgetEsaurito:
        esiti = []
        riepilogo["interrotta_per_budget"] = True
    except ErroreModello as e:
        esiti = []
        errori.append(f"prefiltro: {e}")
    for v, esito in zip(da_valutare, esiti):
        if esito["pertinente"]:
            pertinenti.append(v)
        else:
            riepilogo["non_pertinenti"] += 1
            nuovi_non_pertinenti.append(v["id"])

    # Passo 2: deduplica per titoli simili.
    gruppi = deduplica(pertinenti)
    ordinate = sorted(
        (v for g in gruppi for v in g),
        key=lambda v: (_PESO_TIPO.get(v["tipo"], 9), v["pubblicata"]),
    )

    # Passo 4: classificazione, sintesi e punteggi, con un solo nuovo tentativo.
    notizie, base_voci = {}, {}
    suggerimenti = {}
    for v in ordinate:
        id_ = v["id"]
        if id_ in cache:
            notizie[id_] = copy.deepcopy(cache[id_])
            riepilogo["da_cache"] += 1
            continue
        if riepilogo["interrotta_per_budget"]:
            continue
        try:
            risposta = modello.classifica(v)
            notizia, errs = (None, ["nessuna risposta del modello"]) if not risposta else (None, [])
            if risposta and risposta.get("pertinente") is False:
                riepilogo["non_pertinenti"] += 1
                nuovi_non_pertinenti.append(id_)
                continue
            if risposta:
                notizia, errs = costruisci_notizia(v, risposta)
                if notizia is None:  # un solo nuovo tentativo, dicendo al modello che cosa correggere
                    risposta = modello.classifica(v, errori=errs)
                    if risposta and risposta.get("pertinente") is not False:
                        notizia, errs = costruisci_notizia(v, risposta)
        except BudgetEsaurito:
            riepilogo["interrotta_per_budget"] = True
            continue
        except ErroreModello as e:
            notizia, errs, risposta = None, [str(e)], None
        if notizia is None:
            da_rivedere.append({"id": id_, "url": v["url"], "motivo": "; ".join(errs)})
            continue
        riepilogo["classificate"] += 1
        suggerimenti[id_] = [id_da_url(u) for u in (risposta or {}).get("correlate_url", [])]
        if e_scartata(notizia):
            scartate.append({"id": id_, "url": v["url"], "titolo": notizia["titolo"], "motivo": MOTIVO_SCARTO})
            continue
        notizie[id_] = notizia
        base_voci[id_] = v

    # Passo 5: raggruppamento. Sempre simmetrico: titoli simili, suggerimenti del modello
    # e notizie che rimandano allo stesso documento ufficiale (o a un'altra notizia).
    legami = {i: set() for i in notizie}

    def collega(a, b):
        if a in notizie and b in notizie and a != b:
            legami[a].add(b)
            legami[b].add(a)

    for g in gruppi:
        presenti = [v["id"] for v in g if v["id"] in notizie]
        for a in presenti:
            for b in presenti:
                collega(a, b)
    for a, altri in suggerimenti.items():
        for b in altri:
            collega(a, b)
    per_url = {}
    for id_, n in notizie.items():
        for f in n["fonti"]:
            per_url.setdefault(url_canonico(f["url"]), []).append(id_)
    for membri in per_url.values():
        for a in membri:
            for b in membri:
                collega(a, b)
    for id_, n in notizie.items():
        n["correlate"] = sorted(legami[id_])

    # Passo 6: override manuali. L'archivio conserva la versione senza override.
    archivio = sorted((copy.deepcopy(n) for n in notizie.values()), key=lambda n: n["pubblicata"], reverse=True)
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
        "archivio": archivio,
        "scartate": scartate,
        "da_rivedere": da_rivedere,
        "nuovi_non_pertinenti": nuovi_non_pertinenti,
        "errori": errori,
        "riepilogo": riepilogo,
    }
