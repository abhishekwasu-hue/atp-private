"""Order 15 inputs (code supplies data only; nothing here decides): the option chain snapshot, the owner's settings, the
trade horizon and the track record, each as one plain text block for the model.

Shapes (all given by the caller, ATP):
- chain: {"underlying_ltp", "expiry" (optional label), "lot_size", "sessions_to_expiry",
          "rows": [{"strike", "call": {bid, ask, ltp, iv, delta, oi}, "put": {...}}],
          order 16: "vol": {"atm_iv", "atm_iv_percentile", "percentile_sessions", "hv", "hv_sessions", "iv_minus_hv", "skew",
          "india_vix"}, "events": [text] | None (None = not given)}
- trades (order 16): [{"instrument", "last_price", "chain"}] - trade instruments other than the read one (a SENSEX trade
  from the NIFTY read); the model maps its levels by the ratio of the two last prices.
- settings: {name: value}; a value of None (unreadable) is written as "not given", never filled in here.
- horizon: (n_bars, timeframe) or None.
- track: graded items from track.grade(); the newest last.
"""
from __future__ import annotations

import json

NOT_GIVEN = "not given"
SIDE_KEYS = ("bid", "ask", "ltp", "iv", "delta", "oi")
SETTING_NAMES = ("lots", "stop_loss_rule", "risk_reward", "exit_rules", "spread_width", "iv_high_threshold", "strike_rule",
                 "allowed_structures", "relevance_multiplier", "relevance_pct",   # order 16 / addenda 2-3: owner settings, inputs only
                 "sr_tolerance_pct")                                            # v2.9 (8f): "S/R tolerance %" (owner setting)
VOL_WORDS = (("atm_iv", "ATM IV %"), ("atm_iv_percentile", "ATM IV percentile"), ("hv", "HV %"), ("iv_minus_hv", "IV - HV"),
             ("skew", "skew (OTM put IV - OTM call IV, points)"), ("india_vix", "India VIX"))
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
            vol_text(chain),
            "strike," + ",".join(f"ce_{k}" for k in SIDE_KEYS) + "," + ",".join(f"pe_{k}" for k in SIDE_KEYS)]
    for r in rows:
        c, p = r.get("call") or {}, r.get("put") or {}
        cells = [_n(float(r["strike"]))] + [_n(c.get(k), 4 if k == "delta" else 2) for k in SIDE_KEYS] \
            + [_n(p.get(k), 4 if k == "delta" else 2) for k in SIDE_KEYS]
        head.append(",".join(cells))
    return "\n".join(head)


def vol_text(chain: dict) -> str:
    """Order 16: the volatility facts (data only; a missing value is written "not given", never estimated)."""
    v = chain.get("vol") or {}
    parts = []
    for k, word in VOL_WORDS:
        x = v.get(k)
        txt = _n(x) if x is not None else NOT_GIVEN
        if k == "atm_iv_percentile" and x is not None and v.get("percentile_sessions"):
            txt += f" (over {_n(v['percentile_sessions'])} recorded sessions)"
        if k == "hv" and x is not None and v.get("hv_sessions"):
            txt += f" ({_n(v['hv_sessions'])} sessions)"
        parts.append(f"{word} {txt}")
    ev = chain.get("events")
    parts.append("events before expiry: " + (NOT_GIVEN if ev is None else ("none" if not ev else "; ".join(map(str, ev)))))
    return "; ".join(parts)


def trades_text(read_instrument: str, read_last: float | None, trades: list[dict] | None) -> list[str]:
    """Order 16: the trade instruments other than the read one, each with its last price and chain. Format note: their
    trades go in plan.options.<INSTRUMENT> with the same fields as plan.option (the read instrument's trade)."""
    out = []
    for t in trades or []:
        name = str(t.get("instrument", "")).upper()
        if not name or name == read_instrument.upper():
            continue
        out.append(f"Trade instrument {name} (from the {read_instrument.upper()} read): last price "
                   f"{_n(t.get('last_price')) or NOT_GIVEN}; {read_instrument.upper()} last price {_n(read_last) or NOT_GIVEN}. "
                   f"Give its option trade for every plan in plan.options.{name} with the same fields as plan.option.")
        out.append(chain_text(name, t.get("chain")))
    return out


