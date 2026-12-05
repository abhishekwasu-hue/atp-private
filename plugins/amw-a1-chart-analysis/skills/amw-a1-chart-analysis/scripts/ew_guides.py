"""M4 guideline scorer: book GUIDE items as scored evidence. A guide never rejects a count.

Source: notes_VisualGuideEW_IMPLEMENTATION.md sections 2-4 (Visual Guide to Elliott Wave Trading, App. A).
Each guide returns {"status": PASS | WARN | INSUFFICIENT_DATA, ...detail}. Missing evidence (no bars, no subwaves,
unknown B form) or an unset policy tolerance gives INSUFFICIENT_DATA, never PASS. Guides that do not apply to the
pattern are omitted.

Score = the number of guides whose status is PASS (WARN and INSUFFICIENT_DATA add 0). It is a plain count so it is
easy to audit; the count manager (M6) ranks by rule status first and uses this score second.

Inputs
  count  the ew_types.new_count dict: pattern, direction d (+1/-1, the direction of the first leg: wave 1 or wave A),
         anchors [(t, price, known)] with P0 first, subtype, subdivisions. An optional count["b_form"] names the
         form of a zigzag's wave B (zigzag | flat | triangle | running_triangle | combination, or a pattern name).
  bars   closed bars [{"t", "open", "high", "low", "close"}] in time order; anchor t values are looked up here to get
         bar indices (anchors not found -> slope / channel / gap guides are INSUFFICIENT_DATA).
  policy ew_types.Policy (flat_min, equal_tolerance, extension_ratio_fallback, fib_fit_tolerance, steep_wave3_ratio).
  lower  optional lower-degree evidence:
           "subwaves":   {1|3|5: [(t, price[, known]), ...]}  subwave anchors of a motive wave (P0 of the subwave first)
           "wave4_of_3": (start, end)  wave 4 of one lesser degree inside wave 3 (depth target of wave 4)
           "prev_wave4": (start, end)  previous lower-degree wave 4 (depth target of a correction)
           "b_form":     form of zigzag wave B (used when count has none)
"""
from __future__ import annotations

from typing import Sequence

import ew_channels as ch
import ew_fib as fib
from ew_types import FAIL, INSUFFICIENT, PASS, WARN, B_BANDS, Policy, beyond, new_count, slope

SOURCE = "VG App. A"


def _g(status: str, **detail) -> dict:
    return {"status": status, **detail}


def family(pattern: str) -> str:
    """Map a pattern name to impulse | diagonal | zigzag | double_zigzag | triple_zigzag | flat | triangle |
    combination | unknown."""
    p = str(pattern or "").lower()
    for key, fam in (("diagonal", "diagonal"), ("leading", "diagonal"), ("ending", "diagonal"),
                     ("impulse", "impulse"), ("triple_zigzag", "triple_zigzag"), ("double_zigzag", "double_zigzag"),
                     ("three", "combination"), ("zigzag", "zigzag"), ("flat", "flat"), ("triangle", "triangle")):
        if key in p:
            return fam
    return "unknown"


def b_form(name: str | None) -> str | None:
    """Normalise the form of wave B to a key of ew_types.B_BANDS (None when unknown)."""
    if not name:
        return None
    n = str(name).lower()
    if "running" in n and "triangle" in n:
        return "running_triangle"
    if "triangle" in n:
        return "triangle"
    if "flat" in n:
        return "flat"
    if "three" in n or "combination" in n:
        return "combination"
    if "zigzag" in n:
        return "zigzag"
    return None


_INDEX_MEMO: dict = {"key": None, "map": {}}


def _index(bars: Sequence[dict] | None) -> dict:
    """t -> bar position; memoised for the bar list scored last (one build scores many counts on the same bars)."""
    if not bars:
        return {}
    key = (id(bars), len(bars), bars[0]["t"], bars[-1]["t"])
    if _INDEX_MEMO["key"] != key:
        _INDEX_MEMO["key"], _INDEX_MEMO["map"] = key, {b["t"]: i for i, b in enumerate(bars)}
    return _INDEX_MEMO["map"]


def _idx_of(anchors, imap: dict) -> list[int | None]:
    return [imap.get(a[0]) for a in anchors]


def _lens(p: Sequence[float]) -> list[float]:
    return [abs(p[i + 1] - p[i]) for i in range(len(p) - 1)]


def _slope(p, x, i: int) -> float | None:
    if x[i] is None or x[i + 1] is None:
        return None
    return slope(p[i], p[i + 1], x[i], x[i + 1])


