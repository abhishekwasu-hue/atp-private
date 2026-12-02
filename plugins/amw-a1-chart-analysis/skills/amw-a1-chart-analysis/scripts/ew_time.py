"""Prompt 7 Part T: TIME ANALYSIS - every wave measured in price AND in bars.

Time is a bar count only (the distance between bar indices): never a day, date, session or clock time, never a calendar
projection (owner rule C.4). Every result here is GUIDE or WARNING evidence: it changes scores, weights and scenarios, it
never discards a count and never triggers an entry. Sources: trade-data research/books/notes/notes_VisualGuideEW_
IMPLEMENTATION.md section 4.8 and handover/amw_ew/RESEARCH_LOG.md R-02 / R-03.

T0  duration(a, b) = bar index of b - bar index of a; an unknown index -> None (INSUFFICIENT_DATA). Screenshot mode passes
    the candle-column order as the index, so empty x-space between sessions is not a bar.
T1  price retracement PR and time retracement TR = duration(correction) / duration(corrected wave); time windows .382 /
    .618 / 1.0 / 1.618 / 2.618 of the corrected wave's duration, each a band of +/- max(Policy.time_window_min_bars,
    Policy.time_window_frac x the corrected wave's bars).
T2  character: PRICE (PR not shallow, TR not long), TIME (PR shallow, TR long), HYBRID (both), INCOMPLETE? (neither).
T3  form vs character: sideways forms expect TIME / HYBRID, sharp forms PRICE / HYBRID.
T4  alternation in time: waves 2 and 4 of different T2 characters; duration(4) / duration(2) reported only.
T5  alternate time projection: a correction longer than 100% of the previous same-direction correction in BOTH bars and
    price is OVERBALANCED ("larger trend may be changing").
T6  time divider: the end of wave 4 (or 2) divides the impulse's total duration near .382 / .618.
T7  degree break: two adjacent waves each below Policy.degree_ratio of the other in BOTH price and duration.
T8  book bar-count projections: wave 5 = .382 / .5 / .618 x bars(wave 1 start .. wave 3 end) from the end of wave 4;
    ending-diagonal reversal = 1/3 .. 1/2 of the diagonal's bars. Informational (option-expiry context) only.
T9  velocity: points per bar (report only).
T10 a forming correction: bars elapsed, TR so far, the next window ahead, the T2 character so far.
"""
from __future__ import annotations

from typing import Sequence

from ew_types import INSUFFICIENT, PASS, WARN, Policy

PRICE, TIME, HYBRID, INCOMPLETE = "PRICE", "TIME", "HYBRID", "INCOMPLETE?"
SHARP_FORMS = frozenset({"zigzag", "double_zigzag", "triple_zigzag"})
SIDEWAYS_FORMS = frozenset({"flat", "regular_flat", "expanded_flat", "running_flat", "triangle", "triangle_running",
                            "contracting_triangle", "expanding_triangle", "barrier_triangle", "running_triangle",
                            "double_three", "triple_three"})
WINDOW_RATIOS = (.382, .618, 1.0, 1.618, 2.618)
ATP_RATIOS = (.618, 1.0, 1.618)
DIVIDER_RATIOS = (.382, .618)


def _g(status: str, **detail) -> dict:
    return {"status": status, **detail}


def duration(i0: int | None, i1: int | None) -> int | None:
    """T0: bars between two pivots (bar indices); None when either index is unknown."""
    if i0 is None or i1 is None:
        return None
    return int(i1) - int(i0)


def band(base: float, policy: Policy) -> float:
    """T1: a window's half width in bars: +/- max(min bars, fraction of the base duration)."""
    return max(float(policy.time_window_min_bars), float(policy.time_window_frac) * float(base))


def retracements(p_start: float, p_end: float, p_corr_end: float, i_start: int | None, i_end: int | None,
                 i_corr_end: int | None) -> dict:
    """T1: PR and TR of a correction from (end) to (corr_end) of the wave start -> end."""
    length = abs(p_end - p_start)
    pr = abs(p_corr_end - p_end) / length if length else None
    d_wave, d_corr = duration(i_start, i_end), duration(i_end, i_corr_end)
    tr = d_corr / d_wave if d_wave and d_corr is not None else None
    return {"pr": None if pr is None else round(pr, 3), "tr": None if tr is None else round(tr, 3),
            "bars_wave": d_wave, "bars_correction": d_corr}


