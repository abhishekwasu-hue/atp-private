"""One vision read: frames -> charts + tables -> model (cached prefix, one schema retry) -> mechanical parse -> drawing.
The caller passes the anthropic client, the candles and the settings, and decides whether to send (Telegram is OFF until
the owner's APPROVED). The coded engine is untouched and keeps running on its own."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import draw, files, frames, inputs, keep, output, relevance, request, verify
from . import live as live_mod

# owner: Opus for the vision read, after reviewing both models (Sonnet tried for cost)
MODEL = "claude-opus-5-5"
PRICES = {"opus": (4.0, 20.0, 0.20), "sonnet": (2.0, 10.0, 0.10), "haiku": (0.10, 0.50, 0.01), "fable": (8.0, 40.0, 0.20)}


@dataclass
class Settings:
    timeframes: tuple[str, ...] = ("1d", "1h", "15m", "5m")    # AMW A1 INTRADAY profile + 1D context, highest first
    trading_tf: str = "5m"                                    # the profile's execution timeframe
    bars: dict = field(default_factory=lambda: {"1d": 250})
    default_bars: int = 300
    instruments: tuple[str, ...] = ("NIFTY",)                # owner: read NIFTY only (lower cost)
    model: str = MODEL                                        # Opus for every mode (owner)
    effort_full: str = "high"                                 # vision live: effort per mode (CHECK = owner setting)
    effort_revise: str = "high"
    effort_check: str = "medium"
    effort_local: str = "medium"                              # addendum 7: the LOCAL read after a confirmed break
    max_tokens: int = 128000                                 # model output limit; 64000 cut one read (V6)
    prompt: str = files.PROMPT                                # owner 10 Dec: system_ew_v2.6.md
    image_bars: dict = field(default_factory=lambda: {"1d": 120})   # fix 1 (3): the drawn daily chart shows its last 120 bars
    lead_bars: int = 6                                        # fix 1 (3): intraday charts start this many bars before the earliest label
    margin_pct: float = 8.0                                   # fix 1 (2): empty space right of the last bar, % of the shown bars
    zoom_tfs: tuple[str, ...] = ("5m",)                      # addendum 6: these images start at the plan area / REZ base
    rsi_period: int | None = 14                               # owner (5 Dec): standard RSI 14; None = not checked
    check_timeframes: tuple[str, ...] = ("15m", "5m")         # CHECK reads the 15m and 5m charts only
    review: bool = False                                      # prompt v2.9 (0b, owner 11 Dec): ATP's live reads turn it on
    effort_review: str | None = None                          # None = the analyst mode's own effort
    effort_review_check: str = "low"                          # owner: a TRADE_NOW CHECK is reviewed at low effort

    def effort_for(self, mode: str) -> str:
        return {"REVISE": self.effort_revise, "CHECK": self.effort_check, "LOCAL": self.effort_local}.get(mode, self.effort_full)

    def review_effort(self, mode: str) -> str:
        return self.effort_review_check if mode == "CHECK" else (self.effort_review or self.effort_for(mode))


REVIEWED = ("FULL", "REVISE", "LOCAL")                      # owner 11 Dec: always; CHECK only when TRADE_NOW


def needs_review(mode: str, obj: dict | None) -> bool:
    """Owner order (prompt v2.9 0b): FULL, REVISE, LOCAL always; a CHECK only when its decision is TRADE_NOW."""
    if mode in REVIEWED:
        return True
    return mode == "CHECK" and ((obj or {}).get("decision") or {}).get("action") == "TRADE_NOW"


def cost_usd(model: str, u: dict) -> float:
    pin, pout, pcr = next((v for k, v in PRICES.items() if k in str(model).lower()), (5.0, 25.0, 0.50))
    return (u["input_tokens"] * pin + u["cache_write"] * pin * 1.25 + u["cache_read"] * pcr
            + u["output_tokens"] * pout) / 1e6


def _add(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in set(a) | set(b)}


def call_reason(e: Exception) -> str:
    """The provider's own one-line reason for a failed call (e.g. an API 400's error message), for the owner's log only;
    the card / Telegram note keeps just the error type."""
    body = getattr(e, "body", None)
    err = body.get("error") if isinstance(body, dict) else None
    text = err.get("message") if isinstance(err, dict) else None
    text = text or getattr(e, "message", None) or str(e)
    code = getattr(e, "status_code", None)
    out = f"{type(e).__name__}{f' {code}' if code else ''}: {' '.join(str(text).split())}"
    return out[:300]


def _ask(client, req: dict, validate, acc: dict, model: str, on_usage, log: list, tag: str):
    """One model answer with one schema retry (the same rule as the analyst read). Adds usage / cost / time / calls to
    `acc`. Returns (obj, msg, req_used, note): obj None with a one-line note when the call failed, was declined or could
    not be read twice."""
    obj, error, msg, used = None, None, None, req
    for attempt in (0, 1):
        used = req if attempt == 0 else request.retry_request(req, msg, error)
        try:
            msg, secs = request.call(client, used)
        except Exception as e:  # noqa: BLE001 - any API / network failure is one line
            log.append(f"{tag + ' ' if tag else ''}attempt {attempt + 1}: model call failed: {call_reason(e)}")
            return None, msg, used, f"model call failed ({type(e).__name__})"
        u = request.usage_of(msg)
        acc["calls"] += 1
        acc["seconds"] += secs
        acc["usage"] = _add(acc["usage"], u)
        c = cost_usd(getattr(msg, "model", model), u)
        acc["cost_usd"] += c
        if on_usage is not None:
            on_usage(model, u, c)
        if msg.stop_reason == "refusal":
            return None, msg, used, "the model declined the read"
        if msg.stop_reason == "max_tokens":
            error = "the output was cut at the token limit; return a shorter JSON"
        else:
            obj, error = request.parse_json(request.text_of(msg))
            if error is None:
                errs = validate(obj)
                error = "; ".join(errs) if errs else None
        if error is None:
            return obj, msg, used, None
        log.append(f"{tag + ' ' if tag else ''}attempt {attempt + 1}: {error}")
        obj = None
    return None, msg, used, "the model output could not be read twice"


def _frames(candles, as_of, s: Settings, close_at, log: list, timeframes=None) -> dict[str, frames.Frame]:
    shown: dict[str, frames.Frame] = {}
    tfs = s.timeframes if timeframes is None else timeframes
    for tf in sorted({frames.norm_tf(t) for t in tfs} - {None}, key=lambda t: -frames.TF_MINUTES[t]):
        src = candles.get(tf) or []
        f = frames.build(tf, src, as_of, int(s.bars.get(tf, s.default_bars)), rsi_period=s.rsi_period, close_at=close_at)
        if f.bars:
            shown[tf] = f
        else:
            log.append(f"{tf}: no bars, not shown")
    return shown


def input_blocks(instrument: str, data: dict | None) -> list[str] | None:
    """The order 15 data blocks, or None when the caller gives no data (order 14 runs)."""
    if data is None:
        return None
    read_last = data.get("read_last") if data.get("read_last") is not None else (data.get("chain") or {}).get("underlying_ltp")
    return [inputs.chain_text(instrument, data.get("chain")),
            *inputs.trades_text(instrument, read_last, data.get("trades")),
            inputs.settings_text(data.get("settings")), inputs.horizon_text(data.get("horizon")),
            inputs.track_text(data.get("track")),
            *([inputs.gift_text(data.get("gift"))] if "gift" in data else [])]       # addendum 4: the 08:00 read


def check_calcs(obj: dict, chain: dict | None, trades: list[dict] | None = None) -> dict[int, list[str]]:
    """Method mismatch (owner rule: hedged net credit) and calc mismatch lines per plan: the read instrument's option, then each trade instrument's (order 16), each with its
    own lot size; a trade instrument's lines are prefixed with its name."""
    lot = (chain or {}).get("lot_size")
    lots_of = {str(t.get("instrument", "")).upper(): (t.get("chain") or {}).get("lot_size") for t in trades or []}
    out = {}
    for i, p in enumerate((obj.get("q") or {}).get("plans") or []):
        o0 = p.get("option") if isinstance(p.get("option"), dict) else {}
        lines = output.method_mismatch(o0)                                       # owner rule v1.9: hedged net credit
        lines += verify.mismatches(o0, lot_size=lot) if o0.get("legs") else []    # no legs (no chain): nothing to check
        for name, o in (p.get("options") or {}).items() if isinstance(p.get("options"), dict) else ():
            if isinstance(o, dict) and o.get("legs"):
                lines += [f"{str(name).upper()} {x}" for x in output.method_mismatch(o)]
                lines += [f"{str(name).upper()} {x}" for x in verify.mismatches(o, lot_size=lots_of.get(str(name).upper()))]
        if lines:
            out[i] = lines
    return out


