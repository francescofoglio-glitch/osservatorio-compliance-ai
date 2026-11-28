"""Normalizzazione e deduplica (CLAUDE.md, sezione 4, passo 2).

URL canonico, titolo normalizzato, similarità tra titoli. La stessa vicenda
da fonti diverse forma un solo gruppo, con `correlate`.
"""

import hashlib
import re
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SOGLIA_SIMILARITA = 0.82

_PARAMETRI_TRACCIAMENTO = {
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "cmp", "igshid", "mkt_tok",
}
_PAROLE_VUOTE = {
    "il", "lo", "la", "i", "gli", "le", "un", "una", "di", "del", "della", "dei",
    "delle", "e", "in", "per", "su", "con", "the", "a", "an", "of", "and", "on",
    "to", "for", "in", "al", "alla", "da",
}


def url_canonico(url):
    parti = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parti.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _PARAMETRI_TRACCIAMENTO
    ]
    percorso = parti.path.rstrip("/") or "/"
    return urlunsplit(
        (parti.scheme.lower(), parti.netloc.lower(), percorso, urlencode(sorted(query)), "")
    )


def id_da_url(url):
    """Hash stabile dell'URL canonico (16 caratteri esadecimali)."""
    return hashlib.sha256(url_canonico(url).encode("utf-8")).hexdigest()[:16]


def titolo_normalizzato(titolo):
    t = unicodedata.normalize("NFKD", titolo.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    parole = re.findall(r"[a-z0-9]+", t)
    return " ".join(p for p in parole if p not in _PAROLE_VUOTE)


def simili(titolo_a, titolo_b, soglia=SOGLIA_SIMILARITA):
    a, b = titolo_normalizzato(titolo_a), titolo_normalizzato(titolo_b)
    if not a or not b:
        return False
    if a == b:
        return True
    return rapporto(a, b) >= soglia


def rapporto(a, b):
    return SequenceMatcher(None, a, b).ratio()


_PESO_TIPO = {"ufficiale": 0, "ricerca": 1, "stampa": 2, "commento": 3}


def deduplica(voci):
    """Restituisce (gruppi, ) dove ogni gruppo è una lista di voci della stessa vicenda.

    Prima si eliminano i doppioni per URL canonico, poi si raggruppano i
    titoli simili. In ogni gruppo la prima voce è la principale: preferita
    la fonte ufficiale, poi la più vecchia. Ogni voce riceve il suo `id`.
    """
    per_url = {}
    for v in voci:
        id_ = id_da_url(v["url"])
        if id_ not in per_url:
            per_url[id_] = {**v, "id": id_}
    elenco = list(per_url.values())

    gruppi = []
    for v in elenco:
        for g in gruppi:
            if any(simili(v["titolo"], altro["titolo"]) for altro in g):
                g.append(v)
                break
        else:
            gruppi.append([v])

    for g in gruppi:
        g.sort(key=lambda x: (_PESO_TIPO.get(x["tipo"], 9), x["pubblicata"]))
    return gruppi