# ---- single guides (public so M6 / tests can call them) -----------------------------------------------------

def correction_kind(bars: Sequence[dict], start_idx: int, end_idx: int, prior_d: int, start_price: float) -> str:
    """SIDEWAYS when any bar inside the correction (start_idx+1 .. end_idx) makes an extreme beyond the correction's
    start in the prior wave's direction; else SHARP (section 3)."""
    for i in range(start_idx + 1, end_idx + 1):
        ext = bars[i]["high"] if prior_d > 0 else bars[i]["low"]
        if beyond(prior_d, ext, start_price):
            return "SIDEWAYS"
    return "SHARP"


def alternation(p, x, bars, d: int) -> dict:
    """Waves 2 and 4 of different kinds (one sharp, one sideways) -> PASS; same kind -> WARN."""
    if len(p) < 5 or not bars or any(v is None for v in x[:5]):
        return _g(INSUFFICIENT, reason="needs P0..P4 on the bars")
    k2 = correction_kind(bars, x[1], x[2], d, p[1])
    k4 = correction_kind(bars, x[3], x[4], d, p[3])
    return _g(PASS if k2 != k4 else WARN, wave2=k2, wave4=k4, source=SOURCE)


def slope_guide(p, x, first: int, second: int, want: str) -> dict:
    """Compare the slope of leg `second` with leg `first` (leg i = p[i]->p[i+1]); want SHALLOWER or STEEPER."""
    if len(p) < second + 2:
        return _g(INSUFFICIENT, reason="leg not formed")
    s1, s2 = _slope(p, x, first), _slope(p, x, second)
    if s1 is None or s2 is None:
        return _g(INSUFFICIENT, reason="bar indices unknown")
    ok = s2 < s1 if want == "SHALLOWER" else s2 > s1
    return _g(PASS if ok else WARN, slope_first=s1, slope_second=s2, want=want, source=SOURCE)


def is_truncated(p3: float, p5: float, d: int) -> bool:
    """Truncation: wave 5 fails to pass the end of wave 3 (K14)."""
    return not beyond(d, p5, p3)


def _sub_motive_max(sub: Sequence[float]) -> float | None:
    if len(sub) < 6:
        return None
    lens = _lens(sub)
    return max(lens[0], lens[2], lens[4])


def extension(p: Sequence[float], subwaves: dict, policy: Policy) -> dict:
    """Which motive wave is extended. Book definition (with subwaves): max motive subwave of wave k >= the longest
    of the other motive waves. Without subwaves for wave k: FALLBACK len(k) >= policy.extension_ratio_fallback x the
    longest other motive wave. PASS = exactly one extended wave; WARN = none or more than one (double is rare)."""
    if len(p) < 6:
        return _g(INSUFFICIENT, reason="needs a complete five-wave count")
    lens = _lens(p)
    motive = {1: lens[0], 3: lens[2], 5: lens[4]}
    found, methods, basis = [], {}, {}
    for k, lk in motive.items():
        others = max(v for j, v in motive.items() if j != k)
        sub = [a[1] for a in subwaves.get(k, [])] if subwaves else []
        smax = _sub_motive_max(sub)
        if smax is not None:
            methods[k] = "BOOK"
            # Order 1 M6 (spec 5): the comparison is between wave k's own motive subwaves (one degree lower) and the
            # other motive waves of this impulse, which are the next-higher degree relative to those subwaves.
            basis[k] = {"subwave_max": smax, "next_higher_degree_max": others}
            if smax >= others:
                found.append(k)
        else:
            methods[k] = "FALLBACK"
            if lk >= policy.extension_ratio_fallback * others:
                found.append(k)
    return _g(PASS if len(found) == 1 else WARN, extended=found[0] if len(found) == 1 else None, candidates=found,
              method=methods, degree_basis=basis, source=SOURCE)


def _about(a: float, b: float, tol: float) -> bool:
    ref = max(abs(a), abs(b))
    return ref > 0 and abs(a - b) <= tol * ref


