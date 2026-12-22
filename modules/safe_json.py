"""
HAMIOS — JSON-bestanden met gegevens van de gebruiker veilig lezen en schrijven.

  write(pad, data)   via een tijdelijk bestand: nooit half geschreven
  set_aside(pad)     een beschadigd bestand bewaren als '<naam>.damaged', zodat een
                     nieuwe versie het niet ongezien overschrijft
"""

from __future__ import annotations

import json
import os


def write(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def set_aside(path: str) -> str:
    """Hernoem een onleesbaar bestand; geeft de nieuwe naam ("" als dat niet lukte).
    Eerdere beschadigde versies blijven staan (.damaged, .damaged2, …)."""
    n, target = 1, path + ".damaged"
    while os.path.exists(target):
        n += 1
        target = f"{path}.damaged{n}"
    try:
        os.replace(path, target)
    except OSError:
        return ""
    print(f"Beschadigd bestand bewaard als {target}")
    return target
