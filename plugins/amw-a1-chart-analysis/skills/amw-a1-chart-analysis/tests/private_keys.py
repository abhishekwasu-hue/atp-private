"""Private answer keys: read from a local trade-data checkout, never stored in this public repository.

Set AMW_TRADE_DATA (fallback AMW_GOLDEN_DIR) to the trade-data checkout; the keys live in fixtures/amw_keys/<key>.json
there. Without the variable or the file, load() returns None and the key tests skip (CI)."""
import json
import os
from pathlib import Path

REASON = "private answer key (AMW_TRADE_DATA)"


def root():
    base = os.environ.get("AMW_TRADE_DATA") or os.environ.get("AMW_GOLDEN_DIR")
    return Path(base) if base else None


def load(name):
    """The key as a dict, or None when the variable is unset or the file is missing."""
    base = root()
    path = base / "fixtures" / "amw_keys" / f"{name}.json" if base else None
    if not path or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