def chain_given(data: dict | None) -> bool:
    """True when the caller gave an option chain with rows (the same test inputs.chain_text uses)."""
    c = (data or {}).get("chain")
    return bool(isinstance(c, dict) and c.get("rows"))


def mode_blocks(instrument: str, mode: str, *, data: dict | None, plan: dict | None, plan_status: str | None,
                correction: dict | None, history: list[dict] | None, typical_move, break_event: dict | None = None) -> list[dict]:
    """Vision live (prompt v1.7 section 0b): the content blocks that name the mode and carry its inputs (data only)."""
    out = [{"type": "text", "text": inputs.mode_text(mode)}]
    if break_event:                                           # addendum 3: the break that started this read
        out.append({"type": "text", "text": inputs.event_text(break_event) if mode == "CHECK" else inputs.break_text(break_event)})
    if data is None:                                          # no data: say plainly that no chain was given
        out.append({"type": "text", "text": inputs.chain_text(instrument, None)})
    if mode in ("REVISE", "CHECK", "LOCAL"):
        out.append({"type": "text", "text": inputs.plan_text(mode, plan or {}, plan_status)})
    elif plan and (break_event or {}).get("scenario"):        # order AMW-SCN S4: the break FULL starts from the stored set
        out.append({"type": "text", "text": inputs.plan_text("BREAK", plan, plan_status)})
    if mode == "REVISE":
        c = correction or {}
        out.append({"type": "text", "text": inputs.correction_text(c)})
        if c.get("image"):
            out.append({"type": "text", "text": "Owner chart"})
            out.append(request.image(c["image"], c.get("media_type") or "image/jpeg"))
    out.append({"type": "text", "text": inputs.history_text(history, images=mode in inputs.EXAMPLES_MODES)})
    out.append({"type": "text", "text": inputs.typical_move_text(typical_move)})
    return out