def extension_consequence(p: Sequence[float], extended: int | None, policy: Policy) -> dict:
    """Book consequences: w1 extended -> w3 ~ w5; w3 extended -> w5 ~ w1 or .618 w1; w1 ~ w3 -> wave 5 extended.
    "About equal" uses policy.equal_tolerance (fraction of the larger leg)."""
    if len(p) < 6:
        return _g(INSUFFICIENT, reason="needs a complete five-wave count")
    w1, w3, w5 = _lens(p)[0], _lens(p)[2], _lens(p)[4]
    tol = policy.equal_tolerance
    if _about(w1, w3, tol):
        return _g(PASS if extended == 5 else WARN, expect="wave 5 extended (w1 ~ w3)", source=SOURCE)
    if extended == 1:
        return _g(PASS if _about(w3, w5, tol) else WARN, expect="w3 ~ w5", source=SOURCE)
    if extended == 3:
        ok = _about(w5, w1, tol) or _about(w5, .618 * w1, tol)
        return _g(PASS if ok else WARN, expect="w5 ~ w1 or .618 w1", source=SOURCE)
    return _g(INSUFFICIENT, reason="no stated consequence for this extension")


def truncation(p: Sequence[float], d: int, subwaves: dict) -> dict:
    """Truncation flag (exhaustion evidence): WARN with flag when wave 5 does not pass wave 3, else PASS. Five
    subwaves of wave 5 make it VERIFIED, otherwise UNVERIFIED."""
    if len(p) < 6:
        return _g(INSUFFICIENT, reason="wave 5 not formed")
    flag = is_truncated(p[3], p[5], d)
    verified = "VERIFIED" if subwaves and len(subwaves.get(5, [])) >= 6 else "UNVERIFIED"
    return _g(WARN if flag else PASS, truncated=flag, subwaves=verified, source=SOURCE)


def fit(actual: float, levels: Sequence[dict], tolerance: float | None) -> dict:
    """Fibonacci fit: PASS when actual lies within tolerance x level base of any level; tolerance None ->
    INSUFFICIENT_DATA; no levels -> INSUFFICIENT_DATA."""
    if tolerance is None:
        return _g(INSUFFICIENT, reason="policy.fib_fit_tolerance unset")
    usable = [lv for lv in levels if lv.get("base")]
    if not usable:
        return _g(INSUFFICIENT, reason="no levels")
    best = min(usable, key=lambda lv: abs(actual - lv["price"]) / lv["base"])
    err = abs(actual - best["price"]) / best["base"]
    return _g(PASS if err <= tolerance else WARN, nearest=best["name"], level=best["price"], error=err,
              source=best["source"])


def _fib_target(fam: str, p: Sequence[float], d: int, subtype: str | None, extended: int | None,
                kind: str) -> tuple[float, list] | None:
    n = len(p)
    if fam == "impulse" or fam == "diagonal":
        if n >= 6:
            return p[5], fib.wave5_levels(p[:5], d, extended)
        if n == 5:
            return p[4], [lv for lv in fib.retracements(p[:4], d) if lv["name"].startswith("w4")]
        if n == 4:
            return p[3], fib.wave3_levels(p[:3], d)
        if n == 3:
            return p[2], fib.retracements(p[:2], d)
        return None
    if fam == "zigzag" and n >= 4:
        return p[3], fib.zigzag_levels(p[0], p[1], p[2], d)
    if fam == "flat" and n >= 3:
        expanded = "expanded" in (subtype or "") or (subtype is None and beyond(-d, p[2], p[0]))
        running = "running" in (subtype or "")
        if running:
            return None
        lv = fib.expanded_flat_levels(p[0], p[1], p[2], d) if expanded else fib.regular_flat_levels(p[0], p[1], p[2], d)
        if n >= 4:
            return p[3], [x for x in lv if x["name"].startswith("C")]
        return p[2], [x for x in lv if x["name"].startswith("B")]
    if fam == "double_zigzag" and n >= 4:
        return p[3], fib.double_zigzag_levels(p[0], p[1], p[2], d)
    if fam == "triple_zigzag" and n >= 6:
        return p[5], fib.triple_zigzag_levels(p[0], p[1], p[2], p[3], p[4], d)
    if fam == "triangle" and n >= 4:
        return p[-1], fib.triangle_leg_levels(p[:-1], kind)
    return None


def channel_break(p, x, d: int, bars, policy: Policy) -> dict:
    """Prompt 6 P5: completion evidence - after wave 5, a closed bar back through the 2-4 base line. PASS with the bar
    index when it happened; NOT_YET while it has not (no evidence either way, never a deviation)."""
    if len(p) < 6 or any(v is None for v in x[:6]) or not bars:
        return _g(INSUFFICIENT, reason="needs P0..P5 on the bars")
    chan = ch.impulse_channel(list(zip(x, p)), d, policy)
    if chan is None:
        return _g(INSUFFICIENT, reason="no channel")
    idx = ch.completion_break(chan, bars, x[5], policy.break_semantics)
    return _g(PASS, bar=idx, source=SOURCE) if idx is not None else _g("NOT_YET", reason="2-4 line not broken yet")


