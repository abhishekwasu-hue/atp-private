"""Prompt 10/11 NX: up to two nearest book examples for an analysis report.

Rule (order NX): golden cases with the same pattern and position, and the same instrument class when available (e.g.
commodity for XAUUSD). Ranking: the pattern must match; a position match ranks first, then an instrument-class match,
then book order. The result lists figure IDs and trade-data paths; the image path is given only when the local
trade-data checkout (AMW_GOLDEN_DIR / AMW_TRADE_DATA) is present - nothing private is bundled in this code.
"""
from __future__ import annotations

import re

import golden_cases as GC

_CACHE: dict = {}


def library(base=None) -> list[dict]:
    """(stem, figure, book, file, pattern key, position text, instrument class) of every expected file; cached."""
    base = base or GC.golden_dir()
    if base is None:
        return []
    key = str(base)
    if key in _CACHE:
        return _CACHE[key]
    rows = []
    folder = base / "expected"
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        try:
            exp = GC.load_expected(path.stem, base)
        except Exception:                                    # an unreadable file is skipped, never guessed
            continue
        if not exp:
            continue
        for p in exp["patterns"]:
            if p["key"]:
                rows.append({"stem": path.stem, "figure": exp["figure"], "book": exp["book"], "file": exp["file"],
                             "pattern": p["key"], "position": p["position"], "case_type": exp["case_type"],
                             "instrument_class": GC.instrument_class(exp["instrument"])})
    _CACHE[key] = rows
    return rows


def _position_match(engine_position, text: str) -> bool:
    if engine_position in (None, ""):
        return False
    pos = str(engine_position)
    return bool(re.search(rf"(wave\s*|[\[\(\{{]){re.escape(pos)}\b|position\s*{re.escape(pos)}\b", text, re.I))


def nearest(pattern: str | None, position=None, instrument_class: str | None = None, *, limit: int = 2,
            exclude: str | None = None, base=None) -> list[dict]:
    from ew_engine import base_pattern

    if not pattern:
        return []
    want = base_pattern(pattern)
    rows = [r for r in library(base) if r["pattern"] == want and r["stem"] != exclude]
    scored = []
    seen = set()
    for i, r in enumerate(rows):
        if r["stem"] in seen:
            continue
        pm = _position_match(position, r["position"])
        im = bool(instrument_class and r["instrument_class"] == instrument_class)
        scored.append((-(2 * pm + im), r["case_type"] != "golden", i, r, pm, im))
        seen.add(r["stem"])
    scored.sort(key=lambda s: s[:3])
    base = base or GC.golden_dir()
    out = []
    for *_, r, pm, im in scored[:limit]:
        image = base / r["file"] if base and r["file"] and (base / r["file"]).is_file() else None
        out.append({"figure": f'{r["book"]} Fig {r["figure"]}', "stem": r["stem"], "pattern": r["pattern"],
                    "position_match": pm, "instrument_class_match": im,
                    "path": f'fixtures/ew_book_golden/{r["file"]}' if r["file"] else None,
                    "image": str(image) if image else None})
    return out


def marathi_lines(items: list[dict]) -> list[str]:
    if not items:
        return []
    rows = ["", "## जवळचे पुस्तकातील उदाहरण (NX)", "| figure | pattern | position जुळले | trade-data path |",
            "|---|---|---|---|"]
    rows += [f'| {i["figure"]} | {i["pattern"]} | {"हो" if i["position_match"] else "नाही"} | {i["path"]} |'
             for i in items]
    return rows
