"""Build del sito statico (CLAUDE.md, sezione 4, passo 7).

Copia data/latest.json in site/data/, dove il sito lo legge con un percorso
relativo. Il sito non ha altri passaggi di compilazione.

    python -m pipeline.build
"""

import shutil
import sys
from pathlib import Path


def costruisci(radice="."):
    radice = Path(radice)
    origine = radice / "data" / "latest.json"
    if not origine.exists():
        raise FileNotFoundError("data/latest.json non esiste: eseguire prima la pipeline")
    destinazione = radice / "site" / "data" / "latest.json"
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origine, destinazione)
    return destinazione


if __name__ == "__main__":
    try:
        print(f"Copiato in {costruisci()}")
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
