"""Order 15 (d): the track record, graded mechanically from closed bars. No judgement: a plan is a direction (from its
first projection against its invalidation), the first projection and the invalidation; the first one touched wins.

- WIN: the first projection is touched before the invalidation.
- LOSS: the invalidation is touched first. Both inside the same bar: LOSS (the order inside a bar is not known;
  OPEN_QUESTIONS default).
- EXPIRED: neither touched by the option expiry.
- OPEN: neither touched yet, expiry not reached.
"""
from __future__ import annotations

OUTCOMES = ("WIN", "LOSS", "EXPIRED", "OPEN")


def _price(p):
    v = p.get("price") if isinstance(p, dict) else p
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def items_from(answer: dict) -> list[dict]:
    """The plans to store from one answer: the TRADE_NOW plan, or every WAIT plan as a candidate (graded only once a
    later read makes it READY; see became_ready). NO_TRADE stores nothing."""
    d = answer.get("decision") or {}
    action = d.get("action")
    if action not in ("TRADE_NOW", "WAIT"):
        return []
    plans = (answer.get("q") or {}).get("plans") or []
    ref = str(d.get("plan_ref") or "").strip().upper()
    out = []
    for p in plans:
        if action == "TRADE_NOW" and ref and ref not in (str(p.get("type", "")).upper(), f"PLAN {p.get('type')}".upper(),
                                                         str(p.get("setup_id", "")).upper()):
            continue
        a = p.get("area") or {}
        out.append({"action": action, "type": p.get("type"), "setup_id": p.get("setup_id"), "side": p.get("side"),
                    "area_low": a.get("low"), "area_high": a.get("high"), "invalidation": _price(p.get("invalidation")),
                    "projections": p.get("projections") or [], "option": p.get("option") or {},
                    "ready": action == "TRADE_NOW"})
        if action == "TRADE_NOW":
            break
    return out


def same_plan(a: dict, b: dict) -> bool:
    return (str(a.get("type")), str(a.get("setup_id")), str(a.get("side")).lower()) == \
           (str(b.get("type")), str(b.get("setup_id")), str(b.get("side")).lower())


def became_ready(item: dict, later: dict) -> bool:
    """A stored WAIT plan becomes READY when a later read gives TRADE_NOW for the same plan, or lists the same plan with
    Q4_status READY (same type, setup ID and side)."""
    d = later.get("decision") or {}
    for p in (later.get("q") or {}).get("plans") or []:
        cand = {"type": p.get("type"), "setup_id": p.get("setup_id"), "side": p.get("side")}
        if same_plan(item, cand) and (d.get("action") == "TRADE_NOW" or str(p.get("Q4_status", "")).upper() == "READY"):
            return True
    return False


def grade(item: dict, bars: list[dict], *, expired: bool) -> tuple[str, int | None]:
    """(outcome, index of the deciding bar). `bars` are the CLOSED bars after the item became READY, oldest first."""
    inv = _price(item.get("invalidation"))
    projs = [x for x in (_price(p) for p in item.get("projections") or []) if x is not None]
    if inv is None or not projs:
        return ("EXPIRED" if expired else "OPEN"), None
    target = projs[0]
    up = target > inv
    for i, b in enumerate(bars):
        hit_t = b["high"] >= target if up else b["low"] <= target
        hit_i = b["low"] <= inv if up else b["high"] >= inv
        if hit_i:
            return "LOSS", i
        if hit_t:
            return "WIN", i
    return ("EXPIRED" if expired else "OPEN"), None


def _norm(t) -> str:
    t = str(t).upper()
    return "CE" if t in ("CE", "CALL", "C") else "PE" if t in ("PE", "PUT", "P") else t


def option_pnl(legs: list[dict], quotes: dict, *, lots: int = 1, lot_size: int = 1) -> float | None:
    """Rupees at the grading point: each leg closed at the chain price (a sold leg bought back at ask, a bought leg sold at
    bid; LTP when that side is missing). quotes: {(strike, "CE"|"PE"): {bid, ask, ltp}}. None if a quote is missing."""
    total = 0.0
    for g in legs:
        q = quotes.get((float(g["strike"]), _norm(g["type"])))
        if not q:
            return None
        sell = str(g["action"]).upper() == "SELL"
        exit_ = q.get("ask") if sell else q.get("bid")
        exit_ = exit_ if exit_ not in (None, 0) else q.get("ltp")
        if exit_ is None:
            return None
        total += (float(g["price"]) - exit_) if sell else (exit_ - float(g["price"]))
    return round(total * lots * lot_size, 2)
