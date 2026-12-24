"""AMW-MAP (owner 16 Dec: "support / resistance and trend lines must be drawn"): the CLASSIC lines of one timeframe, as
prompt v2.9 section 8f states them (J. Murphy / StockCharts ChartSchool) with the 8c display limits - nothing added.

8f rules used here:
- Horizontal support / resistance: a price where earlier swing highs / lows turned; prices within the tolerance setting
  (`sr_tolerance_pct` % of the last price) are the same level; the number of touches is given. Below the last close it
  acts as support, above as resistance (a broken support becomes resistance and the reverse: the side decides).
- Up trend line: through two or more rising swing lows; down trend line: through two or more falling swing highs;
  extended to the right. Two touches = TENTATIVE, three or more = VALID. Between its points prices do not violate it.
  The more touches and the longer it has held, the more significant: those are chosen.
- Channel: a trend line plus the parallel along the opposite swings (up channel: the highs; down channel: the lows).
8c / 8f display (not reading rules): only inside the relevance range; only what can act now (a line a close has already
crossed after its last point is not drawn); at most 2 trend lines or one channel; at most 3 horizontal levels, the
nearest above and below price first.

Each timeframe from its OWN closed bars and its own swing pivots (never merged). Closed bars only; no clock logic;
analysis only (never an order, a stop or a target). Every number is a Policy setting.
"""
from __future__ import annotations

from collections.abc import Sequence

from ew_types import HIGH, LOW

_EPS = 1e-9                     # float rounding only


def _f(r, k):
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _t(r):
    return int(r["t"] if isinstance(r, dict) else r.t)


def levels(swings: Sequence, last: float, rng: dict | None, policy) -> list[dict]:
    """8f horizontal levels: swing prices within the tolerance of each other are one level (its price = their mean,
    touches = how many); at least `sr_min_touches`; inside the relevance range; the nearest below and the nearest above
    the last close first (a side with none inside the range: its nearest level beyond it, TG-Q3), then the most touched
    of the rest inside the range (nearer first), at most `sr_max_levels`."""
    tol = abs(last) * float(policy.sr_tolerance_pct) / 100.0
    prices = sorted(float(s.price) for s in swings)
    groups: list[list[float]] = []
    for p in prices:
        if groups and p - groups[-1][0] <= tol:
            groups[-1].append(p)
        else:
            groups.append([p])
    found, beyond = [], []
    for g in groups:
        price = round(sum(g) / len(g), 2)
        if len(g) < int(policy.sr_min_touches) or price == round(last, 2):
            continue
        row = {"kind": "support" if price < last else "resistance", "price": price, "touches": len(g)}
        (beyond if rng and not rng["low"] <= price <= rng["high"] else found).append(row)
    below = sorted((x for x in found if x["kind"] == "support"), key=lambda x: last - x["price"])
    above = sorted((x for x in found if x["kind"] == "resistance"), key=lambda x: x["price"] - last)
    # TG-READ (owner 24 Dec, TG-Q3): a side with no level inside the relevance range still shows its nearest confirmed
    # level beyond it, so the chart has a support and a resistance whenever a confirmed swing lies on that side
    if not below:
        below = sorted((x for x in beyond if x["kind"] == "support"), key=lambda x: last - x["price"])[:1]
    if not above:
        above = sorted((x for x in beyond if x["kind"] == "resistance"), key=lambda x: x["price"] - last)[:1]
    out = [x for x in (below[:1] + above[:1])]
    rest = sorted((x for x in found if x not in out), key=lambda x: (-x["touches"], abs(x["price"] - last)))
    out += rest[:max(0, int(policy.sr_max_levels) - len(out))]
    return sorted(out, key=lambda x: -x["price"])


def _value(line: tuple, idx: float) -> float:
    (x1, y1), (x2, y2) = line
    return y1 + (y2 - y1) * (idx - x1) / (x2 - x1)


