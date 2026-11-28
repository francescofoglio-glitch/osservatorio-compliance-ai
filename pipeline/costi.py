"""Tetto di spesa e registro dei consumi (CLAUDE.md, sezione 11, punto 2).

Budget: 10 euro al mese, credito prepagato, senza ricarica automatica. Tetto
giornaliero di partenza: circa un trentesimo del mese, con un margine per i
picchi. Prima di ogni chiamata si stima il costo; se superasse il tetto la
pipeline si ferma in modo ordinato (BudgetEsaurito). Il consumo reale, letto
dalla risposta, finisce in data/costi.json.

I prezzi sono in dollari per milione di token (prezzi pubblici del 2026-11).
Si confrontano con il budget in euro senza conversione (1 dollaro = 1 euro):
è una scelta prudente, perché sovrastima la spesa in euro. Un modello senza
prezzo noto non si usa: meglio fermarsi che indovinare.
"""

import json
from pathlib import Path

PREZZI_USD_PER_MTOK = {
    "claude-haiku-5-5": (0.10, 0.50),   # fino a 100.000 token di prompt
    "claude-sonnet-5-5": (2.00, 10.00),
}
CARATTERI_PER_TOKEN_STIMA = 2.8  # prudente: italiano e inglese stanno tra 3,5 e 4
MAX_GIORNI_STORICO = 400


class BudgetEsaurito(Exception):
    """La prossima chiamata supererebbe il tetto giornaliero o mensile."""


def stima_token(testo):
    return int(len(testo) / CARATTERI_PER_TOKEN_STIMA) + 1


def costo(modello, token_input, token_output):
    if modello not in PREZZI_USD_PER_MTOK:
        raise KeyError(f"prezzo non noto per il modello {modello}")
    p_in, p_out = PREZZI_USD_PER_MTOK[modello]
    return (token_input * p_in + token_output * p_out) / 1_000_000


class Budget:
    def __init__(self, percorso, oggi, tetto_giornaliero, budget_mensile, margine=0.10):
        self.percorso = Path(percorso)
        self.oggi = oggi  # "AAAA-MM-GG"
        self.tetto_giornaliero = float(tetto_giornaliero)
        self.budget_mensile = float(budget_mensile)
        self.margine = float(margine)
        self.interrotta = False
        self.chiamate = 0
        self._dati = {"versione": 1, "valuta": "EUR", "consumo": []}
        if self.percorso.exists():
            self._dati = json.loads(self.percorso.read_text(encoding="utf-8"))
        self._dati["budget_mensile"] = self.budget_mensile
        self._dati["tetto_giornaliero"] = self.tetto_giornaliero
        self._dati.setdefault("consumo", [])

    # --- lettura -------------------------------------------------------
    def _voce_oggi(self):
        for v in self._dati["consumo"]:
            if v["data"] == self.oggi:
                return v
        v = {"data": self.oggi, "chiamate": 0, "input_token": 0, "output_token": 0,
             "costo_eur": 0.0, "per_modello": {}, "interrotta": False}
        self._dati["consumo"].append(v)
        return v

    @property
    def speso_oggi(self):
        return sum(v["costo_eur"] for v in self._dati["consumo"] if v["data"] == self.oggi)

    @property
    def speso_mese(self):
        mese = self.oggi[:7]
        return sum(v["costo_eur"] for v in self._dati["consumo"] if v["data"][:7] == mese)

    @property
    def tetto_effettivo(self):
        return self.tetto_giornaliero * (1 - self.margine)

    # --- controllo e registro -------------------------------------------
    def verifica(self, modello, testo_input, max_output):
        """Stima il costo massimo della chiamata e solleva BudgetEsaurito se sfora."""
        stima = costo(modello, stima_token(testo_input), max_output)
        if self.speso_oggi + stima > self.tetto_effettivo or self.speso_mese + stima > self.budget_mensile:
            self.interrotta = True
            self._voce_oggi()["interrotta"] = True
            raise BudgetEsaurito(
                f"tetto raggiunto: speso oggi {self.speso_oggi:.4f}, stima {stima:.4f}, "
                f"tetto {self.tetto_effettivo:.4f} EUR"
            )
        return stima

    def registra(self, modello, token_input, token_output):
        c = costo(modello, token_input, token_output)
        v = self._voce_oggi()
        v["chiamate"] += 1
        v["input_token"] += token_input
        v["output_token"] += token_output
        v["costo_eur"] = round(v["costo_eur"] + c, 6)
        m = v["per_modello"].setdefault(modello, {"chiamate": 0, "input_token": 0, "output_token": 0, "costo_eur": 0.0})
        m["chiamate"] += 1
        m["input_token"] += token_input
        m["output_token"] += token_output
        m["costo_eur"] = round(m["costo_eur"] + c, 6)
        self.chiamate += 1
        return c

    def salva(self):
        self._dati["consumo"] = sorted(self._dati["consumo"], key=lambda v: v["data"])[-MAX_GIORNI_STORICO:]
        self.percorso.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.percorso.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._dati, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.percorso)

    def riepilogo(self):
        v = self._voce_oggi()
        return (
            f"Consumo di oggi: {v['chiamate']} chiamate, {v['input_token']} token in ingresso, "
            f"{v['output_token']} in uscita, {v['costo_eur']:.4f} EUR su un tetto di "
            f"{self.tetto_giornaliero:.2f} EUR (mese: {self.speso_mese:.4f} su {self.budget_mensile:.2f} EUR)"
            + (". Interrotta per tetto raggiunto." if self.interrotta else ".")
        )
