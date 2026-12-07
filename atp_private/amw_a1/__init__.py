"""atp_private.amw_a1 - AMW-BOT A1/A2 (owner 2 Dec, "Ha plugin as a trading bot, atp mdhe ghyaycha ahe"): the AMW A1
chart-analysis plugin (plugins/amw-a1-chart-analysis, run IN PLACE - one source; the Claude Code / Claude App plugin keeps
working unchanged) behind ATP's public provider interface (backend/app/engine_provider/contract.py, interface 1).

Bridge (OPEN_QUESTIONS AMW-BOT-Q6, default): a child process per read (`_child.py`, JSON in / out). The plugin's flat module
names (market, signals, overlay, technical, waves, ...) live only in that process, so they can never meet ATP's own modules.

read(request): ATP's frames -> the plugin's OHLC rows (t = the bar's CLOSE time in epoch seconds, as the plugin's replay keys
them), as_of = request.as_of; the child does what the plugin's walk-forward replay does at one cutoff (analyze -> discover ->
analyze with the frozen setup). A Signal only when the status is SETUP_CONFIRMED on the read bar (signal_at == as_of). No
look-ahead: only bars ending at or before as_of are handed in. The engine keeps reporting a confirmed setup on later bars; the
Signal is its confirming bar only (the retest's close, the bar the replay records), so one setup gives one signal. Settings come only from request.settings (the user's own):
profile, rsi_period (None = the indicator is not evaluated, as the replay), zone options, no_target_reward_risk.
Nothing here places, blocks or changes an order.

AMW-BOT A3: `drawables` (ATP's optional EngineResult.drawables) are the plugin's own chart items for the same read, built by its
own builders in the child (ew_overlay.items, auto_chart.build_items, channels with light_from from ew_engine.channels) and
mapped to ATP's concept keys in `drawables.py`. They use only the closed bars handed in (nothing after as_of).
"""
import json
import os
import subprocess
import sys
from datetime import UTC, datetime

NAME = "amw_a1"
MODEL_ID = "amw_a1.setup_confirmed"
PROFILES = {"SCALPING": ("15m", "5m", "1m"), "INTRADAY": ("1H", "15m", "5m"), "SHORT_SWING": ("1D", "4H", "1H"),
            "SWING": ("1W", "4H", "1H"), "POSITIONAL": ("1W", "1D", "4H")}          # the plugin's signals.PROFILES (checked by a test)
# Owner G0 round 1, D2 (provisional default): the daily count is drawn and is the higher-timeframe context of the intraday
# profile's readings. Context timeframes are handed to the chart reading only - never to the A1 read or its signals.
CONTEXT = {"INTRADAY": ("1D",)}
DEFAULT_PROFILE = "INTRADAY"
TO_ATP = {"1m": "1m", "5m": "5m", "15m": "15m", "1H": "1h", "4H": "4h", "1D": "1d", "1W": "1w"}
FROM_ATP = {v: k for k, v in TO_ATP.items()}
TIMEOUT_S = 60