def windows(i_end: int | None, d_wave: int | None, policy: Policy, ratios: Sequence[float] = WINDOW_RATIOS) -> list[dict]:
    """T1: the time windows of a correction, as bar indices counted from the end of the corrected wave."""
    if i_end is None or not d_wave:
        return []
    out = []
    for r in ratios:
        centre = i_end + r * d_wave
        half = band(d_wave, policy)                       # +/- max(2 bars, 10% of the corrected wave's bars)
        out.append({"ratio": r, "bar": round(centre, 1), "low": round(centre - half, 1), "high": round(centre + half, 1),
                    "half": round(half, 1)})
    return out


def character(pr: float | None, tr: float | None, policy: Policy) -> str | None:
    """T2: PRICE / TIME / HYBRID / INCOMPLETE? from price and time together."""
    if pr is None or tr is None:
        return None
    shallow = pr < policy.shallow_pr
    long = tr >= policy.long_tr
    if not shallow and not long:
        return PRICE
    if shallow and long:
        return TIME
    if not shallow and long:
        return HYBRID
    return INCOMPLETE


def depth_guide(pr: float | None, tr: float | None, policy: Policy, *, forming: bool = False) -> dict:
    """T2: the depth guide - sufficient in price OR in time passes; only INCOMPLETE? is a WARN (a forming one is NOT_YET:
    likely not finished)."""
    ch = character(pr, tr, policy)
    if ch is None:
        return _g(INSUFFICIENT, reason="bar indices or prices unknown")
    if ch == INCOMPLETE:
        return _g("NOT_YET" if forming else WARN, character=ch, pr=pr, tr=tr)
    return _g(PASS, character=ch, pr=pr, tr=tr, via={"PRICE": "price", "TIME": "time", "HYBRID": "price and time"}[ch])


def form_guide(form: str | None, ch: str | None) -> dict:
    """T3: sideways forms expect TIME / HYBRID, sharp forms PRICE / HYBRID."""
    if not form or ch is None or ch == INCOMPLETE:
        return _g(INSUFFICIENT, reason="form or character unknown")
    f = str(form)
    if f in SHARP_FORMS:
        return _g(PASS if ch in (PRICE, HYBRID) else WARN, form="sharp", character=ch)
    if f in SIDEWAYS_FORMS or f.endswith("flat") or f.endswith("triangle"):
        return _g(PASS if ch in (TIME, HYBRID) else WARN, form="sideways", character=ch)
    return _g(INSUFFICIENT, reason=f"no time expectation for {f}")


def alternation_guide(ch2: str | None, ch4: str | None, d2: int | None, d4: int | None) -> dict:
    """T4: waves 2 and 4 of different characters pass; the duration ratio 4 / 2 is reported only."""
    ratio = round(d4 / d2, 2) if d2 and d4 is not None else None
    if ch2 is None or ch4 is None or INCOMPLETE in (ch2, ch4):
        return _g(INSUFFICIENT, reason="a character is unknown", ratio_4_2=ratio)
    differ = (ch2 == PRICE and ch4 in (TIME, HYBRID)) or (ch4 == PRICE and ch2 in (TIME, HYBRID)) or \
        (ch2 == TIME and ch4 == HYBRID) or (ch2 == HYBRID and ch4 == TIME)
    return _g(PASS if differ else WARN, wave2=ch2, wave4=ch4, ratio_4_2=ratio)


def overbalance(prev_bars: int | None, prev_points: float | None, bars: int | None, points: float | None) -> dict:
    """T5: a correction exceeding 100% of the previous same-direction correction in bars AND points."""
    if not prev_bars or not prev_points or bars is None or points is None:
        return _g(INSUFFICIENT, reason="no previous same-direction correction")
    t_ratio, p_ratio = round(bars / prev_bars, 2), round(points / prev_points, 2)
    over = t_ratio > 1.0 and p_ratio > 1.0
    out = _g(WARN if over else PASS, time_ratio=t_ratio, price_ratio=p_ratio, overbalanced=over,
             windows={r: round(r * prev_bars, 1) for r in ATP_RATIOS})
    if over:
        out["warning"] = "OVERBALANCED: larger trend may be changing"
    return out