def _best_line(pts: list, rows: list, side: int, tol: float) -> dict | None:
    """The 8f trend line on one side (side -1: an up line under rising lows; +1: a down line over falling highs) with the
    most touches, then held longest: through two swings of that kind, rising (up) / falling (down); no bar between its
    first point and its last touch beyond it by more than the tolerance; no close after its last touch beyond it (8c:
    only what can act now). Touches = the swings of that kind within the tolerance of the line."""
    n = len(rows)
    best, key = None, None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            a, b = pts[i], pts[j]
            if b.idx == a.idx or (side < 0 and b.price <= a.price) or (side > 0 and b.price >= a.price):
                continue
            line = ((a.idx, float(a.price)), (b.idx, float(b.price)))
            on = [p for p in pts if p.idx >= a.idx and abs(float(p.price) - _value(line, p.idx)) <= tol]
            last_touch = max(p.idx for p in on)
            ok = True
            for k in range(a.idx, n):
                v = _value(line, k)
                r = rows[k]
                # 8f: between its points all prices stay on one side (no tolerance); after its last touch a close
                # beyond it ends it (8c: only what can act now)
                beyond = (_f(r, "low") < v - _EPS) if side < 0 else (_f(r, "high") > v + _EPS)
                crossed = (_f(r, "close") < v - _EPS) if side < 0 else (_f(r, "close") > v + _EPS)
                if (k <= last_touch and beyond) or (k > last_touch and crossed):
                    ok = False
                    break
            if not ok:
                continue
            cand = (len(on), last_touch - a.idx)
            if key is None or cand > key:
                best, key = {"a": a, "b": b, "line": line, "touches": len(on), "last_touch": last_touch}, cand
    return best


def _out(kind: str, line: tuple, rows: list, touches: int) -> dict:
    (x1, y1), (x2, y2) = line
    return {"kind": kind, "t1": _t(rows[int(x1)]), "p1": round(y1, 2), "t2": _t(rows[int(x2)]), "p2": round(y2, 2),
            "touches": touches, "valid": touches >= 3, "value_last": round(_value(line, len(rows) - 1), 2)}


def trend_lines(swings: Sequence, rows: Sequence, rng: dict | None, policy) -> list[dict]:
    """8f trend lines of this timeframe: the best up line and the best down line (2 trend lines); when only one side has
    one, that line and its parallel through the farthest opposite swing between its points (one channel). A line whose
    value at the last bar is outside the relevance range is not drawn."""
    rows = list(rows)
    if len(rows) < 3:
        return []
    last = _f(rows[-1], "close")
    tol = abs(last) * float(policy.sr_tolerance_pct) / 100.0
    n = len(rows)
    lows = sorted((s for s in swings if s.kind == LOW and 0 <= s.idx < n), key=lambda s: s.idx)
    highs = sorted((s for s in swings if s.kind == HIGH and 0 <= s.idx < n), key=lambda s: s.idx)

    def inside(line):
        v = _value(line, n - 1)
        return rng is None or rng["low"] <= v <= rng["high"]

    up = _best_line(lows, rows, -1, tol)
    down = _best_line(highs, rows, 1, tol)
    up = up if up and inside(up["line"]) else None
    down = down if down and inside(down["line"]) else None
    out = []
    if up and down:
        out = [_out("up", up["line"], rows, up["touches"]), _out("down", down["line"], rows, down["touches"])]
    elif up or down:
        m, side = (up, -1) if up else (down, 1)
        between = [s for s in (highs if side < 0 else lows) if m["a"].idx < s.idx < m["last_touch"]]
        out = [_out("channel_lower" if side < 0 else "channel_upper", m["line"], rows, m["touches"])]
        if between:
            (x1, y1), (x2, y2) = m["line"]
            far = max(between, key=lambda s: abs(float(s.price) - _value(m["line"], s.idx)))
            shift = float(far.price) - _value(m["line"], far.idx)
            par = ((x1, y1 + shift), (x2, y2 + shift))
            if inside(par):
                touch = sum(1 for s in (highs if side < 0 else lows) if abs(float(s.price) - _value(par, s.idx)) <= tol)
                out.append(_out("channel_upper" if side < 0 else "channel_lower", par, rows, max(1, touch)))
    return out[:int(policy.classic_max_lines)]                 # 2 trend lines, or one channel's 2 lines


def classic(swings: Sequence, rows: Sequence, rng: dict | None, policy, last: float | None = None) -> dict:
    """{"sr_levels", "trend_lines"} of one timeframe (8f with the 8c display limits). `last`: the price now (the newest
    closed bar of the smallest timeframe, as the reading's), else this timeframe's last close - it decides the side of a
    level (support below, resistance above)."""
    rows = list(rows)
    if not rows or not swings:
        return {"sr_levels": [], "trend_lines": []}
    seen = _t(rows[-1])
    sw = [s for s in swings if int(getattr(s, "known", s.t)) <= seen]          # confirmed by the last closed bar
    now = _f(rows[-1], "close") if last is None else float(last)
    return {"sr_levels": levels(sw, now, rng, policy), "trend_lines": trend_lines(sw, rows, rng, policy)}
