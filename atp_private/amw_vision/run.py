"""One vision read: frames -> charts + tables -> model (cached prefix, one schema retry) -> mechanical parse -> drawing.
The caller passes the anthropic client, the candles and the settings, and decides whether to send (Telegram is OFF until
the owner's APPROVED). The coded engine is untouched and keeps running on its own."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import draw, files, frames, inputs, output, request, verify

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
    model: str = MODEL
    effort: str = "high"
    max_tokens: int = 128000                                 # model output limit; 64000 cut one read (V6)
    prompt: str = files.PROMPT                                # order 16: system_ew_v1.5.md
    rsi_period: int | None = 14                               # owner (5 Dec): standard RSI 14; None = not checked


def cost_usd(model: str, u: dict) -> float:
    pin, pout, pcr = next((v for k, v in PRICES.items() if k in str(model).lower()), (5.0, 25.0, 0.50))
    return (u["input_tokens"] * pin + u["cache_write"] * pin * 1.25 + u["cache_read"] * pcr
            + u["output_tokens"] * pout) / 1e6


def _add(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in set(a) | set(b)}


def _frames(candles, as_of, s: Settings, close_at, log: list) -> dict[str, frames.Frame]:
    shown: dict[str, frames.Frame] = {}
    for tf in sorted({frames.norm_tf(t) for t in s.timeframes} - {None}, key=lambda t: -frames.TF_MINUTES[t]):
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
            inputs.track_text(data.get("track"))]


def check_calcs(obj: dict, chain: dict | None, trades: list[dict] | None = None) -> dict[int, list[str]]:
    """Calc mismatch lines per plan: the read instrument's option, then each trade instrument's (order 16), each with its
    own lot size; a trade instrument's lines are prefixed with its name."""
    lot = (chain or {}).get("lot_size")
    lots_of = {str(t.get("instrument", "")).upper(): (t.get("chain") or {}).get("lot_size") for t in trades or []}
    out = {}
    for i, p in enumerate((obj.get("q") or {}).get("plans") or []):
        lines = verify.mismatches(p.get("option") or {}, lot_size=lot)
        for name, o in (p.get("options") or {}).items() if isinstance(p.get("options"), dict) else ():
            lines += [f"{str(name).upper()} {x}" for x in verify.mismatches(o or {}, lot_size=lots_of.get(str(name).upper()))]
        if lines:
            out[i] = lines
    return out


def redraw(instrument: str, candles: dict[str, list[dict]], as_of, obj: dict, *, settings: Settings | None = None,
           close_at: datetime | None = None) -> list[tuple[str, bytes]]:
    """Draw a saved answer again on the same frames (no model call): [(tf, png)]."""
    s = settings or Settings()
    shown = _frames(candles, as_of, s, close_at, [])
    elements, _ = output.mechanical(obj, shown)
    return [(tf, draw.annotated_png(shown[tf], instrument, elements[tf], obj)) for tf in shown]


def read(instrument: str, candles: dict[str, list[dict]], as_of, *, client, settings: Settings | None = None,
         vision_dir=None, close_at: datetime | None = None, budget_ok=None, on_usage=None,
         data: dict | None = None) -> dict:
    """Returns {"ok", "status", "note", "json", "charts": [(tf, png)], "clean": [(tf, png)], "log", "usage", "cost_usd",
    "seconds", "calls", "prompt_version", "mismatch"}. `data` (order 15, from the caller; data only): {"chain", "settings",
    "horizon", "track", "trades", "read_last"} - see inputs.py. "mismatch" = {plan index: [calc mismatch lines]}. On failure "ok" is False and "note" is the one-line text for the owner."""
    s = settings or Settings()
    res: dict = {"ok": False, "status": None, "note": None, "json": None, "charts": [], "clean": [], "log": [],
                 "usage": {}, "cost_usd": 0.0, "seconds": 0.0, "calls": 0, "prompt_version": None, "model": s.model, "mismatch": {}}
    if str(instrument).upper() not in {i.upper() for i in s.instruments}:
        res["note"] = f"AMW vision {instrument}: not in the vision list, no read."
        return res
    try:
        vf = files.load(vision_dir, s.prompt)
    except files.Unavailable as e:
        res["note"] = f"AMW vision {instrument}: not available ({e})."
        return res
    res["prompt_version"] = vf.version
    shown = _frames(candles, as_of, s, close_at, res["log"])
    if not shown:
        res["note"] = f"AMW vision {instrument}: no candles."
        return res
    res["clean"] = [(tf, frames.clean_png(f, instrument)) for tf, f in shown.items()]
    tables = [frames.table(f, instrument) for f in shown.values()]
    content = request.content(vf, instrument, res["clean"], tables, trading_tf=s.trading_tf, rsi_period=s.rsi_period,
                              inputs=input_blocks(instrument, data))
    req = request.build(vf, content, model=s.model, effort=s.effort, max_tokens=s.max_tokens)
    if budget_ok is not None and not budget_ok(s.model):
        res["note"] = f"AMW vision {instrument}: vision budget reached, no read."
        return res
    obj, error, msg = None, None, None
    for attempt in (0, 1):
        try:
            msg, secs = request.call(client, req if attempt == 0 else request.retry_request(req, msg, error))
        except Exception as e:  # noqa: BLE001 - any API / network failure is one line to the owner
            res["note"] = f"AMW vision {instrument}: model call failed ({type(e).__name__})."
            return res
        u = request.usage_of(msg)
        res["calls"] += 1
        res["seconds"] += secs
        res["usage"] = _add(res["usage"], u)
        c = cost_usd(getattr(msg, "model", s.model), u)
        res["cost_usd"] += c
        if on_usage is not None:
            on_usage(s.model, u, c)
        if msg.stop_reason == "refusal":
            res["note"] = f"AMW vision {instrument}: the model declined the read."
            return res
        if msg.stop_reason == "max_tokens":
            error = "the output was cut at the token limit; return a shorter JSON"
        else:
            obj, error = request.parse_json(request.text_of(msg))
            if error is None:
                errs = output.check(obj)
                error = "; ".join(errs) if errs else None
        if error is None:
            break
        res["log"].append(f"attempt {attempt + 1}: {error}")
        obj = None
    if obj is None:
        res["note"] = f"AMW vision {instrument}: the model output could not be read twice."
        return res
    elements, log = output.mechanical(obj, shown)
    res["log"].extend(log)
    res["json"] = obj
    res["status"] = obj["status"]
    res["mismatch"] = check_calcs(obj, (data or {}).get("chain"), (data or {}).get("trades"))
    res["charts"] = [(tf, draw.annotated_png(shown[tf], instrument, elements[tf], obj)) for tf in shown]
    res["ok"] = True
    return res