def zigzag_channel_break(p, x, d: int, bars, policy: Policy) -> dict:
    """Prompt 8 CH5 (Z-G4): completion evidence - after C, a closed bar back through the zigzag's base line (start of
    A - end of B, the line opposite the zigzag's direction). PASS with the bar index; NOT_YET while it has not."""
    if len(p) < 4 or any(v is None for v in x[:4]) or not bars:
        return _g(INSUFFICIENT, reason="needs A, B, C on the bars")
    chan = ch.zigzag_channel((x[0], p[0]), (x[1], p[1]), (x[2], p[2]), d)
    idx = ch.completion_break(chan, bars, x[3], policy.break_semantics)
    return _g(PASS, bar=idx, source="VG Z-G4") if idx is not None else _g("NOT_YET", reason="base line not broken yet")


def channel_fit(fam: str, p, x, d: int, policy: Policy) -> dict:
    """Impulse: P5 near the P2-P4 parallel (within policy.fib_fit_tolerance x len(w5)) or a throw-over -> PASS.
    Zigzag: C end near the parallel through A's end (tolerance x len(C)) or beyond it -> PASS.
    Diagonal: throw-over of the 1-3 line -> PASS, else WARN."""
    if fam == "diagonal":
        if len(p) < 6 or any(v is None for v in (x[1], x[3], x[5])):
            return _g(INSUFFICIENT, reason="needs P1, P3, P5 on the bars")
        t = ch.throw_over(ch.diagonal_13_line((x[1], p[1]), (x[3], p[3])), (x[5], p[5]), d)
        return _g(PASS if t else WARN, throw_over=t, source=SOURCE)
    if fam == "impulse":
        if len(p) < 6 or any(v is None for v in x[:6]):
            return _g(INSUFFICIENT, reason="needs P0..P5 on the bars")
        chan = ch.impulse_channel(list(zip(x, p)), d, policy)
        ref, end, leg = chan["parallel"], (x[5], p[5]), abs(p[5] - p[4])
    elif fam == "zigzag":
        if len(p) < 4 or any(v is None for v in x[:4]):
            return _g(INSUFFICIENT, reason="needs A, B, C on the bars")
        chan = ch.zigzag_channel((x[0], p[0]), (x[1], p[1]), (x[2], p[2]), d)
        ref, end, leg = chan["parallel"], (x[3], p[3]), abs(p[3] - p[2])
    else:
        return _g(INSUFFICIENT, reason="no channel guide for this pattern")
    over = ch.throw_over(ref, end, d)
    if policy.fib_fit_tolerance is None:
        return _g(PASS if over else INSUFFICIENT, throw_over=over, reason="policy.fib_fit_tolerance unset")
    err = abs(end[1] - ch.value_at(ref, end[0])) / leg if leg else float("inf")
    return _g(PASS if over or err <= policy.fib_fit_tolerance else WARN, throw_over=over, error=err,
              through=chan.get("through"), source=SOURCE)


def depth_fit(price: float | None, zone_pair: tuple[float, float] | None) -> dict:
    """Correction end inside the previous lower-degree wave-4 span -> PASS; outside -> WARN; no span -> INSUFFICIENT."""
    if zone_pair is None or price is None:
        return _g(INSUFFICIENT, reason="lower-degree wave 4 unknown")
    zone = fib.depth_of_correction(*zone_pair)
    return _g(PASS if fib.in_zone(price, zone) else WARN, zone=zone, source=SOURCE)


def gap_bars(bars: Sequence[dict], start: int, end: int, d: int) -> list[int]:
    """Bars in (start, end] whose range does not overlap the previous bar's range, gapping in direction d."""
    out = []
    for i in range(max(1, start + 1), min(end, len(bars) - 1) + 1):
        prev, cur = bars[i - 1], bars[i]
        if (d > 0 and cur["low"] > prev["high"]) or (d < 0 and cur["high"] < prev["low"]):
            out.append(i)
    return out


_GAP_TAG = {1: "BREAKAWAY", 3: "ACCELERATION", 5: "EXHAUSTION"}


