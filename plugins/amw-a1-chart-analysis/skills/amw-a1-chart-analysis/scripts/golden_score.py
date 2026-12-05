"""Prompt 10/11 GT4: score one golden case (expected file vs extraction + engine report).

Per case: extraction quality; form PRIMARY_MATCH / ALT_MATCH / MISS; label agreement % (x within Policy.golden_x_tol of
the image width, price within the case's read tolerance); key levels reproduced; any discard (rule ID) of a count the
book shows as valid; a reason code for each non-match: EXTRACTION / DEGREE / ALTERNATE / ENGINE / BOOK-AMBIGUOUS.

Prices: the expected file holds the book's printed prices; a chart axis may print them in another unit (e.g. x100).
The unit factor is the power of ten that brings the expected label prices into the extracted chart's price range
(OPEN_QUESTIONS Q76); nothing else is rescaled. Shape cases (class D) compare normalised heights and score form and
label order only.
"""
from __future__ import annotations

import math

from ew_types import Policy

PRIMARY_MATCH, ALT_MATCH, MISS = "PRIMARY_MATCH", "ALT_MATCH", "MISS"
REASONS = ("EXTRACTION", "DEGREE", "ALTERNATE", "ENGINE", "BOOK-AMBIGUOUS")


def count_labels(count: dict | None) -> list[dict]:
    """The engine count's labels at its anchors: [{label, t, price}] (anchor 0 is the origin, not labelled)."""
    from ew_overlay import _labels

    if not count:
        return []
    names = _labels(str(count.get("pattern", "")))
    out = []
    for k, a in enumerate(count.get("anchors", [])[1:]):
        if k < len(names):
            out.append({"label": names[k], "t": a[0], "price": float(a[1])})
    return out


