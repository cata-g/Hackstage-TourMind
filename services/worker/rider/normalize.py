"""Equipment names (21 §5.1 step 5, D02 §7): lower case, no diacritics, no spaces or hyphens, then the aliases.

`normalize("Shure SM-58") == "shuresm58"`, `normalize("floor monitor") == "wedge"`. The aliases and the equivalents
come from contracts/data/ (the same files for the rider and the venue sheet).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

_STRIP = re.compile(r"[\s\-_.·/]+")


def contracts_dir() -> Path:
    if os.environ.get("CONTRACTS_DIR"):
        return Path(os.environ["CONTRACTS_DIR"])
    return Path(__file__).resolve().parents[3] / "contracts"


def squash(text: str) -> str:
    """Lower case, without diacritics, spaces, hyphens and dots: „DI activă” → „diactiva”."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return _STRIP.sub("", text)


@lru_cache
def aliases() -> dict[str, str]:
    """Squashed variant → key; every key also maps to itself."""
    data = json.loads((contracts_dir() / "data" / "equipment_aliases.json").read_text(encoding="utf-8"))
    table: dict[str, str] = {}
    for key, variants in data.items():
        table[squash(key)] = key
        for variant in variants:
            table[squash(variant)] = key
    return table


@lru_cache
def equivalents() -> dict[str, list[str]]:
    """Requested key → venue keys accepted as yellow („echivalent, de confirmat”)."""
    return json.loads((contracts_dir() / "data" / "equipment_equivalents.json").read_text(encoding="utf-8"))


def normalize(item: str) -> str:
    key = squash(item)
    return aliases().get(key, key)