def gap_position(p, x, bars, d: int, subwaves: dict, imap: dict) -> dict:
    """Tag trend-direction gaps: inside subwave 3 of wave 1 = breakaway, 3 of 3 = acceleration, 3 of 5 = exhaustion.
    Without subwaves a gap inside wave k is tagged PROVISIONAL (re-tagged when depth becomes known). PASS when a
    gap sits in a third subwave; else INSUFFICIENT_DATA (absence of a gap is not evidence against the count)."""
    if not bars:
        return _g(INSUFFICIENT, reason="no bars")
    tags = []
    for k in (1, 3, 5):
        sub = subwaves.get(k, []) if subwaves else []
        if len(sub) >= 4:
            s, e = imap.get(sub[2][0]), imap.get(sub[3][0])
            if s is not None and e is not None:
                tags += [{"idx": i, "tag": _GAP_TAG[k], "wave": f"3 of {k}"} for i in gap_bars(bars, s, e, d)]
                continue
        if len(p) > k and x[k - 1] is not None and x[k] is not None:
            tags += [{"idx": i, "tag": "PROVISIONAL", "wave": f"{k}"} for i in gap_bars(bars, x[k - 1], x[k], d)]
    final = [t for t in tags if t["tag"] != "PROVISIONAL"]
    return _g(PASS if final else INSUFFICIENT, gaps=tags, source=SOURCE)


def third_of_third(p, d: int, subwaves: dict) -> dict:
    """Stacked 1-2 (P0..P2, wave 3 not finished) and i-ii inside wave 3 (lower subwaves[3] = [P2, i, ii]):
    valid stack -> PASS (point of recognition); a broken stack (ii beyond the start of i, or i not beyond P2) -> WARN;
    no lower-degree i-ii -> INSUFFICIENT_DATA."""
    sub = [a[1] for a in subwaves.get(3, [])] if subwaves else []
    if len(sub) != 3:
        return _g(INSUFFICIENT, reason="no lower-degree i-ii inside wave 3")
    ok = beyond(d, sub[1], sub[0]) and beyond(d, sub[2], sub[0]) and beyond(d, p[1], p[0]) and beyond(d, p[2], p[0])
    return _g(PASS if ok else WARN, source=SOURCE)


def b_band(p, form: str | None) -> dict:
    """Zigzag B net retracement of A inside the band for B's form (ew_types.B_BANDS); unknown form -> INSUFFICIENT."""
    if len(p) < 3:
        return _g(INSUFFICIENT, reason="B not formed")
    key = b_form(form)
    if key is None:
        return _g(INSUFFICIENT, reason="form of B unknown")
    lo, hi = B_BANDS[key]
    r = abs(p[2] - p[1]) / abs(p[1] - p[0])
    return _g(PASS if lo <= r <= hi else WARN, retracement=r, band=(lo, hi), form=key, source="VG p.272")


def c_leg_guides(p, x, bars, d: int, fam: str, subtype: str | None, imap: dict, policy: Policy | None = None) -> dict:
    """Prompt 4, A3 (guides only): C relative to A for a flat (regular: C slightly beyond A's end; expanded: C well
    beyond A's end, about 1.618 A or .618 A beyond A's end; running: C short of A's end), and C as a motive leg:
    trend-direction gaps inside C are tagged by position (first third = breakaway, middle = acceleration, last third =
    exhaustion, provisional until C's subwaves are known); a gap on the first bar of C is evidence that C has begun."""
    out: dict[str, dict] = {}
    a_len, c_len = abs(p[1] - p[0]), abs(p[3] - p[2])
    if fam == "flat" and a_len:
        beyond_a = beyond(d, p[3], p[1])
        st = str(subtype or "")
        if "running" in st:
            ok = not beyond_a
        elif "expanded" in st:
            ok = beyond_a
        else:
            tol = (policy or Policy()).flat_c_regular_tolerance           # "slightly beyond" (OPEN_QUESTIONS Q37)
            ok = beyond_a or abs(p[3] - p[1]) <= tol * a_len if "regular" in st else None
        out["flat_c_position"] = (_g(INSUFFICIENT, reason="flat subtype provisional") if ok is None else
                                  _g(PASS if ok else WARN, c_of_a=c_len / a_len, c_beyond_a=beyond_a, subtype=st,
                                     source="VG App. A flat types"))
    xs, xe = (x[2], x[3]) if len(x) >= 4 else (None, None)
    if not bars or xs is None or xe is None or xe <= xs:
        out["c_gap"] = _g(INSUFFICIENT, reason="C not on the bars")
        return out
    gaps = gap_bars(bars, xs, xe, d)
    span = xe - xs
    tags = []
    for i in gaps:
        pos = (i - xs) / span
        tags.append({"idx": i, "tag": "BREAKAWAY" if pos <= 1 / 3 else "ACCELERATION" if pos <= 2 / 3 else "EXHAUSTION",
                     "provisional": True, "c_start": i == xs + 1})
    started = any(t["c_start"] for t in tags)
    out["c_gap"] = _g(PASS if started else INSUFFICIENT, gaps=tags, c_started_on_gap=started, source="VG gap tags")
    return out


