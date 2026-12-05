"""Prompt 10/11 GT1 / GT2: the golden case list and the expected files, read from a local trade-data checkout.

Nothing private lives in this public code: the case index (INDEX.md), the images and the expected files are read from
AMW_GOLDEN_DIR (the fixtures/ew_book_golden folder) or AMW_TRADE_DATA (the trade-data root). Without either, every
function returns empty results and the dependent tests skip.

GT1 selection: scored = class G of section A, and every section-B figure whose tags include a structure tag (pattern
names, wave labelling, fib-*, channel, gap, divergence, relabel). Section-B figures with trade tags only are kept, not
scored. Shape cases = class D (form and label order only). Excluded: classes H and X.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

TRADE_TAGS = {"options-trade", "entry-mark", "exit-mark", "trailing-stop", "stop-placement", "trade-result",
              "trade-management", "risk-reward", "scaling-in", "advert"}
STRUCTURE_WORDS = ("impulse", "zigzag", "flat", "triangle", "diagonal", "double", "triple", "combination",
                   "truncation", "wave-labeling", "wave-labelling", "relabel", "channel", "gap", "divergence", "wedge",
                   "extension", "throw-over", "fifth", "third", "fourth", "pattern")


def golden_dir() -> Path | None:
    """The ew_book_golden folder: AMW_GOLDEN_DIR when it holds INDEX.md, else AMW_TRADE_DATA/fixtures/ew_book_golden."""
    for var, sub in (("AMW_GOLDEN_DIR", ""), ("AMW_GOLDEN_DIR", "fixtures/ew_book_golden"),
                     ("AMW_TRADE_DATA", "fixtures/ew_book_golden")):
        base = os.environ.get(var)
        if base and (Path(base) / sub / "INDEX.md").is_file():
            return Path(base) / sub
    return None


def trade_data_dir() -> Path | None:
    """The trade-data root (AMW_TRADE_DATA, else two levels above the golden folder)."""
    base = os.environ.get("AMW_TRADE_DATA")
    if base and Path(base).is_dir():
        return Path(base)
    g = golden_dir()
    return g.parents[1] if g and g.parent.name == "fixtures" else None


def is_structure_tag(tag: str) -> bool:
    tag = tag.strip().lower()
    return tag.startswith("fib-") or any(w in tag for w in STRUCTURE_WORDS)


def parse_index(text: str) -> list[dict]:
    """Every table row of INDEX.md as a case: section (A / B), class, figure, file, stem, what, tags, group (the
    section-B trade case heading, in book order)."""
    cases, section, group, order = [], None, None, 0
    for line in text.splitlines():
        if line.startswith("## "):
            section = "A" if line[3:].startswith("A") else "B" if line[3:].startswith("B") else None
            group = None
            continue
        if line.startswith("### "):
            group = line[4:].strip()
            continue
        if not line.startswith("|") or section is None:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or cells[0] in ("class", "figure") or set(cells[0]) <= set("-: "):
            continue
        if section == "A" and len(cells) >= 5:
            klass, figure, file, what, tags = cells[0], cells[1], cells[2], cells[3], cells[4]
        elif section == "B" and len(cells) >= 5:
            klass, figure, file, what, tags = "G", cells[0], cells[1], cells[3], cells[4]
        else:
            continue
        order += 1
        cases.append({"section": section, "class": klass, "figure": figure, "file": file, "stem": Path(file).stem,
                      "what": what, "tags": [t.strip() for t in tags.split(",") if t.strip()], "group": group,
                      "order": order, "book": "EWP" if section == "A" else "Gorman"})
    return cases


def select(cases: list[dict]) -> dict:
    """GT1: {scored, shape, kept, excluded} lists of cases (each gets `selection`)."""
    out = {"scored": [], "shape": [], "kept": [], "excluded": []}
    for c in cases:
        if c["class"] in ("H", "X"):
            kind = "excluded"
        elif c["class"] == "D":
            kind = "shape"
        elif c["section"] == "A":
            kind = "scored"
        else:
            kind = "scored" if any(is_structure_tag(t) and t not in TRADE_TAGS for t in c["tags"]) else "kept"
        out[kind].append(dict(c, selection=kind))
    return out


def load_cases(base: Path | None = None) -> list[dict]:
    base = base or golden_dir()
    if not base or not (base / "INDEX.md").is_file():
        return []
    return parse_index((base / "INDEX.md").read_text(encoding="utf-8"))


def trade_sequences(cases: list[dict]) -> list[dict]:
    """RP: section-B trade cases, each the figures of one heading in book order (only figures with an image file)."""
    seqs = {}
    for c in cases:
        if c["section"] == "B" and c["group"] and not c["group"].lower().startswith("pages without"):
            seqs.setdefault(c["group"], []).append(c)
    return [{"case": name, "steps": sorted(steps, key=lambda s: s["order"])} for name, steps in seqs.items()
            if len(steps) >= 2]


# ---- GT2 expected files -------------------------------------------------------------------------------------------

_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}


def base_label(label) -> str:
    """'(W)' / '[iii]' / 'B or 2' first part -> 'W' / '3': the label without degree marks, roman numerals as digits,
    letters in upper case."""
    text = str(label).strip()
    text = text.split(" or ")[0].strip()
    core = re.sub(r"[\[\]\(\)\{\}<>]", "", text).strip()
    if core.lower() in _ROMAN and core.lower() == core:
        return str(_ROMAN[core.lower()])
    return core.upper()


def degree_mark(label) -> str:
    """The printed degree marks of a label: brackets / parentheses / roman case (the degree group of the label)."""
    text = str(label).strip().split(" or ")[0]
    core = re.sub(r"[\[\]\(\)\{\}<>]", "", text).strip()
    marks = "".join(ch for ch in text if ch in "[](){}<>")
    case = "roman" if core.lower() in _ROMAN and core.islower() else \
        "lower" if core.isalpha() and core.islower() else "upper" if core.isalpha() else "digit"
    return f"{marks[:1]}{marks[-1:] if len(marks) > 1 else ''}:{case}"


PATTERN_ALIASES = (("double zigzag", "double_zigzag"), ("triple zigzag", "triple_zigzag"),
                   ("double three", "double_three"), ("triple three", "triple_three"),
                   ("combination", "double_three"), ("leading", "leading"), ("ending", "ending"),
                   ("wedge", "ending"), ("diagonal", "ending"), ("flat", "flat"), ("triangle", "triangle"),
                   ("zigzag", "zigzag"), ("truncat", "impulse"), ("impulse", "impulse"), ("five", "impulse"),
                   ("extension", "impulse"))


def pattern_key(name) -> str | None:
    """A book pattern name -> the engine's base pattern (ew_engine.base_pattern names). None when not a pattern."""
    text = str(name or "").lower().replace("_", " ").replace("-", " ")
    for word, key in PATTERN_ALIASES:
        if word in text:
            return key
    return None


