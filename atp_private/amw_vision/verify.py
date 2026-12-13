"""Order 15 (f): verification only. Recompute net credit / debit, max profit, max loss and breakeven from the leg prices
the model used (payoff at expiry) and list every difference as a "calc mismatch" line. The model's answer is never changed.

The model may state money per lot either in index points or in rupees (points x lot size), and max profit / max loss also for
all lots (points x lot size x lots); a value matching any of them is not a mismatch. A sign is not compared for net / max loss
(credit vs debit is read from the legs). A worked text ("(300 - 116.35) x 20 x 5 = 18,365") is read by its result after the
last "="; a note in brackets ("83,683.65 (NIFTY ~25,661)") is not a value. Legs without prices: nothing to check, no line
(owner 10 Dec: no noise lines)."""
from __future__ import annotations

import re

UNLIMITED = float("inf")
_NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def _norm(t) -> str:
    t = str(t).upper()
    return "CE" if t in ("CE", "CALL", "C") else "PE"


def _first_num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        for k in ("points", "value", "per_lot", "amount", "rupees"):
            if k in v:
                return _first_num(v[k])
        return None
    s = _plain(str(v))
    if re.search(r"unlimit|infinite|∞", s, re.IGNORECASE):
        return UNLIMITED
    m = _NUM.search(s)
    return float(m.group().replace(",", "")) if m else None


def _plain(s: str) -> str:
    """The result of a worked text (after the last "=") without bracketed notes."""
    s = s.rsplit("=", 1)[-1]
    return re.sub(r"\([^()]*\)", " ", s)


def _nums(v) -> list[float]:
    if isinstance(v, list):
        return [x for x in (_first_num(i) for i in v) if x is not None]
    if isinstance(v, str):
        return [float(m.replace(",", "")) for m in _NUM.findall(_plain(v))]
    x = _first_num(v)
    return [] if x is None else [x]


def payoff(legs: list[dict], s: float) -> float:
    """Points per unit at expiry with underlying s, including the premiums."""
    total = 0.0
    for g in legs:
        k, p = float(g["strike"]), float(g["price"])
        intr = max(0.0, s - k) if _norm(g["type"]) == "CE" else max(0.0, k - s)
        total += (p - intr) if str(g["action"]).upper() == "SELL" else (intr - p)
    return total


def compute(legs: list[dict]) -> dict:
    """{net (credit > 0, points), max_profit, max_loss (points, positive = a loss; inf = unlimited), breakeven [..]}."""
    net = sum(float(g["price"]) * (1 if str(g["action"]).upper() == "SELL" else -1) for g in legs)
    ks = sorted({float(g["strike"]) for g in legs})
    pts = [0.0] + ks + [ks[-1] * 2 if ks else 1.0]
    vals = [payoff(legs, x) for x in pts]
    slope_hi = sum((1 if str(g["action"]).upper() == "BUY" else -1) for g in legs if _norm(g["type"]) == "CE")
    mx = UNLIMITED if slope_hi > 0 else max(vals)
    mn = -UNLIMITED if slope_hi < 0 else min(vals)
    bes = []
    for (x0, y0), (x1, y1) in zip(zip(pts, vals), zip(pts[1:], vals[1:])):
        if y0 == 0:
            bes.append(x0)
        elif y0 * y1 < 0:
            bes.append(round(x0 + (x1 - x0) * (-y0) / (y1 - y0), 2))
    if vals[-1] == 0:
        bes.append(pts[-1])
    return {"net": round(net, 2), "max_profit": mx if mx == UNLIMITED else round(mx, 2),
            "max_loss": UNLIMITED if mn == -UNLIMITED else round(-mn, 2), "breakeven": sorted(set(bes))}


def _close(model: float, pts: float, lot: int, tol: float, lots: float | None = None) -> bool:
    if model == UNLIMITED or pts == UNLIMITED:
        return model == pts
    m = abs(model)
    ways = [(pts, 1), (pts * lot, lot)] + ([(pts * lot * lots, lot * lots)] if lots and lots != UNLIMITED else [])
    return any(abs(m - abs(c)) <= max(tol * u, 0.01 * abs(c)) for c, u in ways)


def mismatches(option: dict, *, lot_size: int | None, tol: float = 0.5) -> list[str]:
    """Calc mismatch lines for one option trade (empty = the model's arithmetic agrees with its own leg prices)."""
    legs = option.get("legs") or []
    try:
        c = compute(legs)
    except (KeyError, TypeError, ValueError):
        return []                                          # no leg prices (no chain): nothing to check - the legs show "-"
    lot = int(lot_size or 1)
    lots = _first_num(option.get("lots"))
    out = []
    for key, mine in (("net_per_lot", c["net"]), ("max_profit", c["max_profit"]), ("max_loss", c["max_loss"])):
        v = _first_num(option.get(key))
        if v is None:
            out.append(f"calc mismatch: {key} not given (legs give {_show(mine)})")
        elif not _close(v, mine, lot, tol, None if key == "net_per_lot" else lots):
            out.append(f"calc mismatch: {key} {_show(v)} vs legs {_show(mine)} pts"
                       + ("" if mine == UNLIMITED else f" / {_show(mine * lot)} per lot"))
    nt, npl = _first_num(option.get("net_total")), _first_num(option.get("net_per_lot"))
    if None not in (lots, nt, npl) and UNLIMITED not in (lots, nt, npl) and \
            not any(abs(abs(nt) - abs(npl) * k * lots) <= max(tol * lot, 0.01 * abs(nt)) for k in (1, lot)):
        out.append(f"calc mismatch: net_total {_show(nt)} vs net_per_lot x lots {_show(abs(npl) * lots)}")
    model_be = sorted(_nums(option.get("breakeven")))
    if not (len(model_be) == len(c["breakeven"]) and all(abs(a - b) <= tol for a, b in zip(model_be, c["breakeven"]))):
        out.append(f"calc mismatch: breakeven {', '.join(_show(x) for x in model_be) or '-'} vs legs "
                   f"{', '.join(_show(x) for x in c['breakeven']) or '-'}")
    return out


def _show(v: float) -> str:
    return "unlimited" if v in (UNLIMITED, -UNLIMITED) else f"{v:,.2f}"