# ---- scorer ------------------------------------------------------------------------------------------------

def score(count: dict, bars: Sequence[dict] | None, policy: Policy, lower: dict | None = None) -> tuple[dict, float]:
    """Score a count's guidelines. Returns (guides, score) with score = number of PASS guides."""
    anchors = count.get("anchors") or []
    p = [float(a[1]) for a in anchors]
    if len(p) < 2:
        return {}, 0.0
    d = count.get("direction") or (1 if p[1] > p[0] else -1)
    imap = _index(bars)
    x = _idx_of(anchors, imap)
    lower = lower or {}
    subs = lower.get("subwaves") or {}
    fam = family(count.get("pattern"))
    subtype = count.get("subtype")
    g: dict[str, dict] = {}
    extended = None

    if fam == "diagonal":
        g["channel_fit"] = channel_fit(fam, p, x, d, policy)
    elif fam == "impulse":
        g["alternation"] = alternation(p, x, bars, d)
        g["slope_w2_vs_w1"] = slope_guide(p, x, 0, 1, "SHALLOWER")
        g["extension"] = extension(p, subs, policy)
        extended = g["extension"].get("extended")
        g["extension_consequence"] = extension_consequence(p, extended, policy)
        g["truncation"] = truncation(p, d, subs)
        g["channel_fit"] = channel_fit(fam, p, x, d, policy)
        g["channel_break"] = channel_break(p, x, d, bars, policy)
        g["depth_of_correction"] = depth_fit(p[4] if len(p) >= 5 else None, lower.get("wave4_of_3"))
        g["gap_position"] = gap_position(p, x, bars, d, subs, imap)
        if len(p) == 3:
            g["third_of_third"] = third_of_third(p, d, subs)
    elif fam == "zigzag":
        if len(p) >= 4:
            beyond_a = beyond(d, p[3], p[1])
            g["c_beyond_a"] = _g(PASS if beyond_a else WARN, truncated_C=not beyond_a, source="VG p.267")
        g["slope_c_vs_a"] = slope_guide(p, x, 0, 2, "SHALLOWER")
        g["b_band"] = b_band(p, count.get("b_form") or lower.get("b_form"))
        g["channel_fit"] = channel_fit(fam, p, x, d, policy)
        g["channel_break"] = zigzag_channel_break(p, x, d, bars, policy)
    elif fam == "flat":
        if len(p) >= 3:
            r = abs(p[2] - p[1]) / abs(p[1] - p[0])
            g["flat_b_min"] = _g(PASS if r >= policy.flat_min else WARN, retracement=r, flat_min=policy.flat_min,
                                 source="VG p.267")
            # Book: expanded flat B = 1.236 or 1.382 x A; regular flat B ends about at A's start. A B far beyond
            # A's start argues against a flat (guide only). fib_fit_tolerance unset -> the book's 1.382 itself (Q13).
            tol = policy.fib_fit_tolerance or 0.0
            limit = max(fib.RATIOS["flat_b_of_a"]) * (1 + tol)
            g["flat_b_size"] = _g(PASS if r <= limit else WARN, b_of_a=r, limit=limit, source="VG App. A")
        g["slope_c_vs_a"] = slope_guide(p, x, 0, 2, "STEEPER")

    kind = "expanding" if "expanding" in str(count.get("pattern")) + str(subtype) else "contracting"
    tgt = _fib_target(fam, p, d, subtype, extended, kind)
    g["fibonacci_fit"] = fit(tgt[0], tgt[1], policy.fib_fit_tolerance) if tgt else _g(INSUFFICIENT, reason="no target")
    if fam in ("zigzag", "flat") and len(p) >= 4:
        g.update(c_leg_guides(p, x, bars, d, fam, subtype, imap, policy))
        if count.get("complete") is False:
            # Prompt 4, A3: C is still forming; a guide that measures where C ends is not judged yet (never a WARN).
            for name in ("c_beyond_a", "slope_c_vs_a", "channel_fit", "fibonacci_fit", "flat_c_position"):
                if name in g and g[name]["status"] in (PASS, WARN):
                    g[name] = _g("NOT_YET", reason="C still forming", was=g[name]["status"])
    if fam not in ("impulse", "diagonal"):
        g["depth_of_correction"] = depth_fit(p[-1], lower.get("prev_wave4"))
    g.update(time_guides(count, fam, p, x, policy, lower))
    # Prompt 9 (Frost & Prechter) guides F2-F14 (ew_ewp): weight only, never a discard.
    import ew_ewp
    ewp = ew_ewp.count_guides(count, fam, p, x, d, extended, lower, policy)
    if count.get("complete") is False:
        for name in ("F2 EWP-M8", "F8 time equality", "F11 EWP-T5", "F14 commodity", "F4 EWP-D8"):
            if name in ewp and ewp[name]["status"] in (PASS, WARN):
                ewp[name] = {**ewp[name], "status": "NOT_YET", "was": ewp[name]["status"]}
    g.update(ewp)
    return g, float(sum(1 for v in g.values() if v["status"] == PASS))