def _plugin_version():
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        with open(os.path.join(here, "plugins", "amw-a1-chart-analysis", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return str(json.load(f).get("version") or "0")
    except (OSError, ValueError):
        return "0"


def profile_of(settings):
    name = str((settings or {}).get("profile") or DEFAULT_PROFILE).upper()
    return name if name in PROFILES else DEFAULT_PROFILE


def rows(frame, as_of):
    """ATP bars -> the plugin's rows (t = close time, epoch seconds); a bar ending after as_of is never handed in."""
    out = []
    for b in frame.bars:
        if b.end > as_of:
            continue
        out.append({"t": int(b.end.timestamp()), "open": float(b.open), "high": float(b.high), "low": float(b.low),
                    "close": float(b.close), "volume": None if b.volume is None else float(b.volume)})
    return out


def child_request(request):
    settings = dict(request.settings or {})
    profile = profile_of(settings)
    tfs = PROFILES[profile]
    ohlc = {tf: rows(request.frames[TO_ATP[tf]], request.as_of) for tf in tfs if TO_ATP[tf] in request.frames}
    context = {tf: rows(request.frames[TO_ATP[tf]], request.as_of) for tf in CONTEXT.get(profile, ())
               if tf not in tfs and TO_ATP[tf] in request.frames}
    return {"instrument": request.symbol, "as_of": int(request.as_of.timestamp()), "profile": profile, "timeframes": list(tfs),
            "ohlc": ohlc, "context": context, "rsi_period": settings.get("rsi_period"), "rsi_tf": settings.get("rsi_tf", "15m"),
            "zone_options": settings.get("zone_policy") or {}, "no_target_reward_risk": settings.get("no_target_reward_risk"),
            "minimum_clearance": settings.get("minimum_clearance")}


def run_child(payload, timeout=TIMEOUT_S):
    """One read in a child process (`python -I`: no user site, no current-folder imports)."""
    child = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_child.py")
    done = subprocess.run([sys.executable, "-I", child], input=json.dumps(payload), capture_output=True, text=True,
                          timeout=timeout, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or "").strip().splitlines()[-1:] or [f"child exit {done.returncode}"])
    return json.loads(done.stdout or "{}")


class Provider:
    name = NAME
    interface = 1

    def __init__(self, runner=run_child):
        self.version = _plugin_version()
        self.timeframes = self.timeframes_for({})
        self._run = runner

    def timeframes_for(self, settings):
        """The profile's timeframes, then its context timeframes (the daily: read for the chart reading only)."""
        profile = profile_of(settings)
        extra = tuple(tf for tf in CONTEXT.get(profile, ()) if tf not in PROFILES[profile])
        return tuple(TO_ATP[tf] for tf in PROFILES[profile] + extra)

    def read(self, request):
        from app.engine_provider import (
            contract as C,  # ATP's backend (on the host: the same process)
        )
        from app.signals.language import SignalStructure
        payload = child_request(request)
        missing = [tf for tf in payload["timeframes"] if not payload["ohlc"].get(tf)]
        if missing:
            return C.EngineResult(interface=1, version=self.version, data_problems=tuple(f"missing_{TO_ATP[t]}" for t in missing))
        out = self._run(payload)
        exec_tf = TO_ATP[payload["timeframes"][-1]]
        areas = []
        for n, z in enumerate(out.get("zones") or []):
            if z.get("low") is None or z.get("high") is None or z.get("confirmed") is None or z.get("tf") not in TO_ATP:
                continue
            areas.append(C.Area(area_id=f"z{n}", side="buyer" if int(z.get("side") or 0) > 0 else "seller",
                                state=str(z.get("state") or "UNKNOWN"),
                                band=C.PriceRange(min(z["low"], z["high"]), max(z["low"], z["high"])), timeframe=TO_ATP[z["tf"]],
                                formed_at=datetime.fromtimestamp(int(z["confirmed"]), UTC)))
        signals = ()
        setup = out.get("setup") or {}
        # The engine keeps reporting a confirmed setup on later bars; the signal is its confirming bar only - the retest's close
        # (the plugin's replay records exactly that bar: signal_at == retest_at == the cutoff).
        confirmed_now = out.get("signal_at") == payload["as_of"] and out.get("retest_at") == payload["as_of"]
        if out.get("status") == "SETUP_CONFIRMED" and confirmed_now and setup.get("zone"):
            zone = setup["zone"]
            side = "buyer" if int(setup.get("side") or 0) > 0 else "seller"
            card = SignalStructure(side=side, timeframe=exec_tf, setup="breakout_retest",
                                   steps=("pullback_reached_area" if side == "buyer" else "rally_reached_area", "breakout_retest"))
            signals = (C.Signal(model_id=MODEL_ID, timeframe=exec_tf, bar_end=request.as_of, side=side,
                                entry_zone=C.PriceRange(min(zone["low"], zone["high"]), max(zone["low"], zone["high"])), card=card,
                                invalidation=None if out.get("invalidation") is None else float(out["invalidation"]),
                                instance_id=f"{side}:{zone['low']}:{zone['high']}:{zone.get('confirmed')}:{setup.get('visit')}"),)
        from atp_private.amw_a1.drawables import to_drawables
        drawn = to_drawables(out.get("items"), C, TO_ATP) if hasattr(C, "Drawable") else ()
        extra = {"drawables": drawn} if drawn else {}
        if hasattr(C, "ChartReading"):
            from atp_private.amw_a1.readings import to_readings
            got = to_readings(out.get("readings"), C, TO_ATP)
            if got:
                extra["chart_readings"] = got
        return C.EngineResult(interface=1, version=self.version, areas=tuple(areas), signals=signals, **extra)


def get_provider():
    return Provider()