def unit_factor(expected: dict, bars: list[dict]) -> float:
    prices = [lb["price"] for lb in expected["labels"] if lb["price"]] + [k["level"] for k in expected["key_levels"]]
    if not prices or not bars or expected["case_type"] == "shape":
        return 1.0
    lo = min(b["low"] for b in bars)
    hi = max(b["high"] for b in bars)
    mid_chart = math.sqrt(max(lo, 1e-12) * max(hi, 1e-12)) if lo > 0 else (lo + hi) / 2
    mid_exp = sorted(prices)[len(prices) // 2]
    if mid_chart <= 0 or mid_exp <= 0:
        return 1.0
    return 10.0 ** round(math.log10(mid_chart / mid_exp))


def _tolerance(label_tol, span: float, policy: Policy) -> float:
    return float(label_tol) if label_tol else policy.golden_price_tol * span


def _x_of(t, bars, width):
    bar = next((b for b in bars if b["t"] == t), None)
    return None if bar is None or not width else bar["x"] / width


def label_agreement(exp_labels: list[dict], count: dict | None, bars: list[dict], width: int, factor: float,
                    span: float, policy: Policy) -> dict:
    """Matched / missed expected labels of one degree group against one engine count."""
    eng = count_labels(count)
    for e in eng:
        e["x"] = _x_of(e["t"], bars, width)
    matched, missed = [], []
    for lb in exp_labels:
        if lb["x"] is None:
            continue
        tol = _tolerance(lb["tol"], span / factor, policy)          # book units
        hit = None
        for e in eng:
            if e["label"] != lb["base"] or e["x"] is None or abs(e["x"] - lb["x"]) > policy.golden_x_tol:
                continue
            if lb["price"] is not None and abs(e["price"] / factor - lb["price"]) > tol:
                continue
            hit = e
            break
        (matched if hit else missed).append({**lb, "engine": hit})
    total = len(matched) + len(missed)
    return {"matched": matched, "missed": missed, "pct": round(100.0 * len(matched) / total, 1) if total else None}


def _groups(labels: list[dict]) -> dict:
    groups = {}
    for lb in labels:
        groups.setdefault(lb["degree"], []).append(lb)
    return groups


LABEL_SETS = {"impulse": set("12345"), "leading": set("12345"), "ending": set("12345"), "zigzag": set("ABC"),
              "flat": set("ABC"), "triangle": set("ABCDE"), "double_zigzag": set("WXY"), "double_three": set("WXY"),
              "triple_zigzag": set("WXYZ"), "triple_three": set("WXYZ")}


def main_group(expected: dict) -> str | None:
    """The degree group of the book's first pattern: the group holding most labels of that pattern's label set."""
    groups = _groups(expected["labels"])
    if not groups:
        return None
    key = next((p["key"] for p in expected["patterns"] if p["key"]), None)
    wanted = LABEL_SETS.get(key, set())
    return max(groups, key=lambda g: (sum(lb["base"] in wanted for lb in groups[g]), len(groups[g])))


def _family(name):
    from ew_engine import base_pattern

    return base_pattern(name or "")


def label_order_ok(expected: dict, count: dict | None) -> bool:
    """Shape cases: the engine labels, in time order, are the book's labels of the main group in the same order."""
    grp = _groups(expected["labels"]).get(main_group(expected) or "", [])
    book = [lb["base"] for lb in sorted(grp, key=lambda lb: lb["x"] if lb["x"] is not None else 0)]
    eng = [e["label"] for e in count_labels(count)]
    return bool(book) and all(b in eng for b in book) and [e for e in eng if e in book] == book


def score_case(expected: dict, extraction: dict, report: dict | None, policy: Policy | None = None) -> dict:
    policy = policy or Policy()
    out = {"case_type": expected["case_type"], "extraction": extraction.get("status"),
           "extraction_quality": extraction.get("quality"), "extraction_reasons": extraction.get("reasons"),
           "form": MISS, "reason": None, "label_pct": None, "key_levels": None, "discards": [],
           "expected_patterns": [p["key"] for p in expected["patterns"]],
           "engine_primary": None, "engine_alternate": None, "matched": [], "missed": []}
    if extraction.get("status") != "OK" or not report:
        out["reason"] = "EXTRACTION"
        out["missed"] = [lb for lb in expected["labels"]]
        return out
    bars = extraction["bars"]
    width = extraction["image_size"][0]
    factor = unit_factor(expected, bars)
    span = (max(b["high"] for b in bars) - min(b["low"] for b in bars)) if bars else 0.0
    primary, alternate = report.get("primary"), report.get("alternate")
    ranked = [c for c in report.get("ranked", []) if c is not primary][:policy.golden_alt_rank]
    out["engine_primary"] = primary and primary.get("pattern")
    out["engine_alternate"] = alternate and alternate.get("pattern")
    out["unit_factor"] = factor
    keys = {p["key"] for p in expected["patterns"] if p["key"]}
    alt_keys = {a["key"] for a in expected["alternates"] if a["key"]}
    fam_p = _family(out["engine_primary"]) if primary else None
    others = {_family(c.get("pattern")) for c in ([alternate] if alternate else []) + ranked}
    if fam_p and fam_p in keys:
        out["form"] = PRIMARY_MATCH
    elif (keys & others) or (fam_p and fam_p in alt_keys):
        out["form"] = ALT_MATCH
    if expected["case_type"] == "shape":
        out["label_order"] = label_order_ok(expected, primary)
    # Labels: the main degree group against the primary (and the best other count), every group for DEGREE.
    groups = _groups(expected["labels"])
    main = main_group(expected)
    candidates = [c for c in [primary, alternate] + ranked if c]
    best = None
    for c in candidates:
        got = label_agreement(groups.get(main, []), c, bars, width, factor, span, policy)
        if got["pct"] is not None and (best is None or got["pct"] > best["pct"]):
            best = dict(got, count=c.get("pattern"))
        if c is primary and got["pct"] is not None:
            out["label_pct"] = got["pct"]
            out["matched"], out["missed"] = got["matched"], got["missed"]
    out["label_pct_best"] = best and best["pct"]
    other_best = 0.0
    for g, labels in groups.items():
        if g == main:
            continue
        for c in candidates:
            got = label_agreement(labels, c, bars, width, factor, span, policy)
            other_best = max(other_best, got["pct"] or 0.0)
    # Key levels: any engine level / anchor within the read tolerance.
    engine_prices = [float(lv["price"]) for lv in report.get("levels", []) if lv.get("price") is not None]
    engine_prices += [float(a[1]) for c in candidates for a in c.get("anchors", [])]
    engine_prices += [float(c["price"]) for c in report.get("clusters", []) if c.get("price") is not None]
    if expected["key_levels"] and expected["case_type"] != "shape":
        tol = policy.golden_price_tol * span
        hits = [k for k in expected["key_levels"] if any(abs(p - k["level"] * factor) <= tol for p in engine_prices)]
        out["key_levels"] = {"reproduced": len(hits), "total": len(expected["key_levels"]),
                             "levels": [k["what"] for k in hits]}
    # Discards: a rejected count of a book form whose anchors sit on the book's labelled prices.
    book_prices = [lb["price"] * factor for lb in groups.get(main, []) if lb["price"] is not None]
    for rc in report.get("rejected_counts", []):
        if _family(rc.get("pattern")) not in keys or not book_prices:
            continue
        near = sum(1 for p in rc.get("anchors", []) if any(abs(float(p) - b) <= policy.golden_price_tol * span
                                                             for b in book_prices))
        if near >= 3:
            out["discards"].append({"pattern": rc.get("pattern"), "rule_ids": rc.get("failed_ids", []),
                                    "failed": rc.get("failed", [])})
    # Reason code for a non-match.
    full = out["form"] == PRIMARY_MATCH and (out["label_pct"] is None or out["label_pct"] >= 100.0)
    if not full:
        ambiguous = bool(alt_keys) or any(" or " in lb["label"] for lb in expected["labels"])
        if out["form"] == ALT_MATCH:
            out["reason"] = "ALTERNATE"
        elif other_best > (out["label_pct"] or 0.0) and other_best > 0:
            out["reason"] = "DEGREE"
        elif out["form"] == MISS and ambiguous:
            out["reason"] = "BOOK-AMBIGUOUS"
        else:
            out["reason"] = "ENGINE"
    out["deciding"] = report.get("deciding")
    return out
