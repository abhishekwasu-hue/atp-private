"""M8: confirmation tags (evidence only; never a sizing or order change).

Source: notes_VisualGuideEW_IMPLEMENTATION.md section 7. Only RSI divergence is on by default (the owner's indicator).
MACD needs policy.enable_macd; engulfing, dark cloud cover and the single-bar close location need policy.enable_candles.
A disabled tool returns status "DISABLED"; missing evidence returns INSUFFICIENT_DATA (never a silent PASS).
All series are computed bar by bar from closed bars only: the value at index i uses bars[0..i] (no look-ahead).
"""
from __future__ import annotations

from typing import Any, Iterable

from ew_types import HIGH, INSUFFICIENT, LOW, Policy

DISABLED = "DISABLED"
BEARISH, BULLISH, NONE = "BEARISH", "BULLISH", "NONE"
PRESENT, ABSENT = "PRESENT", "ABSENT"
CONFLICT, AGREE = "CONFLICT", "AGREE"
# direction each tag argues for (+1 up / -1 down); tags not listed are neutral
TAG_SIDE = {BULLISH: 1, BEARISH: -1, "BULLISH_ENGULFING": 1, "DARK_CLOUD_COVER": -1,
            "BULLS_IN_CONTROL": 1, "BEARS_IN_CONTROL": -1}


# ---- indicators ---------------------------------------------------------------------------------------------

def rsi(bars, period: int) -> list[float | None]:
    """Wilder RSI on closes; None until `period` changes exist. avg loss 0 -> 100 (avg gain 0 too -> 50)."""
    if period < 1:
        raise ValueError("period must be >= 1")
    closes = [float(b.close) for b in bars]
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag, al = sum(gains[:period]) / period, sum(losses[:period]) / period

    def value(g: float, l: float) -> float:
        if l == 0:
            return 50.0 if g == 0 else 100.0
        return 100.0 - 100.0 / (1.0 + g / l)

    out[period] = value(ag, al)
    for i in range(period + 1, len(closes)):
        ag = (ag * (period - 1) + gains[i - 1]) / period
        al = (al * (period - 1) + losses[i - 1]) / period
        out[i] = value(ag, al)
    return out


def _ema(values: list[float | None], n: int) -> list[float | None]:
    """EMA seeded with the SMA of the first n available values; None before that."""
    out: list[float | None] = [None] * len(values)
    k = 2.0 / (n + 1)
    seed: list[float] = []
    prev = None
    for i, v in enumerate(values):
        if v is None:
            continue
        if prev is None:
            seed.append(v)
            if len(seed) == n:
                prev = sum(seed) / n
                out[i] = prev
            continue
        prev = prev + k * (v - prev)
        out[i] = prev
    return out