def in_range(obj: dict, shown: dict, elements: dict, owner: dict | None, log: list[str],
             implied_open: float | None = None) -> tuple[dict, dict | None]:
    """Addendum 2-3: the elements inside the relevance range (the owner's multiplier and %), and the range itself.
    Addendum 4: with GIFT Nifty's implied open the range covers both the last close and the implied open."""
    last = relevance._f((obj.get("last") or {}).get("price"))
    rng = relevance.band(shown, last, multiplier=relevance.setting(owner, "relevance_multiplier", relevance.DEFAULT_MULTIPLIER),
                         pct=relevance.setting(owner, "relevance_pct", relevance.DEFAULT_PCT), implied_open=implied_open)
    kept = relevance.keep(elements, shown, rng, log)
    if implied_open is not None:                              # addendum 4: one "Exp. open ~<price>" tag right of the last bar
        kept = {tf: {**el, "expected_open": implied_open} for tf, el in kept.items()}
    return kept, rng


def review_and_fix(client, obj: dict, analyst_msg, analyst_req: dict, rv_req: dict, *, mode: str, chain: bool, s: Settings,
                   on_usage=None, log: list | None = None) -> tuple[dict, dict]:
    """Prompt v2.9 (0b, owner 11 Dec): REVIEW the analyst's answer in a separate call; PASS -> the answer as it is; FIX -> one
    FIX answer (the analyst's own conversation + the findings), no second review. A review or FIX that fails never stops the
    read: the analyst's answer goes out with the review line saying so, and `entry_ok` stays False (the auto entry waits for
    a review: PASS, or the FIX answer still TRADE_NOW). Returns (final answer, review) with review = {"verdict", "findings",
    "recomputed", "response", "fixed", "kept", "line", "note", "entry_ok", "analyst" (the analyst's answer when FIX replaced
    it), "calls", "seconds", "cost_usd", "usage", "review_seconds", "fix_seconds"}."""
    log = log if log is not None else []
    rv = {"verdict": None, "findings": [], "recomputed": [], "response": [], "fixed": 0, "kept": 0, "line": None,
          "note": None, "entry_ok": False, "analyst": None, "calls": 0, "seconds": 0.0, "cost_usd": 0.0, "usage": {},
          "review_seconds": 0.0, "fix_seconds": 0.0}
    got, _, _, note = _ask(client, rv_req, output.check_review, rv, s.model, on_usage, log, "review")
    rv["review_seconds"] = rv["seconds"]
    if got is None:
        rv["note"] = f"not done - {note}"
        rv["line"] = output.review_line(None, note=rv["note"])
        return obj, rv
    rv["verdict"], rv["findings"] = got["verdict"], [f for f in got.get("findings") or [] if isinstance(f, dict)]
    rv["recomputed"] = [x for x in got.get("recomputed") or [] if isinstance(x, dict)]
    if rv["verdict"] == "PASS":
        rv["line"], rv["entry_ok"] = output.review_line("PASS"), True
        return obj, rv
    fix_req = {**analyst_req, "messages": list(analyst_req["messages"]) + [
        {"role": "assistant", "content": analyst_msg.content},
        {"role": "user", "content": [{"type": "text", "text": inputs.mode_text("FIX")},
                                     {"type": "text", "text": inputs.findings_text(got)}]}]}
    before = rv["seconds"]
    fixed, _, _, note = _ask(client, fix_req, lambda o: output.check_fix(o, mode=mode, chain=chain), rv, s.model, on_usage,
                             log, "fix")
    rv["fix_seconds"] = rv["seconds"] - before
    if fixed is None:
        rv["note"] = f"{len(rv['findings'])} found, FIX failed ({note}) - analyst answer sent"
        rv["line"] = output.review_line("FIX", note=rv["note"])
        return obj, rv
    rv["response"] = [x for x in fixed.get("review_response") or [] if isinstance(x, dict)]
    rv["fixed"], rv["kept"] = output.review_counts(fixed, rv["findings"])
    rv["line"] = output.review_line("FIX", rv["fixed"], rv["kept"])
    rv["analyst"] = obj
    rv["entry_ok"] = mode != "CHECK" or ((fixed.get("decision") or {}).get("action") == "TRADE_NOW")
    return fixed, rv


