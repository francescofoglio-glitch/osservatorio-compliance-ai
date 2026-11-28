"""Interfaccia verso i modelli (CLAUDE.md, sezione 4, passi 3, 4 e 5).

In fase 1 esiste solo `ModelloProva`, che non chiama nessun servizio: legge
risposte simulate da tests/fixtures/risposte_modello.json. La fase 2 aggiunge
l'implementazione con le API Anthropic, con la stessa interfaccia:

    prefiltro(voce)  -> {"pertinente": bool, "categoria": str | None}
    classifica(voce) -> dict con i campi descritti in notizie.costruisci_notizia
"""

import json
from pathlib import Path

from .deduplica import url_canonico


class ModelloProva:
    nome = "prova"

    def __init__(self, percorso):
        dati = json.loads(Path(percorso).read_text(encoding="utf-8"))
        self.risposte = dati["risposte"]
        self.chiamate = 0  # nessuna chiamata a servizi esterni: resta sempre a zero costo

    def _risposta(self, voce):
        return self.risposte.get(url_canonico(voce["url"]))

    def prefiltro(self, voce):
        r = self._risposta(voce)
        if not r or not r.get("pertinente"):
            return {"pertinente": False, "categoria": None}
        return {"pertinente": True, "categoria": r.get("categoria")}

    def classifica(self, voce):
        r = self._risposta(voce)
        return dict(r) if r else None
