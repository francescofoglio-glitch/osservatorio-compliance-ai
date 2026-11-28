"""Calcolo dell'indicatore di impatto (CLAUDE.md, sezione 3.1).

Il modello assegna cinque punteggi da 0 a 3. Il livello finale da 1 a 5 lo
calcola questo modulo, con pesi e soglie fissi e versionati, così il
risultato è ripetibile. Ogni modifica a pesi o soglie va registrata nella
pagina "Metodo e limiti" e fa salire VERSIONE_METODO.

Il calcolo usa solo numeri interi (pesi in percentuale), per evitare
errori di arrotondamento sulle soglie.
"""

VERSIONE_METODO = 1

# Pesi in percentuale. La somma deve fare 100.
PESI = {
    "giuridico": 30,
    "soggetti": 25,
    "urgenza": 20,
    "fonte": 15,
    "novita": 10,
}

PUNTEGGIO_MAX_CRITERIO = 3

# Soglie sul punteggio normalizzato 0..1, espresse in trecentesimi
# (massimo teorico: 100 * 3 = 300). 0,2 = 60/300, 0,4 = 120/300, ecc.
SOGLIE_300 = (60, 120, 180, 240)

ETICHETTE = {
    1: "Marginale",
    2: "Da monitorare",
    3: "Rilevante",
    4: "Alto",
    5: "Critico",
}

TIPI_SENZA_FONTE_PRIMARIA = ("stampa", "commento")
TETTO_FONTE_SENZA_UFFICIALE = 2


class ErroreImpatto(ValueError):
    """Punteggi mancanti o fuori scala."""


def valida_criteri(criteri):
    """Controlla che ci siano esattamente i cinque criteri, interi da 0 a 3."""
    if not isinstance(criteri, dict):
        raise ErroreImpatto("i criteri devono essere un dizionario")
    mancanti = set(PESI) - set(criteri)
    extra = set(criteri) - set(PESI)
    if mancanti or extra:
        raise ErroreImpatto(
            f"criteri non validi: mancanti {sorted(mancanti)}, in più {sorted(extra)}"
        )
    for chiave, valore in criteri.items():
        if isinstance(valore, bool) or not isinstance(valore, int):
            raise ErroreImpatto(f"il criterio {chiave} deve essere un intero")
        if not 0 <= valore <= PUNTEGGIO_MAX_CRITERIO:
            raise ErroreImpatto(f"il criterio {chiave} deve stare tra 0 e 3")


def applica_regole(criteri, tipo, rimanda_a_ufficiale):
    """Applica le regole per il modello (sezione 3.1).

    Una notizia di stampa o di commento non supera 2 su "fonte" se non
    rimanda a un documento ufficiale. Restituisce una copia dei criteri.
    """
    valida_criteri(criteri)
    risultato = dict(criteri)
    if tipo in TIPI_SENZA_FONTE_PRIMARIA and not rimanda_a_ufficiale:
        risultato["fonte"] = min(risultato["fonte"], TETTO_FONTE_SENZA_UFFICIALE)
    return risultato


def punteggio_300(criteri):
    """Somma pesata sui trecentesimi: sum(peso * criterio)."""
    valida_criteri(criteri)
    return sum(PESI[k] * criteri[k] for k in PESI)


def punteggio(criteri):
    """Punteggio normalizzato tra 0 e 1: sum(peso x criterio / 3)."""
    return punteggio_300(criteri) / (100 * PUNTEGGIO_MAX_CRITERIO)


def livello(criteri):
    """Livello da 1 a 5 secondo le soglie della sezione 3.1."""
    p = punteggio_300(criteri)
    return 1 + sum(1 for soglia in SOGLIE_300 if p >= soglia)


def etichetta(liv):
    return ETICHETTE[liv]


def calcola(criteri, tipo=None, rimanda_a_ufficiale=True):
    """Restituisce criteri (dopo le regole), punteggio e livello."""
    if tipo is not None:
        criteri = applica_regole(criteri, tipo, rimanda_a_ufficiale)
    else:
        valida_criteri(criteri)
    return {
        "criteri": dict(criteri),
        "punteggio": round(punteggio(criteri), 4),
        "livello": livello(criteri),
        "etichetta": etichetta(livello(criteri)),
        "versione_metodo": VERSIONE_METODO,
    }
