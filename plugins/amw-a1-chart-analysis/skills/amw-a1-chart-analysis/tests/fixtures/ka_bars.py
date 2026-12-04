"""Closed-bar builder for an expanded-flat test shape: a start, A down, B up as a zigzag (a, b, c) beyond the start of A,
then a C decline that gaps down, and a small bounce after the C low that confirms it. Bar times are bar numbers on a
30-minute step (no date / clock logic is read from them).

bars() with no pivots uses NEUTRAL_PIVOTS (made-up numbers). The K-A answer key's pivots are private: the K-A tests
load them from trade-data (tests/private_keys.py, key "K-A") and pass them in."""

T0, STEP = 1_700_000_000, 1800
NEUTRAL_PIVOTS = [1000.0, 1400.0, 800.0, 1360.0, 980.0, 1450.0, 930.0]
NEUTRAL_AFTER = (1000.0, 1050.0)
LEG_BARS = [6, 8, 6, 5, 6, 7]


def _leg(a, b, n):
    return [a + (b - a) * k / n for k in range(1, n)] + [b]


def bars(pivots=None, extra_after=None, gap_at_c=True):
    """Closed bars (dicts t/open/high/low/close) through `pivots` (start, then the ends of A, B-a, B-b, B-c, C).
    Each bar opens at the previous close; a leg-end bar reaches the pivot price with its wick and closes a little back,
    so the next bar never ties the pivot. Only the first C bar gaps: it opens below the B bar's low."""
    if pivots is None:
        pivots, extra_after = NEUTRAL_PIVOTS, NEUTRAL_AFTER if extra_after is None else extra_after
    path = [pivots[0]]
    ends = set()
    for (a, b), n in zip(zip(pivots, pivots[1:]), LEG_BARS):
        path += _leg(a, b, n)
        ends.add(len(path) - 1)
    path += list(extra_after or ())
    c_start = sum(LEG_BARS[:5])                     # index of the B-c end bar in `path`
    rows, prev_close = [], pivots[0] - 10.0
    for i, price in enumerate(path):
        o = prev_close
        close = price
        if i in ends and i:
            back = (path[i] - path[i - 1]) * .25
            close = price - back                     # wick to the pivot, close a quarter step back
        if gap_at_c and i == c_start + 1:
            o = rows[-1]["low"] - 40.0               # gap down: opens below the B bar's low and closes lower
            close = price = min(price, o - 30.0)
        hi, lo = max(o, close, price), min(o, close, price)
        rows.append({"t": T0 + i * STEP, "open": o, "high": hi, "low": lo, "close": close})
        prev_close = close
    return rows