def redraw(instrument: str, candles: dict[str, list[dict]], as_of, obj: dict, *, settings: Settings | None = None,
           close_at: datetime | None = None, owner: dict | None = None) -> list[tuple[str, bytes]]:
    """Draw a saved answer again on the same frames (no model call): [(tf, png)]. `owner`: the owner's settings."""
    s = settings or Settings()
    shown = _frames(candles, as_of, s, close_at, [])
    elements, _ = output.mechanical(obj, shown)
    elements, _ = in_range(obj, shown, elements, owner, [])
    return [(tf, draw.annotated_png(shown[tf], instrument, elements[tf], obj, view=draw.View.of(s))) for tf in shown]


def read(instrument: str, candles: dict[str, list[dict]], as_of, *, client, settings: Settings | None = None,
         vision_dir=None, close_at: datetime | None = None, budget_ok=None, on_usage=None,
         data: dict | None = None, mode: str = "FULL", plan: dict | None = None, correction: dict | None = None,
         history: list[dict] | None = None, typical_move=None, plan_status: str | None = None,
         break_event: dict | None = None, effort: str | None = None, previous_layer: dict | None = None,
         review: bool | None = None) -> dict:
    """Returns {"ok", "status", "note", "json", "charts": [(tf, png)], "clean": [(tf, png)], "log", "usage", "cost_usd",
    "seconds", "calls", "prompt_version", "mismatch", "mode", "instrument"}. `data` (order 15, from the caller; data only):
    {"chain", "settings", "horizon", "track", "trades", "read_last"} - see inputs.py. "mismatch" = {plan index: [calc
    mismatch lines]}. On failure "ok" is False and "note" is the one-line text for the owner.
    Vision live modes (prompt v1.7): FULL (all timeframes; no chain needed), REVISE (FULL + `plan` = the last FULL / REVISE
    json + `correction` {"text", "image", "media_type"}; output = a complete FULL answer), CHECK (15m + 5m only + `plan` +
    plan status "APPROVED" | "NOT_REVIEWED" from `plan_status`, else plan["status"] / data["plan_status"], else
    NOT_REVIEWED). `history`: [{"at", "text"}] newest last (last 20 used); `typical_move`: e.g. "100-200".
    Addendum 7 (prompt v2.4): LOCAL (15m + 5m only + `plan` = the current plan, its daily and 1h reading given as text;
    output = a complete answer for the 15m / 5m degree, or "FULL read needed" - see live.full_needed); a CHECK may carry the
    code's candle-pattern event in `break_event` ({"text", ...}, shown as "Event: ...").
    Addenda 2-3 (prompt v2.1): `break_event` {"text", ...} = the break that started this FULL read; `effort` overrides the
    mode's effort (break reads: the owner's break effort). The result adds "relevance" (the range) and "watch" (the drawn
    zones' distal lines and lines for ATP's break watcher).
    Owner 10 Dec (LOCAL keeps the plan): `previous_layer` = ATP's stored chart layer of the current plan; a LOCAL read keeps
    its 15m / 5m items (keep.py) except the ids the answer lists in "remove"; the result adds "changes" (the answer's
    lines) and "removed" (the ids taken out).
    Prompt v2.9 (0b, owner 11 Dec): with `review` (default Settings.review; ATP's live reads turn it on) a FULL / REVISE /
    LOCAL answer and a TRADE_NOW CHECK answer go to a separate REVIEW call (the JSON answer only, the same charts / tables /
    chain, the same cached prefix); FIX -> one FIX answer from the analyst's own conversation; the result is the final answer
    (mechanical checks run on it). The result adds "review" (see review_and_fix) and "read_cost_usd" / "read_seconds" (the
    analyst read alone); "cost_usd" / "seconds" / "calls" are the totals. The final json carries "review" {line, verdict,
    findings, recomputed, response} for the card and [Details]."""
    s = settings or Settings()
    mode = str(mode or "FULL").upper()
    res: dict = {"ok": False, "status": None, "note": None, "json": None, "charts": [], "clean": [], "log": [],
                 "usage": {}, "cost_usd": 0.0, "seconds": 0.0, "calls": 0, "prompt_version": None, "model": s.model,
                 "mismatch": {}, "mode": mode, "instrument": str(instrument).upper(), "relevance": None, "watch": None}
    if mode not in inputs.MODES:
        res["note"] = f"AMW vision {instrument}: unknown read mode {mode}, no read."
        return res
    if mode in ("REVISE", "CHECK", "LOCAL"):
        if isinstance(plan, dict) and isinstance(plan.get("json"), dict):      # a stored plan row {json, status, ...}
            plan_status = plan_status or plan.get("status")
            plan = plan["json"]
        if not isinstance(plan, dict) or not plan:
            res["note"] = f"AMW vision {instrument}: no plan for the {mode} read, no read."
            return res
        plan_status = str(plan_status or (data or {}).get("plan_status") or "NOT_REVIEWED").upper()
    if str(instrument).upper() not in {i.upper() for i in s.instruments}:
        res["note"] = f"AMW vision {instrument}: not in the vision list, no read."
        return res
    try:
        vf = files.load(vision_dir, s.prompt)
    except files.Unavailable as e:
        res["note"] = f"AMW vision {instrument}: not available ({e})."
        return res
    res["prompt_version"] = vf.version
    shown = _frames(candles, as_of, s, close_at, res["log"], s.check_timeframes if mode in ("CHECK", "LOCAL") else None)
    if not shown:
        res["note"] = f"AMW vision {instrument}: no candles."
        return res
    kept = keep.earlier(previous_layer, shown) if mode == "LOCAL" and isinstance(previous_layer, dict) else {}
    res["clean"] = [(tf, frames.clean_png(f, instrument)) for tf, f in shown.items()]
    tables = [frames.table(f, instrument) for f in shown.values()]
    ctx = mode_blocks(instrument, mode, data=data, plan=plan, plan_status=plan_status, correction=correction,
                      history=history, typical_move=typical_move, break_event=break_event) \
        + ([{"type": "text", "text": keep.earlier_text(kept)}] if mode == "LOCAL" and previous_layer is not None else [])
    content = request.content(vf, instrument, res["clean"], tables, trading_tf=s.trading_tf, rsi_period=s.rsi_period,
                              inputs=input_blocks(instrument, data), extra=ctx,
                              examples=inputs.history_images(history) if mode in inputs.EXAMPLES_MODES else None)
    req = request.build(vf, content, model=s.model, effort=effort or s.effort_for(mode), max_tokens=s.max_tokens)
    chain = chain_given(data)
    if budget_ok is not None and not budget_ok(s.model):
        res["note"] = f"AMW vision {instrument}: vision budget reached, no read."
        return res
    def validate(o):
        return output.check_check(o, chain=chain) if mode == "CHECK" else output.check(o, chain=chain)
    obj, msg, used, note = _ask(client, req, validate, res, s.model, on_usage, res["log"], "")
    if obj is None:
        res["note"] = f"AMW vision {instrument}: {note}."
        return res
    res["read_cost_usd"], res["read_seconds"] = res["cost_usd"], res["seconds"]
    if (s.review if review is None else review) and needs_review(mode, obj):   # prompt v2.9 (0b, owner 11 Dec)
        extra = [{"type": "text", "text": inputs.mode_text("REVIEW")}, *ctx[1:],
                 {"type": "text", "text": inputs.answer_text(mode, obj)}]
        rv_content = request.content(vf, instrument, res["clean"], tables, trading_tf=s.trading_tf, rsi_period=s.rsi_period,
                                     inputs=input_blocks(instrument, data), extra=extra,
                                     examples=inputs.history_images(history) if mode in inputs.EXAMPLES_MODES else None)
        rv_req = request.build(vf, rv_content, model=s.model, effort=s.review_effort(mode), max_tokens=s.max_tokens)
        obj, res["review"] = review_and_fix(client, obj, msg, used, rv_req, mode=mode, chain=chain, s=s, on_usage=on_usage,
                                            log=res["log"])
        for k in ("calls", "seconds", "cost_usd"):
            res[k] += res["review"][k]
        res["usage"] = _add(res["usage"], res["review"]["usage"])
        obj = {**obj, "review": {k: res["review"][k] for k in ("line", "verdict", "findings", "recomputed", "response")}}
    elements, log = output.mechanical(obj, shown)
    res["log"].extend(log)
    if mode == "LOCAL" and previous_layer is not None:          # owner 10 Dec: the earlier marking stays, only changes
        elements, res["removed"] = keep.merged(kept, elements, obj.get("remove"))
        res["changes"] = [str(x) for x in obj.get("changes") or [] if str(x).strip()][:12]
    elements, res["relevance"] = in_range(obj, shown, elements, (data or {}).get("settings"), res["log"],
                                          relevance._f(((data or {}).get("gift") or {}).get("implied_open")))
    res["watch"] = relevance.watch_items(elements, shown)
    res["layer"] = live_mod.layer_of(shown, elements)            # ATP's chart layer: what the Telegram charts draw
    res["json"] = obj
    res["status"] = obj["status"]
    res["mismatch"] = check_calcs(obj, (data or {}).get("chain"), (data or {}).get("trades"))
    res["charts"] = [(tf, draw.annotated_png(shown[tf], instrument, elements[tf], obj, view=draw.View.of(s))) for tf in shown]
    res["ok"] = True
    return res