def divider_guide(i0: int | None, i_div: int | None, i_end: int | None, policy: Policy) -> dict:
    """T6: the end of wave 4 (or 2) divides the impulse's duration near .382 / .618."""
    total, part = duration(i0, i_end), duration(i0, i_div)
    if not total or part is None:
        return _g(INSUFFICIENT, reason="bar indices unknown")
    ratio = part / total
    near = min(DIVIDER_RATIOS, key=lambda r: abs(ratio - r))
    ok = abs(part - near * total) <= band(total, policy)
    return _g(PASS if ok else WARN, ratio=round(ratio, 3), nearest=near)


def degree_break(points_a: float, bars_a: int | None, points_b: float, bars_b: int | None, policy: Policy) -> bool:
    """T7: each of two adjacent waves is below Policy.degree_ratio of the other in BOTH price and duration."""
    if not bars_a or not bars_b or not points_a or not points_b:
        return False
    r = float(policy.degree_ratio)
    small_a = points_a < r * points_b and bars_a < r * bars_b
    small_b = points_b < r * points_a and bars_b < r * bars_a
    return small_a or small_b


def degree_breaks(prices: Sequence[float], idx: Sequence[int | None], policy: Policy) -> list[dict]:
    out = []
    for k in range(len(prices) - 2):
        pa, pb = abs(prices[k + 1] - prices[k]), abs(prices[k + 2] - prices[k + 1])
        ba, bb = duration(idx[k], idx[k + 1]), duration(idx[k + 1], idx[k + 2])
        if degree_break(pa, ba, pb, bb, policy):
            out.append({"legs": (k + 1, k + 2), "points": (round(pa, 2), round(pb, 2)), "bars": (ba, bb),
                        "warning": "degree break: these two waves cannot be of the same degree - recompose / relabel"})
    return out


def wave5_projection(idx: Sequence[int | None]) -> list[dict]:
    """T8 (book 4.8): wave-5 bars = .382 / .5 / .618 x bars(wave 1 start .. wave 3 end), counted from the end of wave 4."""
    if len(idx) < 5 or any(v is None for v in idx[:5]):
        return []
    base = duration(idx[0], idx[3])
    return [{"ratio": r, "bars": round(r * base, 1), "bar": round(idx[4] + r * base, 1)} for r in (.382, .5, .618)]


def diagonal_reversal(i0: int | None, i_end: int | None) -> dict | None:
    """T8 (book D-G3): the reversal after an ending diagonal takes 1/3 .. 1/2 of its bars."""
    d = duration(i0, i_end)
    if not d:
        return None
    return {"bars_low": round(d / 3, 1), "bars_high": round(d / 2, 1), "bar_low": round(i_end + d / 3, 1),
            "bar_high": round(i_end + d / 2, 1)}


def velocity(points: float, bars: int | None) -> float | None:
    """T9: points per bar."""
    return round(abs(points) / bars, 3) if bars else None


def forming(p_start: float, p_end: float, p_now: float, i_start: int, i_end: int, i_now: int, policy: Policy) -> dict:
    """T10: a correction still forming - bars elapsed, TR so far, the next window ahead, the character so far."""
    rt = retracements(p_start, p_end, p_now, i_start, i_end, i_now)
    ws = windows(i_end, rt["bars_wave"], policy)
    ahead = next((w for w in ws if w["high"] >= i_now), None)
    ch = character(rt["pr"], rt["tr"], policy)
    keep = "sideways scenario kept open (more bars expected)" if ch == INCOMPLETE else \
        "sharp scenario favoured (deep price reached quickly)" if ch == PRICE else None
    return {"bars_elapsed": rt["bars_correction"], "pr": rt["pr"], "tr": rt["tr"], "character": ch,
            "next_window": ahead, "scenario_note": keep, "windows": ws}


def summary(prices: Sequence[float], idx: Sequence[int | None]) -> list[dict]:
    """Per leg: points, bars, velocity (T0 / T9)."""
    out = []
    for k in range(len(prices) - 1):
        bars = duration(idx[k], idx[k + 1])
        pts = abs(prices[k + 1] - prices[k])
        out.append({"leg": k + 1, "points": round(pts, 2), "bars": bars, "velocity": velocity(pts, bars)})
    return out