def gift_text(gift: dict | None) -> str:
    """Addendum 4: GIFT Nifty for the pre-open read (data only; the code computes nothing beyond the gap arithmetic)."""
    g = gift or {}
    if g.get("last") is not None and g.get("at_prev_close") is None and g.get("broker_prev_close") is not None:
        # owner 10 Dec ("Gift Niftycha data ha Vision kade gela pahije"): no snapshot at the previous NIFTY close - the raw
        # quote and its change against GIFT's own broker previous close still reach the read (no implied open)
        return (f"GIFT Nifty: last {_n(g['last'])} at {g.get('quote_at') or NOT_GIVEN}; no snapshot at the previous NIFTY close "
                f"({g.get('note') or NOT_GIVEN}); change against GIFT's own broker previous close {_n(g['broker_prev_close'])}: "
                f"{_n(g.get('change_points'))} points ({_n(g.get('change_pct'))} %); previous NIFTY close "
                f"{_n(g.get('prev_close'))}; no implied open.")
    if g.get("last") is None or g.get("at_prev_close") is None:
        return "GIFT Nifty: GIFT not available" + (f" ({g['note']})" if g.get("note") else "") + "."
    return (f"GIFT Nifty: last {_n(g['last'])} at {g.get('quote_at') or NOT_GIVEN}; at the previous NIFTY close "
            f"{_n(g['at_prev_close'])} (snapshot {g.get('snapshot_at') or NOT_GIVEN}); implied gap {_n(g.get('gap_points'))} "
            f"points ({_n(g.get('gap_pct'))} %); previous NIFTY close {_n(g.get('prev_close'))}; implied open "
            f"{_n(g.get('implied_open'))}.")


def break_text(event: dict | None) -> str:
    """Addendum 3: the break that started this FULL read (found by code on a closed 15m bar or the open)."""
    e = event or {}
    out = ("Break event: " + str(e.get("text") or "not given") +
           ". Re-mark the zones and lines from the new structure: the broken item is gone; update the plan if the count "
           "changed.")
    sc = e.get("scenario") if isinstance(e.get("scenario"), dict) else None
    if sc:   # order AMW-SCN S4: the code's instant switch; start from the stored scenario set (plan_prev) and the event
        now = f"scenario {sc['active']} is active now" if sc.get("active") else "no scenario is left"
        out += (f" Scenario switch by the code: scenario {sc.get('broken') or '?'} broken at {sc.get('price')}"
                f" ({sc.get('why') or 'its condition was met'}); {now}. Start from the stored scenario set in the previous "
                "plan and this event: confirm or replace the active scenario, update the count, and return a fresh scenario "
                "set A / B / C.")
    return out


def event_text(event: dict | None) -> str:
    """Addendum 7: the event the code found for this CHECK (a 5m candle pattern inside the REZ / plan area, or a false break)."""
    return "Event found by the code: " + str((event or {}).get("text") or "not given") + "."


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
    """Order 16: each trade graded by its option P&L under the owner's exit settings (WIN / LOSS / OPEN); the chart
    result (first projection or invalidation first) as a separate column."""
    graded = [i for i in (items or []) if i.get("outcome")][-TRACK_LAST:]
    if not graded:
        return "Track record: none yet."
    lines = [f"Track record (last {len(graded)}, oldest first): {counts_line(graded)}"]
    for i in graded:
        pnl = i.get("option_pnl")
        lines.append(f"- {i['outcome']}: {_plan_brief(i)}" + (f" | option P&L {_n(pnl)}" if pnl is not None else "")
                     + (f" | exit: {i['exit_reason']}" if i.get("exit_reason") else "")
                     + f" | chart result {i.get('chart_result') or 'not graded'}")
    return "\n".join(lines)


def counts_line(items: list[dict] | None) -> str:
    """'<w> W / <l> L / <o> open' over the last 20 graded items (order 16: option P&L under the owner's exits)."""
    g = [i for i in (items or []) if i.get("outcome") in ("WIN", "LOSS", "OPEN")][-TRACK_LAST:]
    w, lo, op = (sum(i["outcome"] == k for i in g) for k in ("WIN", "LOSS", "OPEN"))
    return f"{w} W / {lo} L / {op} open"


