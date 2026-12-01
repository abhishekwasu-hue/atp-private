"""M5 channels: impulse and zigzag channels, throw-over, completion breaks.

Source: notes_VisualGuideEW_IMPLEMENTATION.md section 4.4 and diagonal guide D-G1 (Visual Guide, App. A).
A line is {"p1": (idx, price), "p2": (idx, price)}; read it with value_at(line, idx). Bar indices only (no clock).
Points are (idx, price). d = +1 up / -1 down (direction of the pattern being channelled).
"""
from __future__ import annotations

from typing import Sequence

from ew_types import INSUFFICIENT, PASS, Policy, beyond, slope

Point = tuple[int, float]
Line = dict


def line(p1: Point, p2: Point) -> Line:
    """A line through two (idx, price) points with different bar indices."""
    if p1[0] == p2[0]:
        raise ValueError("A line needs two different bar indices")
    return {"p1": (int(p1[0]), float(p1[1])), "p2": (int(p2[0]), float(p2[1]))}


def value_at(ln: Line, idx: float) -> float:
    """Price of the line at bar index idx (linear extension both ways)."""
    (x1, y1), (x2, y2) = ln["p1"], ln["p2"]
    return y1 + (y2 - y1) * (idx - x1) / (x2 - x1)


def parallel(ln: Line, through: Point) -> Line:
    """The line parallel to ln through the given point (same bar span as ln)."""
    (x1, _), (x2, _) = ln["p1"], ln["p2"]
    shift = through[1] - value_at(ln, through[0])
    return line((x1, value_at(ln, x1) + shift), (x2, value_at(ln, x2) + shift))


def _steep_wave3(pts: Sequence[Point], policy: Policy) -> bool:
    if policy.steep_wave3_ratio is None or len(pts) < 4:
        return False
    s1 = slope(pts[0][1], pts[1][1], pts[0][0], pts[1][0])
    s3 = slope(pts[2][1], pts[3][1], pts[2][0], pts[3][0])
    return s1 is not None and s3 is not None and s3 > policy.steep_wave3_ratio * s1


def impulse_channel(pts: Sequence[Point], d: int, policy: Policy) -> dict | None:
    """Impulse channel from P0..P4 (at least P0..P4; extra points ignored).

    Base line P2-P4, parallel through P3; through P1 instead when policy.steep_wave3_ratio is set and
    slope(w3) > ratio * slope(w1). steep_wave3_ratio unset -> P3 (the book's default drawing), noted in `steep`.
    Returns {"base", "parallel", "through", "steep"} or None with fewer than five points.
    """
    if len(pts) < 5:
        return None
    base = line(pts[2], pts[4])
    steep = _steep_wave3(pts, policy)
    through = "P1" if steep else "P3"
    par = parallel(base, pts[1] if steep else pts[3])
    return {"kind": "impulse", "d": d, "base": base, "parallel": par, "through": through,
            "steep": INSUFFICIENT if policy.steep_wave3_ratio is None else steep, "source": "VG App. A"}


def redraw_after_break(channel: dict, pts: Sequence[Point], extreme: Point, significance: float | None) -> tuple[dict, str]:
    """Redraw the impulse parallel through P3 when wave 5's extreme breaks the parallel by more than `significance`
    (price units; the book's "well beyond" is unquantified, so None -> (channel unchanged, INSUFFICIENT_DATA))."""
    if significance is None:
        return channel, INSUFFICIENT
    d = channel["d"]
    excess = d * (extreme[1] - value_at(channel["parallel"], extreme[0]))
    if excess > significance and channel["through"] != "P3":
        out = dict(channel)
        out["parallel"] = parallel(channel["base"], pts[3])
        out["through"] = "P3"
        out["redrawn"] = True
        return out, PASS
    return channel, PASS


def zigzag_channel(a0: Point, a1: Point, b1: Point, d: int) -> dict:
    """Zigzag channel: base line start(A)-end(B), parallel through end(A). d = direction of A."""
    base = line(a0, b1)
    return {"kind": "zigzag", "d": d, "base": base, "parallel": parallel(base, a1), "through": "A_end",
            "source": "VG App. A"}


def diagonal_13_line(p1: Point, p3: Point) -> Line:
    """The diagonal's 1-3 line (throw-over reference)."""
    return line(p1, p3)


def throw_over(ln: Line, extreme: Point, d: int) -> bool:
    """Throw-over: the extreme lies beyond the line (impulse parallel or diagonal 1-3 line) in direction d."""
    return beyond(d, extreme[1], value_at(ln, extreme[0]))


def _bar_price(bar: dict, side: int, semantics: str) -> float:
    if semantics == "INTRABAR":
        return bar["high"] if side > 0 else bar["low"]
    return bar["close"]


def line_break(ln: Line, bars: Sequence[dict], start_idx: int, side: int, semantics: str = "CLOSED_BAR") -> int | None:
    """First bar index >= start_idx whose close (CLOSED_BAR) or extreme (INTRABAR) is beyond ln on `side`."""
    for i in range(max(0, start_idx), len(bars)):
        if beyond(side, _bar_price(bars[i], side, semantics), value_at(ln, i)):
            return i
    return None


def completion_break(channel: dict, bars: Sequence[dict], after_idx: int, semantics: str = "CLOSED_BAR") -> int | None:
    """Completion evidence: after wave 5 (impulse) or wave C (zigzag) ends at after_idx, the first bar that breaks
    back through the base line (impulse P2-P4; zigzag start(A)-end(B), the line opposite the zigzag's direction).
    Returns the bar index or None."""
    return line_break(channel["base"], bars, after_idx + 1, -channel["d"], semantics)
