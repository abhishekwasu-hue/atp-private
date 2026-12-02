"""AMW-BOT A1/A2 (owner 2 Dec): the child process of the AMW A1 provider. It runs the plugin IN PLACE (its scripts folder
first on sys.path, so the plugin's flat module names - market, signals, overlay, ... - never meet ATP's modules) and does
exactly what the plugin's own walk-forward replay does at one cutoff (backtest/a1_replay.py): analyze -> discover ->
analyze with the frozen setup. JSON in on stdin, JSON out on stdout. No network, no order, no file written."""
import json
import os
import sys


def _scripts():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(here))
    return os.path.join(root, "plugins", "amw-a1-chart-analysis", "skills", "amw-a1-chart-analysis", "scripts")


def run(req):
    sys.path.insert(0, _scripts())
    from analyze import (
        analyze,
    )
    from market import closed_bars
    from ohlc_pipeline import ZONE_POLICY, discover
    from technical import rsi_samples

    cutoff = int(req["as_of"])
    ohlc = req["ohlc"]
    timeframes = req["timeframes"]
    exec_tf = timeframes[-1]
    samples = {}
    rsi_tf, rsi_period = req.get("rsi_tf"), req.get("rsi_period")
    if rsi_tf and rsi_period and rsi_tf in ohlc:
        samples[rsi_tf] = rsi_samples(closed_bars(ohlc[rsi_tf], cutoff), int(rsi_period))
    policy = {tf: {**ZONE_POLICY, **(req.get("zone_options") or {})} for tf in ohlc}
    data = {"instrument": req.get("instrument"), "as_of": cutoff, "profile": req["profile"].lower(), "timeframes": list(timeframes),
            "ohlc": ohlc, "zone_policy": policy,
            "indicators": {k: [s for s in v if s.get("known", s["t"]) <= cutoff] for k, v in samples.items()}}
    if req.get("no_target_reward_risk") is not None:
        data["no_target_reward_risk"] = req["no_target_reward_risk"]
    prelim = analyze(data)
    closed_exec = closed_bars(ohlc.get(exec_tf, []), cutoff)
    gate = {"status": "PASS"}                                  # as the replay: the indicator gate is not evaluated here
    setup = discover(prelim, closed_exec, lookback=int(req.get("discover_lookback", 48)),
                     minimum_clearance=float(req.get("minimum_clearance") or 0.0), indicator_gate=gate)
    result = prelim
    if setup is not None:
        setup["indicator_gate"] = {"status": "PASS", "known": setup["visit"]}
        result = analyze({**data, "setup": setup})
    zones = []
    for tf, ev in (result.get("evidence") or {}).items():
        if isinstance(ev, dict):
            for z in ev.get("zones") or []:
                zz = z.get("zone") or {}
                zones.append({"tf": tf, "side": zz.get("side"), "low": zz.get("low"), "high": zz.get("high"),
                              "confirmed": zz.get("confirmed"), "state": z.get("state") or z.get("status")})
    return {"status": result.get("status"), "signal_at": result.get("signal_at"), "retest_at": result.get("retest_at"),
            "entry_price": result.get("entry_price"),
            "invalidation": result.get("invalidation"), "trade_plan": result.get("trade_plan"), "bias": result.get("bias"),
            "setup": None if setup is None else {"side": setup.get("side"), "zone": setup.get("zone"), "visit": setup.get("visit"),
                                                  "level": setup.get("level")},
            "primary": (result.get("primary") or {}).get("pattern") if isinstance(result.get("primary"), dict) else None,
            "zones": zones}


if __name__ == "__main__":
    out = run(json.load(sys.stdin))
    sys.stdout.write(json.dumps(out, default=str))