# Vision live (prompt v1.7, section 0b): the mode and its inputs, as data blocks
MODES = ("FULL", "REVISE", "CHECK", "LOCAL")      # addendum 7: LOCAL after a confirmed break
PLAN_STATUS = ("APPROVED", "NOT_REVIEWED")
HISTORY_LAST = 20


REVIEW_MODES = ("REVIEW", "FIX")                 # prompt v2.9 (0b): run by the code after an analyst read


def mode_text(mode: str) -> str:
    return f"Mode: {mode}."


def answer_text(analyst_mode: str, answer: dict) -> str:
    """Prompt v2.9 (0b) REVIEW: the analyst's JSON answer only (never its reasoning), with the mode it answered."""
    body = json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
    return f"Analyst mode: {analyst_mode}. The analyst's JSON answer under review (you did not make it):\n{body}"


def findings_text(review: dict) -> str:
    """Prompt v2.9 (0b) FIX: the reviewer's findings (and its recomputed numbers) for the analyst's own answer."""
    body = json.dumps({"findings": review.get("findings") or [], "recomputed": review.get("recomputed") or []},
                      ensure_ascii=False, separators=(",", ":"))
    return f"Reviewer's findings on your answer:\n{body}"


def plan_text(mode: str, plan: dict, status: str | None = None) -> str:
    """The last FULL / REVISE answer (REVISE: "your last reading"; CHECK: "the current plan" with its status)."""
    body = json.dumps(plan, ensure_ascii=False, separators=(",", ":"))
    if mode == "CHECK":
        word = str(status or "NOT_REVIEWED").upper().replace("_", " ")
        return f"Current plan (status {word}), your last FULL / REVISE answer as JSON:\n{body}"
    if mode == "LOCAL":
        word = str(status or "NOT_REVIEWED").upper().replace("_", " ")
        return (f"Current plan (status {word}), your last answer as JSON - its daily and 1h reading is the context "
                f"(do not recount them; no 1D / 1h charts are given):\n{body}")
    if mode == "BREAK":
        return f"The stored plan before this break (its scenario set), your last answer as JSON:\n{body}"
    return f"Your last reading (the FULL / REVISE answer the owner corrects), as JSON:\n{body}"


def correction_text(correction: dict | None) -> str:
    c = correction or {}
    text = str(c.get("text") or "").strip()
    image = "attached below as \"Owner chart\"" if c.get("image") else NOT_GIVEN
    return f"Owner correction (his words): {text or NOT_GIVEN}\nOwner chart: {image}."


EXAMPLE_NOTE = "owner chart example - a reference, never a rule"


def history_text(history: list[dict] | None, images: bool = True) -> str:
    """Addendum 6: a correction that came with a chart is marked as the owner's chart example (a reference, never a rule);
    with `images` (FULL / REVISE, owner VL-Q25) the newest of those charts are attached above as "Owner chart example n"."""
    items = [h for h in (history or []) if isinstance(h, dict) and str(h.get("text") or "").strip()][-HISTORY_LAST:]
    if not items:
        return "Owner corrections history: none yet."
    rows, n = [], 0
    for h in items:
        tag = ""
        if h.get("chart") or h.get("image"):
            tag = f" [{EXAMPLE_NOTE}"
            if h.get("image") and images:
                n += 1
                tag += f"; image \"Owner chart example {n}\" above"
            tag += "]"
        rows.append(f"- {h.get('at') or '-'}: {' '.join(str(h['text']).split())}{tag}")
    head = (f"Owner corrections history (last {len(items)}, oldest first; his chart examples are references, "
            "never rules):")
    return "\n".join([head, *rows])


EXAMPLES_MODES = ("FULL", "REVISE")       # owner VL-Q25: never with CHECK reads


def history_images(history: list[dict] | None) -> list[dict]:
    """The history items that carry a chart image, in the order history_text numbers them."""
    items = [h for h in (history or []) if isinstance(h, dict) and str(h.get("text") or "").strip()][-HISTORY_LAST:]
    return [h for h in items if h.get("image")]


def typical_move_text(typical_move) -> str:
    return f"Typical move (points): {NOT_GIVEN if typical_move in (None, '') else typical_move}."