def time_guides(count: dict, fam: str, p, x, policy: Policy, lower: dict) -> dict:
    """Prompt 7 Part T as guides (bar counts only; never a discard or a trigger). The per-count time report (legs, PR / TR,
    windows, projections, degree breaks with their relabel attempt, overbalance, alternate time projections, velocities)
    is stored on count["time"]."""
    import ew_time as T
    g: dict[str, dict] = {}
    ts = [a[0] for a in count.get("anchors") or []]
    approx = tuple(policy.approximate_bars or ())

    def flag(entry: dict, k0: int, k1: int) -> dict:             # T0: a duration over an estimated screenshot bar
        if approx and len(ts) > k1 and T.approximate_span(ts[k0], ts[k1], approx):
            entry["approximate"] = True
        return entry

    legs = [flag(leg, leg["leg"] - 1, leg["leg"]) for leg in T.summary(p, x)]
    forming = count.get("complete") is False
    breaks = T.degree_breaks(p, x, policy)
    rep: dict = {"legs": legs, "degree_breaks": breaks}
    if breaks:                                                    # T7: back to composition / relabel (never a discard)
        rep["degree_relabel"] = [degree_relabel(count, p, x, br["legs"], policy) for br in breaks]
    # A forming last leg is not judged in time yet (as prompt 4 A3 for the guides that measure where C ends): its
    # break is reported, the guide reads only the finished legs.
    judged = [br for br in breaks if not (forming and br["legs"][1] == len(p) - 1)]
    if any(leg["bars"] for leg in legs):
        g["time_degree"] = _g(WARN if judged else "NOT_YET" if breaks else PASS, breaks=len(judged),
                              forming_breaks=len(breaks) - len(judged), source="prompt 7 T7")
    motive = fam in ("impulse", "diagonal")
    if motive and len(p) >= 3:
        w2 = T.retracements(p[0], p[1], p[2], x[0], x[1], x[2])
        ch2 = T.character(w2["pr"], w2["tr"], policy)
        rep["wave2"] = flag({**w2, "character": ch2, "windows": T.windows(x[1], w2["bars_wave"], policy),
                             "velocity": T.velocity_ratio(abs(p[2] - p[1]), w2["bars_correction"], abs(p[1] - p[0]),
                                                          w2["bars_wave"])}, 0, 2)
        g["time_depth_2"] = T.depth_guide(w2["pr"], w2["tr"], policy, forming=forming and len(p) == 3)
        if len(p) >= 5:
            w4 = T.retracements(p[2], p[3], p[4], x[2], x[3], x[4])
            ch4 = T.character(w4["pr"], w4["tr"], policy)
            rep["wave4"] = flag({**w4, "character": ch4, "windows": T.windows(x[3], w4["bars_wave"], policy),
                                 "velocity": T.velocity_ratio(abs(p[4] - p[3]), w4["bars_correction"],
                                                              abs(p[3] - p[2]), w4["bars_wave"])}, 2, 4)
            g["time_depth_4"] = T.depth_guide(w4["pr"], w4["tr"], policy, forming=forming and len(p) == 5)
            g["time_alternation"] = T.alternation_guide(ch2, ch4, w2["bars_correction"], w4["bars_correction"])
            ob = T.overbalance(w2["bars_correction"], abs(p[2] - p[1]), w4["bars_correction"], abs(p[4] - p[3]))
            rep["overbalance"] = ob
            rep["overbalanced"] = bool(ob.get("overbalanced"))
            if ob["status"] != INSUFFICIENT:                      # T5 in the guide list (H4); the weight shift stays
                g["time_overbalance"] = _g(ob["status"], time_ratio=ob["time_ratio"], price_ratio=ob["price_ratio"],
                                           source="prompt 7 T5")
            rep["wave5_projection"] = T.wave5_projection(x)
        if len(p) >= 6:
            g["time_divider"] = T.divider_guide(x[0], x[4], x[5], policy, i_div2=x[2])
        if count.get("pattern") == "ending" and len(p) >= 6:     # T8: the reversal after an ENDING diagonal
            rep["diagonal_reversal"] = T.diagonal_reversal(x[0], x[5])
    elif len(p) >= 3:                                         # zigzag / flat / combination / triangle: B (or X) vs A
        if "triangle" in str(count.get("pattern")) and len(p) >= 5 and None not in x[:len(p)]:
            # Prompt 9 F8: the bar where the A-C and B-D lines meet, as a time window (prompt 7 T1 band). Report only.
            from ew_ewp import triangle_apex
            apex = triangle_apex(list(zip(x, p)), policy)
            if apex:
                rep["apex"] = apex
        b = T.retracements(p[0], p[1], p[2], x[0], x[1], x[2])
        rep["B"] = flag({**b, "character": T.character(b["pr"], b["tr"], policy),
                         "windows": T.windows(x[1], b["bars_wave"], policy),
                         "velocity": T.velocity_ratio(abs(p[2] - p[1]), b["bars_correction"], abs(p[1] - p[0]),
                                                      b["bars_wave"])}, 0, 2)
        prior = lower.get("prior_motive")                     # (prices, indices) of the wave this count corrects
        if prior and len(p) >= 2:
            (pp0, pp1), (ii0, ii1) = prior
            # Prompt 9 E6: to the correction's orthodox end (the extreme so far while its last leg is still forming).
            from ew_ewp import measure_point
            extreme = measure_point({"anchors": [(i, v) for i, v in enumerate(p)]}, 1 if pp0 > pp1 else -1,
                                    complete=not forming)[1]
            whole = T.retracements(pp0, pp1, extreme, ii0, ii1, x[-1])
            ch = T.character(whole["pr"], whole["tr"], policy)
            rep["correction"] = {**whole, "character": ch, "windows": T.windows(ii1, whole["bars_wave"], policy),
                                 "velocity": T.velocity_ratio(abs(extreme - pp1), whole["bars_correction"],
                                                              abs(pp1 - pp0), whole["bars_wave"])}
            g["time_depth"] = T.depth_guide(whole["pr"], whole["tr"], policy, forming=forming)
            g["time_form"] = T.form_guide(count.get("subtype") or count.get("pattern"), ch)
    rep["atp"] = T.atp_series(p, x, policy, corrective_legs=(2, 4) if motive else ())
    count["time"] = rep
    return g


