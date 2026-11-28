"""Raccolta (CLAUDE.md, sezione 4, passo 1).

Legge sources.yaml, scarica solo i feed delle fonti con `attiva: true`,
controlla robots.txt, rispetta una pausa tra le richieste e identifica il
bot con lo user agent dichiarato. Un errore su una fonte non ferma le altre.

La funzione di rete è iniettabile, così i test non toccano la rete.
"""

import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from urllib.parse import urlsplit

import feedparser
import yaml

from html.parser import HTMLParser

from .pulizia import pulisci_testo, pulisci_titolo, valida_url

DIMENSIONE_MAX_RISPOSTA = 5 * 1024 * 1024


class ErroreRete(Exception):
    """Errore nel raggiungere una risorsa. `codice` è lo stato HTTP, se noto."""

    def __init__(self, messaggio, codice=None):
        super().__init__(messaggio)
        self.codice = codice


def carica_fonti(percorso="sources.yaml", solo_attive=True):
    with open(percorso, encoding="utf-8") as f:
        dati = yaml.safe_load(f)
    fonti = dati["fonti"]
    if solo_attive:
        fonti = [x for x in fonti if x.get("attiva") is True and x.get("feed")]
    return fonti


def scarica(url, user_agent, timeout=20):
    """Scarica un URL http(s) e restituisce i byte. Solleva ErroreRete."""
    if valida_url(url) is None:
        raise ErroreRete(f"URL non accettabile: {url}")
    richiesta = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(richiesta, timeout=timeout) as risposta:
            contenuto = risposta.read(DIMENSIONE_MAX_RISPOSTA + 1)
    except urllib.error.HTTPError as e:
        raise ErroreRete(f"HTTP {e.code} per {url}", codice=e.code) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErroreRete(f"rete: {e} per {url}") from e
    if len(contenuto) > DIMENSIONE_MAX_RISPOSTA:
        raise ErroreRete(f"risposta troppo grande per {url}")
    return contenuto


def robots_consente(url, user_agent, scarica_fn):
    """True se robots.txt dell'host consente di leggere `url`.

    Scelta prudente: se robots.txt non esiste (404) si può leggere; se è
    vietato (401, 403) o c'è un errore di rete, non si legge.
    """
    parti = urlsplit(url)
    url_robots = f"{parti.scheme}://{parti.netloc}/robots.txt"
    try:
        contenuto = scarica_fn(url_robots)
    except ErroreRete as e:
        return e.codice == 404
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(contenuto.decode("utf-8", errors="replace").splitlines())
    return parser.can_fetch(user_agent, url)


class _Collegamenti(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.url = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.url.append(href)


def collegamenti(html_grezzo, url_voce, massimo=8):
    """URL validi presenti nel testo del feed, diversi da quello della voce.

    Servono a collegare una notizia di stampa o di commento al documento
    ufficiale: il modello può scegliere solo tra questi, mai inventare un link.
    """
    parser = _Collegamenti()
    try:
        parser.feed(str(html_grezzo or ""))
    except Exception:
        return []
    visti = []
    for u in parser.url:
        valido = valida_url(u)
        if valido and valido != url_voce and valido not in visti:
            visti.append(valido)
    return visti[:massimo]


def _data_iso(voce):
    t = voce.get("published_parsed") or voce.get("updated_parsed")
    if not t:
        return None
    return datetime(*t[:6], tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def voci_da_feed(contenuto, fonte, ora_iso, max_voci=50):
    """Trasforma un feed in voci pulite. Scarta le voci senza URL valido o titolo."""
    feed = feedparser.parse(contenuto)
    voci = []
    for v in feed.entries[:max_voci]:
        url = valida_url(v.get("link", ""))
        titolo = pulisci_titolo(v.get("title", ""))
        if url is None or not titolo:
            continue
        testo = pulisci_testo(v.get("summary", "") or v.get("description", ""))
        voci.append(
            {
                "fonte_id": fonte["id"],
                "fonte_nome": fonte["nome"],
                "tipo": fonte["tipo"],
                "giurisdizione": fonte["giurisdizione"],
                "categorie": fonte.get("categorie", []),
                "titolo": titolo,
                "url": url,
                "pubblicata": _data_iso(v) or ora_iso,
                "raccolta": ora_iso,
                "testo": testo,
                "collegamenti": collegamenti(v.get("summary", "") or v.get("description", ""), url),
            }
        )
    return voci


def raccogli(fonti, scarica_fn, user_agent, ora_iso, pausa=0, max_voci=50, dormi=time.sleep):
    """Raccoglie le voci di tutte le fonti. Restituisce (voci, errori)."""
    voci, errori = [], []
    for i, fonte in enumerate(fonti):
        if i and pausa:
            dormi(pausa)
        try:
            if not robots_consente(fonte["feed"], user_agent, scarica_fn):
                errori.append({"fonte": fonte["id"], "errore": "robots.txt non consente la lettura"})
                continue
            if pausa:
                dormi(pausa)
            voci.extend(voci_da_feed(scarica_fn(fonte["feed"]), fonte, ora_iso, max_voci))
        except ErroreRete as e:
            errori.append({"fonte": fonte["id"], "errore": str(e)})
        except Exception as e:  # feed malformato o altro: non fermare le altre fonti
            errori.append({"fonte": fonte["id"], "errore": f"{type(e).__name__}: {e}"})
    return voci, errori
