"""M10: options structure selector and payoff maths (analysis only; no orders, no sizing - C3).

Source: notes_VisualGuideEW_IMPLEMENTATION.md section 10. Only the option prices supplied by the caller are used; a
missing price gives INSUFFICIENT_DATA (premiums are never invented). Expiry is a bar count: the M5 bar-count projection
plus policy.expiry_buffer_bars (None -> no expiry suggestion). execution_eligible is False everywhere.
"""
from __future__ import annotations

from ew_types import INSUFFICIENT, Policy

# Wave scenario (from M6) -> book structure, per trade side
SCENARIOS = {
    "SHORT_MOVE_TO_TARGET": {"LONG": "BULL_CALL_SPREAD", "SHORT": "BEAR_PUT_SPREAD"},
    "TREND_BIAS_WAVE4_RISK": {"LONG": "BEAR_CALL_LADDER", "SHORT": "BULL_PUT_LADDER"},
    "BIG_MOVE_EITHER_WAY": {"LONG": "LONG_STRADDLE", "SHORT": "LONG_STRADDLE", "ANY": "LONG_STRADDLE"},
}
_NOTES = {
    "BULL_CALL_SPREAD": "buy ATM call, sell OTM call with the strike nearest the wave target, same expiry",
    "BEAR_PUT_SPREAD": "buy ATM put, sell OTM put with the strike nearest the wave target, same expiry",
    "BEAR_CALL_LADDER": "sell ITM/ATM call K1, buy OTM call K2, buy further OTM call K3 near the first wave-5 "
                        "projection; aim for a net credit",
    "BULL_PUT_LADDER": "sell ITM/ATM put K1, buy OTM put K2, buy further OTM put K3 near the first wave-5 projection; "
                       "aim for a net credit",
    "LONG_STRADDLE": "buy ATM call + ATM put, same strike and expiry (cheaper: long strangle); check IV vs its range",
}


def select_structure(scenario: str, side: str = "ANY", cheaper: bool = False) -> dict:
    """Book table 10: scenario + side -> structure name and construction note."""
    table = SCENARIOS.get(scenario)
    if table is None:
        raise ValueError(f"unknown scenario {scenario}")
    name = table.get(side.upper()) or table.get("ANY")
    if name is None:
        raise ValueError(f"scenario {scenario} needs side LONG or SHORT")
    if name == "LONG_STRADDLE" and cheaper:
        name = "LONG_STRANGLE"
    return {"structure": name, "construction": _NOTES.get(name, _NOTES["LONG_STRADDLE"]),
            "execution_eligible": False}


def _missing(*prices) -> bool:
    return any(p is None for p in prices)


def vertical_spread(kind: str, k_long: float, p_long: float | None, k_short: float, p_short: float | None) -> dict:
    """BEAR_PUT or BULL_CALL debit spread: max risk = debit, max reward = width - debit, BE = K_long -/+ debit."""
    if kind not in ("BEAR_PUT", "BULL_CALL"):
        raise ValueError("kind must be BEAR_PUT or BULL_CALL")
    if _missing(p_long, p_short):
        return {"structure": kind + "_SPREAD", "status": INSUFFICIENT, "execution_eligible": False}
    debit = p_long - p_short
    width = abs(k_long - k_short)
    be = k_long - debit if kind == "BEAR_PUT" else k_long + debit
    return {"structure": kind + "_SPREAD", "status": "OK", "debit": debit, "max_risk": debit,
            "max_reward": width - debit, "breakevens": [be], "execution_eligible": False}


def ladder(kind: str, k1: float, p1: float | None, k2: float, p2: float | None, k3: float, p3: float | None) -> dict:
    """BEAR_CALL (sell K1 call, buy K2 and K3 calls) or BULL_PUT (put mirror).
    credit = p1 - p2 - p3; max risk = |K2 - K1| - credit; calls: BE_low = K1 + credit, BE_high = K3 + max risk;
    puts: BE_high = K1 - credit, BE_low = K3 - max risk. With no net credit the lower-risk-side BE does not exist."""
    if kind not in ("BEAR_CALL", "BULL_PUT"):
        raise ValueError("kind must be BEAR_CALL or BULL_PUT")
    if _missing(p1, p2, p3):
        return {"structure": kind + "_LADDER", "status": INSUFFICIENT, "execution_eligible": False}
    credit = p1 - p2 - p3
    max_risk = abs(k2 - k1) - credit
    if kind == "BEAR_CALL":
        near, far = (k1 + credit if credit > 0 else None), k3 + max_risk
    else:
        near, far = (k1 - credit if credit > 0 else None), k3 - max_risk
    bes = [b for b in (near, far) if b is not None]
    return {"structure": kind + "_LADDER", "status": "OK", "credit": credit, "max_risk": max_risk,
            "breakevens": sorted(bes), "execution_eligible": False}


def straddle(k_call: float, p_call: float | None, k_put: float, p_put: float | None) -> dict:
    """Long straddle (same strike) or strangle (different strikes): BE = K_call + debit / K_put - debit."""
    name = "LONG_STRADDLE" if k_call == k_put else "LONG_STRANGLE"
    if _missing(p_call, p_put):
        return {"structure": name, "status": INSUFFICIENT, "execution_eligible": False}
    debit = p_call + p_put
    return {"structure": name, "status": "OK", "debit": debit, "max_risk": debit,
            "breakevens": [k_put - debit, k_call + debit], "execution_eligible": False}


def breakevens_inside(breakevens: list[float], target_range: tuple[float, float] | None) -> str:
    """PASS when every breakeven lies inside the M5 target range [low, high]; FAIL otherwise; no range -> INSUFFICIENT."""
    if not target_range or not breakevens:
        return INSUFFICIENT
    lo, hi = min(target_range), max(target_range)
    return "PASS" if all(lo <= b <= hi for b in breakevens) else "FAIL"


def expiry_bars(projected_bars: int | None, policy: Policy) -> int | None:
    """Expiry as a bar count: projection + policy.expiry_buffer_bars (book rejected the expiry that matched the
    projection exactly). Buffer or projection unset -> None (no suggestion)."""
    if projected_bars is None or policy.expiry_buffer_bars is None:
        return None
    return int(projected_bars) + int(policy.expiry_buffer_bars)


def evaluate(structure: dict, target_range: tuple[float, float] | None, projected_bars: int | None,
             policy: Policy) -> dict:
    """Attach the BE-inside-targets check and the expiry suggestion to a payoff result (analysis only)."""
    out = dict(structure)
    out["breakevens_inside_targets"] = (INSUFFICIENT if structure.get("status") != "OK"
                                        else breakevens_inside(structure.get("breakevens") or [], target_range))
    out["expiry_bars"] = expiry_bars(projected_bars, policy)
    out["execution_eligible"] = False
    return out