def _num(v):
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def normalise(raw: dict) -> dict:
    """An expected file -> one shape the harness reads (missing parts empty, never invented)."""
    raw = raw or {}
    labels = []
    for item in raw.get("labels") or []:
        if not isinstance(item, dict) or item.get("label") is None:
            continue
        labels.append({"label": str(item["label"]), "base": base_label(item["label"]),
                       "degree": str(item.get("degree") or degree_mark(item["label"])),
                       "x": _num(item.get("approx_x_fraction", item.get("x"))),
                       "price": _num(item.get("price")),
                       "tol": _num(item.get("price_tol", item.get("tolerance")))})
    patterns = []
    for p in raw.get("patterns") or ([raw["pattern"]] if raw.get("pattern") else []):
        name = p.get("pattern") if isinstance(p, dict) else p
        patterns.append({"pattern": str(name), "key": pattern_key(name),
                         "position": str(p.get("position") or "") if isinstance(p, dict) else ""})
    alternates = []
    for a in raw.get("alternates") or []:
        if isinstance(a, dict):
            name = a.get("pattern") or a.get("alternate") or a.get("form") or a.get("label") or ""
            text = " ".join(str(v) for v in a.values())
        else:
            name = text = str(a)
        alternates.append({"text": text, "key": pattern_key(name) or pattern_key(text)})
    levels = []
    for k in raw.get("key_levels") or []:
        v = _num(k.get("level", k.get("price"))) if isinstance(k, dict) else _num(k)
        if v is not None:
            levels.append({"level": v, "what": str(k.get("what", "")) if isinstance(k, dict) else ""})
    src = raw.get("source") or {}
    return {"unreviewed": bool(raw.get("unreviewed", True)), "case_type": raw.get("case_type") or "golden",
            "book": src.get("book"), "figure": str(src.get("figure", "")), "file": src.get("file"),
            "index_class": src.get("index_class"), "instrument": raw.get("instrument"),
            "timeframe": raw.get("timeframe"), "scale": raw.get("scale"), "labels": labels, "patterns": patterns,
            "alternates": alternates, "key_levels": levels, "ratios": list(raw.get("ratios") or []),
            "open_points": list(raw.get("open_points") or [])}


def load_expected(stem: str, base: Path | None = None) -> dict | None:
    """The normalised expected file of a case, or None when it does not exist (yet)."""
    import yaml

    base = base or golden_dir()
    path = base / "expected" / f"{stem}.yaml" if base else None
    if not path or not path.is_file():
        return None
    return normalise(yaml.safe_load(path.read_text(encoding="utf-8")))


def instrument_class(text) -> str | None:
    """'commodity' / 'index' / 'fx' / 'stock' from an instrument name (NX); None when unknown."""
    t = str(text or "").lower()
    if any(w in t for w in ("gold", "silver", "oil", "coffee", "soybean", "heating", "copper", "crude", "xau")):
        return "commodity"
    if any(w in t for w in ("dow", "djia", "s&p", "nifty", "index", "nasdaq", "sensex")):
        return "index"
    if any(w in t for w in ("dollar", "euro", "fx", "aud", "usd", "yen", "bond")):
        return "fx_rates"
    return "stock" if t else None
