"""Order 15 inputs (code supplies data only; nothing here decides): the option chain snapshot, the owner's settings, the
trade horizon and the track record, each as one plain text block for the model.

Shapes (all given by the caller, ATP):
- chain: {"underlying_ltp", "expiry" (optional label), "lot_size", "sessions_to_expiry",
          "rows": [{"strike", "call": {bid, ask, ltp, iv, delta, oi}, "put": {...}}]}
- settings: {name: value}; a value of None (unreadable) is written as "not given", never filled in here.
- horizon: (n_bars, timeframe) or None.
- track: graded items from track.grade(); the newest last.
"""
from __future__ import annotations

NOT_GIVEN = "not given"
SIDE_KEYS = ("bid", "ask", "ltp", "iv", "delta", "oi")
SETTING_NAMES = ("lots", "stop_loss_rule", "risk_reward", "exit_rules", "spread_width")
TRACK_LAST = 20


def _n(v, nd=2) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.{nd}f}".rstrip("0").rstrip(".") if nd else str(int(v))
    return str(v)


def chain_text(instrument: str, chain: dict | None, *, around: int = 15) -> str:
    """CSV of the strikes nearest the underlying price; missing values are left empty (not estimated)."""
    if not chain or not chain.get("rows"):
        return f"Option chain {instrument}: {NOT_GIVEN}."
    ltp = chain.get("underlying_ltp")
    rows = sorted(chain["rows"], key=lambda r: float(r["strike"]))
    if isinstance(ltp, (int, float)) and rows:
        i = min(range(len(rows)), key=lambda k: abs(float(rows[k]["strike"]) - ltp))
        rows = rows[max(0, i - around): i + around + 1]
    head = [f"Option chain {instrument} (trading expiry"
            + (f" {chain['expiry']}" if chain.get("expiry") else "") + "):",
            (f"underlying {_n(ltp)}; lot size {_n(chain.get('lot_size')) or NOT_GIVEN}; "
             f"sessions to expiry {_n(chain.get('sessions_to_expiry')) or NOT_GIVEN}"),
            "strike," + ",".join(f"ce_{k}" for k in SIDE_KEYS) + "," + ",".join(f"pe_{k}" for k in SIDE_KEYS)]
    for r in rows:
        c, p = r.get("call") or {}, r.get("put") or {}
        cells = [_n(float(r["strike"]))] + [_n(c.get(k), 4 if k == "delta" else 2) for k in SIDE_KEYS] \
            + [_n(p.get(k), 4 if k == "delta" else 2) for k in SIDE_KEYS]
        head.append(",".join(cells))
    return "\n".join(head)


def settings_text(settings: dict | None) -> str:
    s = settings or {}
    names = list(SETTING_NAMES) + [k for k in s if k not in SETTING_NAMES]
    parts = [f"{k}: {NOT_GIVEN if s.get(k) in (None, '') else s[k]}" for k in names]
    return "Owner settings (from his dashboard): " + "; ".join(parts) + "."


def horizon_text(horizon) -> str:
    if not horizon or horizon[0] in (None, 0):
        return f"Trade horizon: {NOT_GIVEN}."
    n, tf = horizon
    return f"Trade horizon: {int(n)} bars of {tf}"


def _plan_brief(it: dict) -> str:
    o = it.get("option") or {}
    legs = "/".join(f"{str(g.get('action', ''))[:1]}{_n(g.get('strike'))}{g.get('type', '')}"
                    for g in o.get("legs") or [])
    proj = ", ".join(_n(p.get("price") if isinstance(p, dict) else p) for p in (it.get("projections") or [])[:2])
    return (f"{it.get('action')} plan {it.get('type')} {it.get('setup_id') or ''} {it.get('side') or ''} | "
            f"area {_n(it.get('area_low'))}-{_n(it.get('area_high'))} | void {_n(it.get('invalidation'))} | "
            f"next {proj or '-'} | {o.get('structure') or '-'} {legs}").replace("  ", " ")


def track_text(items: list[dict] | None) -> str:
    graded = [i for i in (items or []) if i.get("outcome")][-TRACK_LAST:]
    if not graded:
        return "Track record: none yet."
    lines = [f"Track record (last {len(graded)}, oldest first): {counts_line(graded)}"]
    for i in graded:
        pnl = i.get("option_pnl")
        lines.append(f"- {i['outcome']}: {_plan_brief(i)}" + (f" | option P&L {_n(pnl)}" if pnl is not None else ""))
    return "\n".join(lines)


def counts_line(items: list[dict] | None) -> str:
    """'W / L / E' over the last 20 graded items (OPEN items are not counted)."""
    g = [i for i in (items or []) if i.get("outcome") in ("WIN", "LOSS", "EXPIRED")][-TRACK_LAST:]
    w = sum(i["outcome"] == "WIN" for i in g)
    lo = sum(i["outcome"] == "LOSS" for i in g)
    e = sum(i["outcome"] == "EXPIRED" for i in g)
    return f"{w} / {lo} / {e}"
