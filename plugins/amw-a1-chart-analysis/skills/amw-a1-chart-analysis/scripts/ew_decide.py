"""Prompt 10/11 CP2: the confusion pair in the engine report (general logic, report only - nothing is ranked here).

Whenever the top two counts are within Policy.alternate_margin weight points, the report shows both counts, the
feature that tells them apart (from the book's form definitions) and the DECIDING LEVEL: the price whose closed-bar
break selects one count. Each count's invalidation and confirmation level is listed with the count it leaves standing;
the deciding level is the nearest of them to the last close that selects exactly one count.

`book_prior`: when a confusion-pair library (trade-data fixtures/ew_book_golden/confusion_pairs.yaml, prompt 10/11 CP1)
is available, the number of book cases of the same pair and which form the market confirmed there are attached as a
flagged "book prior" (information only: the counts' weights are not changed; live calibration, prompt 6 N4, replaces
it when enough live cases exist).
"""
from __future__ import annotations

from ew_types import Policy

MOTIVE = {"impulse", "leading", "ending", "diagonal"}

# The feature to watch per pair of base forms (book form definitions: subdivision 5-3-5 / 3-3-5 / 3-3-3-3-3, overlap,
# depth of B, the X wave). Keys are sorted pairs of ew_engine.base_pattern names.
FEATURES = {
    ("flat", "zigzag"): "subdivision of A (five = zigzag, three = flat) and depth of B (B at 90% of A or more = flat)",
    ("flat", "triangle"): "number of legs and subdivision: a triangle needs five three-wave legs inside converging "
                          "or expanding lines; a flat ends with a five-wave C",
    ("triangle", "zigzag"): "subdivision of the first leg (five = zigzag) and whether D and E stay inside the lines",
    ("double_zigzag", "zigzag"): "whether the move after C is an X (three) followed by a second zigzag",
    ("double_three", "double_zigzag"): "form of Y: a zigzag (double zigzag) or a flat / triangle (combination)",
    ("double_three", "flat"): "whether the sideways move continues with an X and a second three",
    ("double_three", "triangle"): "triangle lines holding five legs vs an X followed by a second three",
    ("leading", "impulse"): "overlap of wave 4 into wave 1 territory (diagonal) vs no overlap (impulse)",
    ("ending", "impulse"): "overlap of wave 4 into wave 1 territory and converging lines (diagonal)",
}


def _family(name: str) -> str:
    from ew_engine import base_pattern

    return base_pattern(name or "")


def feature(a: str, b: str) -> str:
    fa, fb = _family(a), _family(b)
    if fa == fb:
        return "same form at a different anchor: which pivot the count starts from (degree / origin)"
    got = FEATURES.get(tuple(sorted((fa, fb))))
    if got:
        return got
    if (fa in MOTIVE) != (fb in MOTIVE):
        return "five vs three subdivision of the current leg (motive vs corrective)"
    return "subdivision of the legs and the depth of the B / X wave"


def _levels(count: dict, tag: str) -> list[dict]:
    out = []
    inv = (count.get("invalidation") or {}).get("price")
    conf = (count.get("confirmation") or {}).get("price")
    if inv is not None:
        out.append({"price": float(inv), "kind": "invalidation", "of": tag,
                    "reason": (count.get("invalidation") or {}).get("reason")})
    if conf is not None:
        out.append({"price": float(conf), "kind": "confirmation", "of": tag,
                    "reason": (count.get("confirmation") or {}).get("reason")})
    return out


