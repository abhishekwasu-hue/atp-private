"""M1: multi-degree swing pivots for the Elliott-wave engine (closed bars only, no look-ahead).

The book defines no pivot algorithm; the swing width per degree is an implementation parameter read from the
owner's existing chart-reader settings (Policy.degree_widths, Q2). Widths are bar counts, never clock time (C2).

Rules implemented here
- Bar i is a HIGH pivot when its high is the maximum of bars[i-width .. i+width]; LOW is the mirror.
- Equal extremes inside one window form ONE pivot at the latest bar carrying that extreme, so double tops /
  bottoms and a flat's B ending at A's start are kept (the old `market.pivots` dropped every tie).
- `known` = t of bar i+width: the close of the bar that confirms the pivot. A pivot is never emitted before
  that bar exists, and with `cutoff` no bar after the cutoff is read at all (C1).
- A bar that is both a HIGH and a LOW pivot (outside bar): the order of its high and low inside the bar is
  unknown, so neither side is kept, unless exactly one side is a *strict* extreme (no other bar in the window
  reaches it) while the other side only ties an earlier bar's extreme. The tied side then repeats a level an
  earlier bar already marked, so the strict side is kept. Both strict or both tied -> neither.
"""
from __future__ import annotations

from typing import Iterable, Sequence

from ew_types import HIGH, LOW, Pivot, Policy

DEGREES = ("higher", "middle", "lower")


def _closed(bars: Sequence, cutoff: int | None) -> list:
    """Bars whose close time is at or before the cutoff (all bars when cutoff is None)."""
    return list(bars) if cutoff is None else [b for b in bars if b.t <= cutoff]


def _side(values: Sequence[float], i: int, width: int, sign: int, merge_equal: bool = True) -> tuple[bool, bool]:
    """(is_pivot, is_strict) for position i on values (sign +1 = max, -1 = min) inside its window.

    is_pivot: values[i] is the window extreme and no LATER bar in the window carries the same extreme.
    is_strict: no other bar in the window reaches the extreme at all.
    """
    v = values[i]
    lo, hi = i - width, i + width
    for j in range(lo, hi + 1):
        if j != i and sign * (values[j] - v) > 0:
            return False, False
    if merge_equal and any(values[j] == v for j in range(i + 1, hi + 1)):
        return False, False                   # equal extremes merge into the later one (prompt 6 G1: switchable)
    strict = not any(values[j] == v for j in range(lo, i))
    return True, strict


def pivots(bars: Sequence, width: int, degree: str = "middle", *, cutoff: int | None = None,
           merge_equal: bool = True) -> list[Pivot]:
    """Confirmed swing pivots of one degree, in time order.

    bars: closed bars with t (close time), high and low. width: bars on each side (>= 1).
    cutoff: optional close time; bars after it are ignored, so every pivot and its confirmation bar are <= cutoff.
    """
    if width < 1:
        raise ValueError("Pivot width must be positive")
    data = _closed(bars, cutoff)
    highs = [float(b.high) for b in data]
    lows = [float(b.low) for b in data]
    out: list[Pivot] = []
    for i in range(width, len(data) - width):
        is_high, strict_high = _side(highs, i, width, 1, merge_equal)
        is_low, strict_low = _side(lows, i, width, -1, merge_equal)
        if is_high and is_low:
            if strict_high == strict_low:
                continue                      # ambiguous order inside one bar: keep neither
            is_high, is_low = strict_high, strict_low
        if not (is_high or is_low):
            continue
        bar, known = data[i], data[i + width].t
        out.append(Pivot(idx=i, t=bar.t, known=known, price=highs[i] if is_high else lows[i],
                         kind=HIGH if is_high else LOW, degree=degree))
    return out


def alternate(points: Iterable[Pivot]) -> list[Pivot]:
    """Alternating HIGH/LOW sequence: of two adjacent same-kind pivots keep the more extreme; a tie keeps the later."""
    swings: list[Pivot] = []
    for p in points:
        if not swings or p.kind != swings[-1].kind:
            swings.append(p)
        elif p.side * (p.price - swings[-1].price) >= 0:
            swings[-1] = p
    return swings


def with_extremes(points: Sequence[Pivot], bars: Sequence, degree: str, *, cutoff: int | None = None) -> list[Pivot]:
    """Prompt 4, B6: the pivot set always holds the highest high and the lowest low of the readable range. A width
    window cannot confirm an extreme within `width` bars of either edge, so such an extreme is added as a pivot:
    at the left edge it is confirmed by every later bar staying inside it (known = the bar after it); at the right edge
    it is the newest extreme, known at the last closed bar (provisional: a later bar may exceed it)."""
    data = _closed(bars, cutoff)
    if len(data) < 3:
        return list(points)
    out = list(points)
    for kind, values, pick in ((HIGH, [float(b.high) for b in data], max), (LOW, [float(b.low) for b in data], min)):
        target = pick(values)
        i = max(k for k, v in enumerate(values) if v == target)        # equal extremes: the later bar (M1)
        if any(p.t == data[i].t and p.kind == kind for p in out):
            continue
        known = data[min(i + 1, len(data) - 1)].t
        out.append(Pivot(idx=i, t=data[i].t, known=known, price=target, kind=kind, degree=degree))
    return alternate(sorted(out, key=lambda p: (p.t, p.idx)))


def multi_degree(bars: Sequence, policy: Policy, *, cutoff: int | None = None) -> dict[str, list[Pivot]]:
    """Alternating pivots for each degree ('higher', 'middle', 'lower') with the widths in policy.degree_widths.
    Every degree carries the readable range's highest high and lowest low (prompt 4, B6)."""
    widths = policy.degree_widths
    missing = [d for d in DEGREES if d not in widths]
    if missing:
        raise ValueError(f"degree_widths missing: {', '.join(missing)}")
    merge = getattr(policy, "merge_equal_extremes", True)
    return {d: with_extremes(alternate(pivots(bars, int(widths[d]), d, cutoff=cutoff, merge_equal=merge)), bars, d,
                             cutoff=cutoff)
            for d in DEGREES}
