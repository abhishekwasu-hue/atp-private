"""Mechanical handling of the model's JSON (order 14 V3): a shape check, dropping elements whose bars are not shown, snapping
labels and line ends to the table's high / low, and a log of every difference. Nothing is added, removed for analysis
reasons, recoloured or re-ranked."""
from __future__ import annotations

from .frames import Frame, norm_tf

STATUS = ("OK", "AMBIGUOUS", "UNVERIFIED")
BUDGET = {"labels": 20, "zones": 2, "levels": 6, "lines": 3}
LEVEL_KINDS = ("invalidation", "deciding", "projection")
AT = ("high", "low")
ACTIONS = ("TRADE_NOW", "WAIT", "NO_TRADE")
PLAN_TYPES = ("A", "B")
# prompt v1.5 (order 16): the owner's OPT-FIT method fields
OPTION_KEYS = ("structure", "legs", "net_per_lot", "lots", "net_total", "max_profit", "max_loss", "breakeven", "rr",
               "n_d2", "expected_move", "theta_day", "gamma", "sold_distance", "stop", "chart_invalidation", "expiry_fit",
               "ranked", "left_out", "inputs")
PLAN_KEYS = ("type", "setup_id", "side", "area", "trigger", "invalidation", "projections", "bar_window", "horizon_fit",
             "Q4_status", "missing_step", "option")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(obj) -> list[str]:
    """Shape errors (empty = usable). Only what drawing and sending need is required."""
    e: list[str] = []
    if not isinstance(obj, dict):
        return ["the output is not a JSON object"]
    if obj.get("status") not in STATUS:
        e.append(f"status must be one of {', '.join(STATUS)}")
    last = obj.get("last")
    if not isinstance(last, dict) or not _num(last.get("bar")) or not _num(last.get("price")):
        e.append("last must be {bar, price, live}")
    if not isinstance(obj.get("readings"), list) or not obj["readings"]:
        e.append("readings must be a non-empty list")
    q = obj.get("q")
    if not isinstance(q, dict) or any(k not in q for k in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")):
        e.append("q must hold Q1-Q6")
    else:
        e += _plans(q)
    e += _decision(obj)
    if not isinstance(obj.get("self_review"), (str, dict, list)) or not obj.get("self_review"):
        e.append("self_review must be given")
    if not isinstance(obj.get("report_mr"), str) or not obj["report_mr"].strip():
        e.append("report_mr must be a non-empty string")
    draw = obj.get("draw")
    if not isinstance(draw, dict):
        e.append("draw must be an object keyed by timeframe")
        return e
    for tf, d in draw.items():
        if not isinstance(d, dict):
            e.append(f"draw.{tf} must be an object")
            continue
        for key in ("labels", "lines", "zones", "levels"):
            if key in d and not isinstance(d[key], list):
                e.append(f"draw.{tf}.{key} must be a list")
        for i, x in enumerate(d.get("labels") or []):
            if not isinstance(x, dict) or not _num(x.get("bar")) or x.get("at") not in AT or not x.get("text"):
                e.append(f"draw.{tf}.labels[{i}] needs bar, at (high|low), text")
        for i, x in enumerate(d.get("lines") or []):
            if not isinstance(x, dict) or not all(_num(x.get(k)) for k in ("from_bar", "to_bar")) or \
                    x.get("from_at") not in AT or x.get("to_at") not in AT:
                e.append(f"draw.{tf}.lines[{i}] needs from_bar, from_at, to_bar, to_at")
        for i, x in enumerate(d.get("zones") or []):
            if not isinstance(x, dict) or not _num(x.get("low")) or not _num(x.get("high")):
                e.append(f"draw.{tf}.zones[{i}] needs low, high")
        for i, x in enumerate(d.get("levels") or []):
            if not isinstance(x, dict) or not _num(x.get("price")) or x.get("kind") not in LEVEL_KINDS:
                e.append(f"draw.{tf}.levels[{i}] needs kind ({'|'.join(LEVEL_KINDS)}) and price")
    return e


def _decision(obj: dict) -> list[str]:
    d = obj.get("decision")
    if not isinstance(d, dict):
        return ["decision must be {action, plan_ref, confidence_pct, wrong_if, ready_condition}"]
    e = []
    if d.get("action") not in ACTIONS:
        e.append(f"decision.action must be one of {', '.join(ACTIONS)}")
    if not _num(d.get("confidence_pct")):
        e.append("decision.confidence_pct must be a number")
    for k in ("plan_ref", "wrong_if", "ready_condition"):
        if k not in d:
            e.append(f"decision.{k} must be present (null when not used)")
    if d.get("action") == "WAIT" and not d.get("ready_condition"):
        e.append("decision.ready_condition is needed for WAIT")
    return e


def _plans(q: dict) -> list[str]:
    e = []
    if "plan_invalidation" not in q:
        e.append("q.plan_invalidation must be present ({price, basis})")
    plans = q.get("plans")
    if not isinstance(plans, list):
        return e + ["q.plans must be a list"]
    for i, p in enumerate(plans):
        if not isinstance(p, dict):
            e.append(f"q.plans[{i}] must be an object")
            continue
        miss = [k for k in PLAN_KEYS if k not in p]
        if miss:
            e.append(f"q.plans[{i}] misses {', '.join(miss)}")
        if p.get("type") not in PLAN_TYPES:
            e.append(f"q.plans[{i}].type must be A or B")
        a = p.get("area")
        if not isinstance(a, dict) or not _num(a.get("low")) or not _num(a.get("high")):
            e.append(f"q.plans[{i}].area needs low, high")
        e += check_option(p.get("option"), f"q.plans[{i}].option")
        others = p.get("options")
        if others is not None:
            if not isinstance(others, dict):
                e.append(f"q.plans[{i}].options must be an object (trade instrument -> option)")
            else:
                for name, o in others.items():
                    e += check_option(o, f"q.plans[{i}].options.{name}")
    return e


def check_option(o, where: str) -> list[str]:
    """Shape errors of one option trade (the read instrument's `option`, or a trade instrument's entry in `options`)."""
    if not isinstance(o, dict):
        return [f"{where} must be an object"]
    e = []
    miss = [k for k in OPTION_KEYS if k not in o]
    if miss:
        e.append(f"{where} misses {', '.join(miss)}")
    legs = o.get("legs")
    if not isinstance(legs, list) or not legs:
        return e + [f"{where}.legs must be a non-empty list"]
    for j, g in enumerate(legs):
        if not isinstance(g, dict) or str(g.get("action", "")).upper() not in ("BUY", "SELL") or \
                str(g.get("type", "")).upper() not in ("CE", "PE", "CALL", "PUT") or not _num(g.get("strike")) \
                or not _num(g.get("price")):
            e.append(f"{where}.legs[{j}] needs action (BUY|SELL), type (CE|PE), strike, price")
    return e


def _in(frame: Frame, bar) -> bool:
    return _num(bar) and float(bar).is_integer() and 0 <= int(bar) < len(frame.bars)


def mechanical(obj: dict, frames: dict[str, Frame]) -> tuple[dict[str, dict], list[str]]:
    """Per shown timeframe: the elements to draw (labels and line ends carry the table price) and the log."""
    log: list[str] = []
    out: dict[str, dict] = {tf: {"labels": [], "lines": [], "zones": [], "levels": []} for tf in frames}
    for key, d in (obj.get("draw") or {}).items():
        tf = norm_tf(key)
        if tf not in frames:
            log.append(f"draw.{key}: timeframe not shown, dropped")
            continue
        f = frames[tf]
        for x in d.get("labels") or []:
            if not _in(f, x["bar"]):
                log.append(f"{tf} label {x['text']!r} bar {x['bar']} outside 0-{len(f.bars) - 1}, dropped")
                continue
            row = f.bars[int(x["bar"])]
            price = row[x["at"]]
            if _num(x.get("price")) and abs(float(x["price"]) - price) > 1e-9:
                log.append(f"{tf} label {x['text']!r} bar {x['bar']}: model price {x['price']} vs table {x['at']} {price}")
            out[tf]["labels"].append({**x, "bar": int(x["bar"]), "price": price})
        for x in d.get("lines") or []:
            if not (_in(f, x["from_bar"]) and _in(f, x["to_bar"])):
                log.append(f"{tf} line {x.get('kind')!r} bars {x['from_bar']}-{x['to_bar']} outside the chart, dropped")
                continue
            p0 = f.bars[int(x["from_bar"])][x["from_at"]]
            p1 = f.bars[int(x["to_bar"])][x["to_at"]]
            ext = x.get("extend_to_bar")
            out[tf]["lines"].append({**x, "from_bar": int(x["from_bar"]), "to_bar": int(x["to_bar"]), "p0": p0, "p1": p1,
                                     "extend_to_bar": int(ext) if _num(ext) else None})
        for x in d.get("zones") or []:
            fb = x.get("from_bar")
            if fb is not None and not _in(f, fb):
                log.append(f"{tf} zone {x.get('side')} from bar {fb} outside the chart, drawn from bar 0")
                fb = 0
            out[tf]["zones"].append({**x, "from_bar": int(fb) if fb is not None else None})
        out[tf]["levels"].extend(dict(x) for x in d.get("levels") or [])
        for key2, cap in BUDGET.items():
            n = len(out[tf][key2])
            if n > cap:
                log.append(f"{tf} {key2}: {n} drawn, model budget {cap} (excess {n - cap}, all drawn)")
    last = obj.get("last") or {}
    low = frames[min(frames, key=lambda t: _rank(t))] if frames else None
    if low is not None and low.bars and _num(last.get("price")):
        table = low.bars[-1]["close"]
        if abs(float(last["price"]) - table) > 1e-9:
            log.append(f"last price {last['price']} vs table close {table} ({low.tf})")
    return out, log


def _rank(tf: str) -> int:
    from .frames import TF_MINUTES
    return TF_MINUTES[tf]