def deciding(primary: dict | None, alternate: dict | None, last: float | None, policy: Policy | None = None,
             prior: dict | None = None) -> dict | None:
    """The pair view when both counts exist and their weights differ by at most Policy.alternate_margin, else None.
    A level's break `selects` the count it leaves standing: breaking one count's invalidation selects the other count;
    a confirmation selects its own count. Levels on which both counts agree (same side, both survive or both fail) do
    not decide and are left out."""
    policy = policy or Policy()
    if not primary or not alternate or last is None:
        return None
    wp, wa = float(primary.get("weight") or 0), float(alternate.get("weight") or 0)
    if abs(wp - wa) > policy.alternate_margin:
        return None
    levels = []
    for count, tag in ((primary, "primary"), (alternate, "alternate")):
        d = int(count.get("direction") or 0)
        for lv in _levels(count, tag):
            other = "alternate" if tag == "primary" else "primary"
            lv["selects"] = other if lv["kind"] == "invalidation" else tag
            lv["side"] = "above" if lv["price"] > last else "below" if lv["price"] < last else "at"
            # Pending only: an invalidation still standing (against the count's direction), a confirmation not yet
            # closed beyond (in the count's direction). A passed level decides nothing any more.
            ahead = (lv["price"] - last) * d
            lv["pending"] = bool(d) and (ahead < 0 if lv["kind"] == "invalidation" else ahead > 0)
            levels.append(lv)
    # A level decides only if the other count does not fall / confirm at the same break (same side, beyond it).
    deciding_levels = []
    for lv in levels:
        clash = [o for o in levels if o is not lv and o["side"] == lv["side"] and o["selects"] != lv["selects"]
                 and abs(o["price"] - last) <= abs(lv["price"] - last)]
        clash = [o for o in clash if o["pending"]]
        if lv["pending"] and lv["side"] != "at" and not clash:
            deciding_levels.append(lv)
    best = min(deciding_levels, key=lambda lv: abs(lv["price"] - last)) if deciding_levels else None
    out = {"primary": primary.get("pattern"), "alternate": alternate.get("pattern"),
           "weights": [round(wp, 1), round(wa, 1)], "margin": policy.alternate_margin,
           "feature": feature(primary.get("pattern"), alternate.get("pattern")), "levels": levels,
           "deciding_level": None if best is None else {
               "price": best["price"], "break": "close " + best["side"], "selects": best["selects"],
               "selects_pattern": primary.get("pattern") if best["selects"] == "primary" else alternate.get("pattern"),
               "basis": f'{best["of"]} {best["kind"]}'},
           "break_semantics": policy.break_semantics}
    if prior:
        out["book_prior"] = dict(prior, flag="book prior")
    return out


def _form(entry: dict, *keys) -> str | None:
    """A pair entry's form as an engine base pattern: `form_a` / `form_1` (text or {form: text}), free text mapped by
    golden_cases.pattern_key; None when it names no form ("not decided")."""
    from golden_cases import pattern_key

    for k in keys:
        v = entry.get(k)
        if isinstance(v, dict):
            v = v.get("form")
        if v:
            return pattern_key(v) or (_family(str(v)) if str(v).replace("_", "").isalpha() else None)
    return None


def _count(entry: dict) -> int:
    """Cases one library entry stands for: `count` of a grouped entry (CP1 part B), else 1."""
    n = entry.get("count")
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 1


def book_prior(primary: str | None, alternate: str | None, library: list[dict] | None) -> dict | None:
    """CP1 library frequency of this pair (information only): cases and which form the market confirmed."""
    if not library or not primary or not alternate:
        return None
    pair = tuple(sorted((_family(primary), _family(alternate))))
    hits, confirmed = [], {}
    for p in library:
        if not isinstance(p, dict):
            continue
        fa, fb = _form(p, "form_a", "form_1"), _form(p, "form_b", "form_2")
        if not fa or not fb or tuple(sorted((fa, fb))) != pair:
            continue
        hits.append(p)
        n = _count(p)                                         # a grouped entry carries its case count
        c = _form(p, "confirmed", "market_confirmed")
        if c:
            confirmed[c] = confirmed.get(c, 0) + n
    if not hits:
        return None
    return {"pair": list(pair), "cases": sum(_count(p) for p in hits), "confirmed": confirmed,
            "ids": [p.get("id") for p in hits if p.get("id")]}


def marathi_lines(view: dict | None) -> list[str]:
    """The report section (tables only)."""
    if not view:
        return []
    d = view.get("deciding_level") or {}
    rows = ["", "## दोन counts जवळ (confusion pair)", "| बाब | मूल्य |", "|---|---|",
            f'| Primary / Alternate | {view["primary"]} ({view["weights"][0]}) / {view["alternate"]} '
            f'({view["weights"][1]}) |',
            f'| पाहायचे वैशिष्ट्य | {view["feature"]} |',
            f'| DECIDING LEVEL | {d.get("price", "-")} ({d.get("break", "-")}, closed bar) -> {d.get("selects_pattern", "-")} |']
    for lv in view["levels"]:
        rows.append(f'| {lv["of"]} {lv["kind"]} | {lv["price"]} ({lv["side"]}) -> {lv["selects"]} |')
    if view.get("book_prior"):
        bp = view["book_prior"]
        rows.append(f'| book prior | {bp["cases"]} cases, confirmed {bp["confirmed"]} |')
    return rows
