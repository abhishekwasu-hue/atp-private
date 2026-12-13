"""Owner G0 round 7 (made-up neutral numbers, the SHAPE of the owner's complaint, no market data): an earlier fall, then
an impulse 1-2-3 up (waves 1 and 3 fives, wave 2 a zigzag), then a fall of three single legs (a-b-c, its low above the
wave-1 end), then a rise beyond the wave-3 top and a small pullback. The larger timeframe (`G` smaller bars per bar)
has closed only up to the fall's low: the rise beyond the 3 top is in its running bar, seen only on the smaller
timeframe's closed bars (as a daily bar that has not closed yet)."""
from fixtures import nested_bars as NB

G = 16
FALL = (1560, (1000, "C", 2))
UP = ((1200, "M", 2), (1100, "C", 1), (1500, "M", 2))
ABC = ((1400, "M", 0), (1450, "C", 0), (1360, "M", 0))
RISE = (1430, 1405, 1530, 1490)
LEVELS = {"w1_end": 1200.0, "w3_end": 1500.0, "abc_low": 1360.0, "new_high": 1530.0, "last": 1490.0}


def agg(rows: list, n: int) -> list[dict]:
    """Every `n` bars -> one larger bar (t = the close of its last bar); an incomplete group is not a closed bar."""
    out = []
    for i in range(0, len(rows) - len(rows) % n, n):
        g = rows[i:i + n]
        out.append({"t": g[-1]["t"], "open": g[0]["open"], "high": max(x["high"] for x in g),
                    "low": min(x["low"] for x in g), "close": g[-1]["close"]})
    return out


def frames(*, with_fall: bool = True, top_lags: bool = True, unit: float = 4.0) -> dict:
    """{"big": larger timeframe bars, "small": smaller timeframe bars}."""
    pre = NB.path([FALL[0], FALL[1], *UP, *ABC] if with_fall else [1000, *UP, *ABC])
    rows = NB.bars(pre, unit=unit)
    pad = (G - len(rows) % G) % G
    first = rows[0]
    rows = [dict(first, t=first["t"] - (pad - i) * NB.STEP) for i in range(pad)] + rows
    tail = NB.bars([pre[-1], *RISE], unit=unit * 6, t0=rows[-1]["t"])[1:]
    assert len(tail) < G
    small = rows + tail
    return {"big": agg(rows if top_lags else small, G), "small": small}
