"""Closed bars with a known multi-degree structure (prompt 12 X2 / X3 tests; made-up neutral numbers).

expand(a, b, kind, depth) turns one move into its sub-waves: a motive move into five (1-2-3-4-5, wave 3 the longest,
wave 4 clear of wave 1), a corrective move into a zigzag (A-B-C), recursively `depth` degrees deep. bars() draws the
pivot path as closed bars (each leg's bars proportional to its size, a wick at every pivot). Bar times are bar numbers
on a fixed step (no date / clock logic is read from them)."""

T0, STEP = 1_700_000_000, 3600
MOTIVE = (.3, .18, .75, .62, 1.0)          # sub-wave ends as fractions of the move (P1..P5)
ZIGZAG = (.6, .35, 1.0)                     # A, B, C
KINDS = {"M": ("M", "C", "M", "C", "M"), "C": ("M", "C", "M")}


def expand(a: float, b: float, kind: str, depth: int) -> list[float]:
    """The pivot prices after `a` up to `b` (b included)."""
    if depth <= 0:
        return [b]
    ratios = MOTIVE if kind == "M" else ZIGZAG
    ends = [a + (b - a) * r for r in ratios]
    out, start = [], a
    for end, sub in zip(ends, KINDS[kind]):
        out += expand(start, end, sub, depth - 1)
        start = end
    return out


def path(segments) -> list[float]:
    """segments: [(start, (end, kind, depth)), ...] chained: the first item is the start price, then (end, kind, depth)."""
    start, *legs = segments
    out = [float(start)]
    for end, kind, depth in legs:
        out += expand(out[-1], float(end), kind, depth)
    return out


def bars(pivots, unit: float = 4.0, t0: int = T0, step: int = STEP) -> list[dict]:
    """Closed bars through `pivots`; a leg of size s takes max(3, s / unit) bars; a pivot bar carries the pivot price
    as its wick and closes a little back, so neighbouring bars never tie it."""
    prices = [float(pivots[0])]
    ends = {0}
    for a, b in zip(pivots, pivots[1:]):
        n = max(3, int(round(abs(b - a) / unit)))
        prices += [a + (b - a) * k / n for k in range(1, n + 1)]
        ends.add(len(prices) - 1)
    rows, prev = [], prices[0]
    for i, p in enumerate(prices):
        o = prev
        c = p
        if i in ends and 0 < i < len(prices) - 1:
            c = p - (p - prices[i - 1]) * .3
        hi, lo = max(o, c, p), min(o, c, p)
        rows.append({"t": t0 + i * step, "open": o, "high": hi, "low": lo, "close": c})
        prev = c
    return rows
