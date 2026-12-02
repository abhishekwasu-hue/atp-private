"""K-A answer key (prompt 4) as closed bars: pivots 25995, 25335, 25978, 25563, 26081, then a decline that gaps down
and trades to 25532 (a small bounce after it confirms that low). Prices are pivot inputs; bar times are bar numbers
on a 30-minute step (no date / clock logic is read from them)."""

T0, STEP = 1_700_000_000, 1800
PIVOTS = [25600.0, 25995.0, 25335.0, 25978.0, 25563.0, 26081.0, 25532.0]
LEG_BARS = [6, 8, 6, 5, 6, 7]


def _leg(a, b, n):
    return [a + (b - a) * k / n for k in range(1, n)] + [b]


def bars(extra_after=(25600.0, 25650.0), gap_at_c=True):
    """Closed bars (dicts t/open/high/low/close). Each bar opens at the previous close; a leg-end bar reaches the pivot
    price with its wick and closes a little back, so the next bar never ties the pivot. Only the first C bar gaps:
    it opens below the B bar's low."""
    path = [PIVOTS[0]]
    ends = set()
    for (a, b), n in zip(zip(PIVOTS, PIVOTS[1:]), LEG_BARS):
        path += _leg(a, b, n)
        ends.add(len(path) - 1)
    path += list(extra_after)
    c_start = sum(LEG_BARS[:5])                     # index of the 26081 bar in `path`
    rows, prev_close = [], PIVOTS[0] - 10.0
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