RELABEL_FORMS = {6: ("impulse", "leading", "ending", "triangle"), 4: ("zigzag", "flat")}


def degree_relabel(count: dict, p, x, legs: tuple[int, int], policy: Policy) -> dict:
    """Prompt 7 T7: the relabel attempt after a degree break. The span is recomposed (ew_time.recompose: the smaller
    wave becomes a sub-wave of the larger degree) and the recomposed pivots are judged by the book rules (M3) in every
    form with that many pivots. Report only: the count itself is never discarded or changed here."""
    import ew_time as T
    from ew_rules import validate_count
    rec = T.recompose(p, x, legs)
    out = {"legs": tuple(legs), "action": "recompose and relabel", "readings": []}
    if rec is None:
        out["note"] = "nothing left to recompose"
        return out
    anchors = count.get("anchors") or []
    kept = [anchors[k] for k in rec["pivots"]] if len(anchors) == len(p) else [(k, pr, k) for k, pr in
                                                                                zip(rec["pivots"], rec["prices"])]
    out.update(small_leg=rec["small_leg"], dropped=rec["dropped"], prices=[round(v, 2) for v in rec["prices"]])
    forms = RELABEL_FORMS.get(len(kept), ())
    if not forms:
        out["note"] = f"no book form has {len(kept)} pivots: the span joins the next larger count"
        return out
    d = 1 if kept[1][1] > kept[0][1] else -1
    for name in forms:
        try:
            judged = validate_count(new_count(name, d, kept), policy, complete=count.get("complete") is not False)
        except (ValueError, KeyError, IndexError, ZeroDivisionError):
            continue
        if judged["status"] != FAIL:
            out["readings"].append({"pattern": name, "status": judged["status"], "subtype": judged.get("subtype")})
    out["note"] = ("relabel candidates: " + ", ".join(r["pattern"] for r in out["readings"])) if out["readings"] \
        else "no rule-valid relabel of the recomposed span"
    return out