def macd(bars, fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
    """MACD line = EMA(fast) - EMA(slow); signal = EMA(signal) of the line; hist = line - signal."""
    closes = [float(b.close) for b in bars]
    ef, es = _ema(closes, fast), _ema(closes, slow)
    line = [None if a is None or b is None else a - b for a, b in zip(ef, es)]
    sig = _ema(line, signal)
    hist = [None if a is None or b is None else a - b for a, b in zip(line, sig)]
    return {"line": line, "signal": sig, "hist": hist}


# ---- divergence ---------------------------------------------------------------------------------------------

def _pivot(p: Any) -> tuple[int, float, str]:
    """Accept an ew_types.Pivot, a dict {idx, price, kind} or a tuple (idx, price, kind)."""
    if isinstance(p, dict):
        return int(p["idx"]), float(p["price"]), p["kind"]
    if isinstance(p, (tuple, list)):
        return int(p[0]), float(p[1]), p[2]
    return int(p.idx), float(p.price), p.kind


def _one_divergence(first, second, values: list[float | None]) -> dict:
    i1, p1, k1 = _pivot(first)
    i2, p2, k2 = _pivot(second)
    res = {"first_idx": i1, "second_idx": i2, "kind": k2}
    if k1 != k2 or i2 <= i1:
        return {**res, "type": INSUFFICIENT, "reason": "pair must be two pivots of the same kind in time order"}
    if not (0 <= i1 < len(values) and 0 <= i2 < len(values)) or values[i1] is None or values[i2] is None:
        return {**res, "type": INSUFFICIENT, "reason": "indicator not available at a pivot"}
    v1, v2 = values[i1], values[i2]
    res.update(ind_first=v1, ind_second=v2)
    if k2 == HIGH and p2 > p1 and v2 < v1:
        return {**res, "type": BEARISH}
    if k2 == LOW and p2 < p1 and v2 > v1:
        return {**res, "type": BULLISH}
    return {**res, "type": NONE}


def rsi_divergence(pairs: Iterable, values: list[float | None]) -> list[dict]:
    """Divergence at matched price pivots. pairs: [(earlier pivot, later pivot)], both HIGH or both LOW.
    Bearish: higher price high with a lower indicator value; bullish: lower price low with a higher value."""
    return [_one_divergence(a, b, values) for a, b in pairs]


def _anchor_pivot(count: dict, k: int, bars) -> tuple[int, float, str] | None:
    """Anchor k of a count as (bar index, price, HIGH|LOW) using the anchor's bar time (no clock logic)."""
    t, price = count["anchors"][k][0], float(count["anchors"][k][1])
    idx = next((i for i, b in enumerate(bars) if b.t == t), None)
    if idx is None:
        return None
    prev = float(count["anchors"][k - 1][1])
    return idx, price, HIGH if price > prev else LOW


def wave_pair_divergence(count: dict, values: list[float | None], bars) -> dict:
    """Book pairs: end of wave 3 vs end of wave 5 (impulse / diagonal), end of A vs end of C (zigzag / flat)."""
    pat, n = (count.get("pattern") or "").lower(), len(count.get("anchors") or [])
    if ("impulse" in pat or "diagonal" in pat) and n >= 6:
        label, ka, kb = "3v5", 3, 5
    elif (pat.startswith("flat") or "zigzag" in pat) and n >= 4:
        label, ka, kb = "AvC", n - 3, n - 1
    else:
        return {"pair": None, "type": INSUFFICIENT, "reason": "no completed 3/5 or A/C pair in this count"}
    a, b = _anchor_pivot(count, ka, bars), _anchor_pivot(count, kb, bars)
    if a is None or b is None:
        return {"pair": label, "type": INSUFFICIENT, "reason": "anchors not on the supplied bars"}
    return {"pair": label, **_one_divergence(a, b, values)}


def macd_divergence(pairs: Iterable, macd_result: dict, policy: Policy) -> dict:
    """Divergence on the MACD line and histogram at matched pivots; only when policy.enable_macd."""
    if not policy.enable_macd:
        return {"status": DISABLED}
    pairs = list(pairs)
    return {"status": "OK", "line": rsi_divergence(pairs, macd_result["line"]),
            "hist": rsi_divergence(pairs, macd_result["hist"])}


# ---- candles ------------------------------------------------------------------------------------------------

def bullish_engulfing(prev: Any, cur: Any, policy: Policy) -> str:
    """Opens below the prior close and closes above the prior open (book definition, nothing more)."""
    if not policy.enable_candles:
        return DISABLED
    return PRESENT if cur.open < prev.close and cur.close > prev.open else ABSENT


def dark_cloud_cover(prev: Any, cur: Any, policy: Policy) -> str:
    """Prior bar bullish; open above the prior high; close at least policy.dark_cloud_depth (fraction of the prior
    body) down into the prior body. depth None ("well into", not quantified by the book) -> INSUFFICIENT_DATA."""
    if not policy.enable_candles:
        return DISABLED
    if policy.dark_cloud_depth is None:
        return INSUFFICIENT
    body = prev.close - prev.open
    if body <= 0:
        return ABSENT
    # "into the prior body": the close stays inside the body (a close below the prior open is engulfing, not this tag)
    deep = prev.open < cur.close <= prev.close - policy.dark_cloud_depth * body
    return PRESENT if cur.open > prev.high and deep else ABSENT


def close_location(bar: Any, policy: Policy) -> dict:
    """loc = (C - L) / (H - L) with control tags from the policy (book: bears in control -> close in the bottom
    10-20%; a close above 50% -> bears were not in control; mirror for bulls). Gated by policy.enable_candles."""
    if not policy.enable_candles:
        return {"status": DISABLED}
    rng = bar.high - bar.low
    if rng <= 0:
        return {"status": INSUFFICIENT, "loc": None, "tag": None}
    loc = (bar.close - bar.low) / rng
    if loc <= policy.bear_control_max:
        tag = "BEARS_IN_CONTROL"
    elif loc >= policy.bull_control_min:
        tag = "BULLS_IN_CONTROL"
    elif loc > policy.control_mid:
        tag = "BEARS_NOT_IN_CONTROL"
    elif loc < policy.control_mid:
        tag = "BULLS_NOT_IN_CONTROL"
    else:
        tag = "NEUTRAL"
    return {"status": "OK", "loc": loc, "tag": tag}


# ---- agreement ----------------------------------------------------------------------------------------------

def conflict(wave_side: int | str, tags: Iterable[str]) -> dict:
    """CONFLICT when any directional indicator tag argues against the wave direction (book: skip or trade smaller;
    sizing is the owner's setting, so this is a tag only). AGREE when at least one agrees and none disagrees."""
    s = wave_side if isinstance(wave_side, int) else (1 if str(wave_side).upper() in ("LONG", "UP", "BULLISH") else -1)
    tags = [t for t in tags if t in TAG_SIDE]
    against = [t for t in tags if TAG_SIDE[t] != s]
    agree = [t for t in tags if TAG_SIDE[t] == s]
    tag = CONFLICT if against else (AGREE if agree else NONE)
    return {"tag": tag, "agree": agree, "against": against}
