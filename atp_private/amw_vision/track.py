"""Order 16 (replaces order 15 d as the grade): each trade is graded by its OPTION P&L under the owner's own exit
settings, PAPER-simulated from chain snapshots (grade_option): profit = WIN, loss = LOSS, still open = OPEN. The chart
result below (grade) stays as a separate column.

Order 15 (d), now the chart-result column: graded mechanically from closed bars. No judgement: a plan is a direction (from its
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


# ---------------------------------------------------------------- order 16: option P&L under the owner's exit settings
EXIT_KINDS = ("POINTS", "PCT", "RUPEES")


def entry_net(legs: list[dict]) -> float:
    """Net premium per unit at entry (credit > 0)."""
    return sum(float(g["price"]) * (1 if str(g["action"]).upper() == "SELL" else -1) for g in legs)


def _reached(rule: dict | None, pnl_units: float, units: int, premium: float, *, loss: bool) -> bool:
    """One owner stop / target rule on the structure's P&L. kind POINTS: per unit of net premium; PCT: % of the entry net
    premium; RUPEES: the whole trade. A rule with no kind or value is not applied."""
    if not rule or rule.get("kind") not in EXIT_KINDS or rule.get("value") in (None, ""):
        return False
    v = float(rule["value"])
    if rule["kind"] == "POINTS":
        x, lim = pnl_units, v
    elif rule["kind"] == "PCT":
        if premium == 0:
            return False
        x, lim = pnl_units, abs(premium) * v / 100.0
    else:
        x, lim = pnl_units * units, v
    return x <= -lim if loss else x >= lim


def grade_option(item: dict, snapshots: list[dict], exits: dict | None, *, lots: int, lot_size: int,
                 expiry_spot: float | None = None) -> dict:
    """PAPER simulation of one trade from chain snapshots taken after its entry (oldest first), under the owner's exits.

    snapshots: [{"t", "spot", "quotes": {(strike, "CE"|"PE"): {bid, ask, ltp}}}].
    exits (owner settings, never invented): {"stop": {kind, value} | None, "target": {kind, value} | None,
      "on_invalidation": bool (his per-deployment switch, default False), "on_target": bool (default False)}.
    expiry_spot: the settlement price once the expiry has passed (None = not expired).
    Returns {"outcome": WIN | LOSS | OPEN, "option_pnl" (rupees, last mark when OPEN), "exit_reason", "exit_t"}.
    A snapshot missing a leg's quote is skipped (not guessed). Profit > 0 = WIN; anything else closed = LOSS."""
    o = item.get("option") or {}
    legs = o.get("legs") or []
    ex = exits or {}
    units = max(1, int(lots)) * max(1, int(lot_size))
    prem = entry_net(legs) if legs else 0.0
    inv = _price(item.get("invalidation"))
    projs = [x for x in (_price(p) for p in item.get("projections") or []) if x is not None]
    up = projs[0] > inv if projs and inv is not None else None
    last = None
    for snap in snapshots:
        pnl = option_pnl(legs, snap.get("quotes") or {}, lots=1, lot_size=1)
        if pnl is None:
            continue
        last = (pnl, snap.get("t"))
        reason = None
        if _reached(ex.get("stop"), pnl, units, prem, loss=True):
            reason = "stop-loss (owner setting)"
        elif _reached(ex.get("target"), pnl, units, prem, loss=False):
            reason = "target (owner setting)"
        else:
            spot = snap.get("spot")
            if isinstance(spot, (int, float)) and up is not None:
                if ex.get("on_invalidation") and (spot <= inv if up else spot >= inv):
                    reason = "chart invalidation (owner switch on)"
                elif ex.get("on_target") and (spot >= projs[0] if up else spot <= projs[0]):
                    reason = "chart target (owner switch on)"
        if reason:
            rupees = round(pnl * units, 2)
            return {"outcome": "WIN" if rupees > 0 else "LOSS", "option_pnl": rupees, "exit_reason": reason,
                    "exit_t": snap.get("t")}
    if expiry_spot is not None and legs:
        from .verify import payoff
        rupees = round(payoff(legs, float(expiry_spot)) * units, 2)
        return {"outcome": "WIN" if rupees > 0 else "LOSS", "option_pnl": rupees, "exit_reason": "expiry",
                "exit_t": None}
    return {"outcome": "OPEN", "option_pnl": None if last is None else round(last[0] * units, 2), "exit_reason": None,
            "exit_t": None if last is None else last[1]}
