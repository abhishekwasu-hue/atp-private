"""Mechanical handling of the model's JSON (order 14 V3): a shape check, dropping elements whose bars are not shown, snapping
labels and line ends to the table's high / low, and a log of every difference. Nothing is added, removed for analysis
reasons, recoloured or re-ranked."""
from __future__ import annotations

from .frames import Frame, norm_tf

STATUS = ("OK", "AMBIGUOUS", "UNVERIFIED")
BUDGET = {"labels": 20, "zones": 3, "levels": 9, "lines": 4}      # prompt v2.1: plan area + 2 fresh zones, 6 levels, 2 book
# lines; prompt v2.9 (8f, owner 11 Dec): + 1 channel (2 lines) or 2 trend lines and 3 horizontal support / resistance levels
LEVEL_KINDS = ("invalidation", "deciding", "projection", "support", "resistance")      # v2.9: classic S/R levels
LINE_FAMILIES = ("elliott", "trendline", "channel_upper", "channel_lower")              # v2.9 (8f)
CLASSIC = ("trendline", "channel_upper", "channel_lower")
VERDICTS = ("PASS", "FIX")                                                              # v2.9 (0b): the REVIEW read
REVIEW_ANSWERS = ("fixed", "kept")
AT = ("high", "low")
ACTIONS = ("TRADE_NOW", "WAIT", "NO_TRADE")
PLAN_TYPES = ("A", "B")
# prompt v1.5 (order 16): the owner's OPT-FIT method fields
OPTION_KEYS = ("structure", "legs", "net_per_lot", "lots", "net_total", "max_profit", "max_loss", "breakeven", "rr",
               "n_d2", "expected_move", "theta_day", "gamma", "sold_distance", "stop", "chart_invalidation", "expiry_fit",
               "ranked", "left_out", "inputs")
PLAN_KEYS = ("type", "setup_id", "side", "area", "trigger", "invalidation", "projections", "bar_window", "horizon_fit",
             "Q4_status", "missing_step", "option")
# order AMW-SCN (S1): each plan is one scenario of the set. These keys are optional (an answer of an older prompt has none
# of them); PLAN_KEYS stays the list of REQUIRED keys, so they are not added there.
SCENARIOS = ("A", "B", "C")                 # A = primary count, B = same count deeper / sideways, C = alternate count
ACTIVATION_WHEN = ("now", "close_below", "close_above", "open_below", "open_above")
ACTIVATION_TF = ("5m", "15m", "1h", "1d")
SCENARIO_KEYS = ("scenario", "activation", "none")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


ZONE_STATUS = ("fresh", "tested", "violated")


def zones_errors(zones) -> list[str]:
    """Prompt v2.11 (order AMW-SCN addendum): the optional 8c zone list [{side, tf, proximal, distal, base_bars,
    leg_out_body_pct, status}]; absent in older answers. Present: a list of objects with numeric proximal / distal."""
    if zones is None:
        return []
    if not isinstance(zones, list):
        return ["zones must be a list"]
    e = []
    for i, z in enumerate(zones):
        if not isinstance(z, dict) or not _num(z.get("proximal")) or not _num(z.get("distal")):
            e.append(f"zones[{i}] needs numeric proximal and distal")
        elif z.get("status") is not None and str(z["status"]).lower() not in ZONE_STATUS:
            e.append(f"zones[{i}].status must be one of {', '.join(ZONE_STATUS)}")
    return e


def check(obj, *, chain: bool = True) -> list[str]:
    """Shape errors (empty = usable). Only what drawing and sending need is required. `chain` False (a FULL / REVISE read
    without an option chain): the plans' option blocks are not required and not checked."""
    e: list[str] = []
    if not isinstance(obj, dict):
        return ["the output is not a JSON object"]
    if obj.get("status") not in STATUS:
        e.append(f"status must be one of {', '.join(STATUS)}")
    last = obj.get("last")
    if not isinstance(last, dict) or not _num(last.get("price")):     # `bar` is text or a number: nothing reads it
        e.append("last must be {bar, price, live} with a numeric price")
    if not isinstance(obj.get("readings"), list) or not obj["readings"]:
        e.append("readings must be a non-empty list")
    q = obj.get("q")
    if not isinstance(q, dict) or any(k not in q for k in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")):
        e.append("q must hold Q1-Q6")
    else:
        e += _plans(q, chain=chain)
    e += _decision(obj)
    e += zones_errors(obj.get("zones"))
    if not isinstance(obj.get("self_review"), (str, dict, list)) or not obj.get("self_review"):
        e.append("self_review must be given")
    if not isinstance(obj.get("card_mr"), str) or not obj["card_mr"].strip():      # prompt v1.8 (owner fix 1)
        e.append("card_mr must be a non-empty string")
    if obj.get("details_mr") is not None and not isinstance(obj["details_mr"], str):
        e.append("details_mr must be a string")
    return e + _draw(obj.get("draw"))


def check_check(obj, *, chain: bool = True) -> list[str]:
    """The lenient CHECK validator: decision and status are required; the plans' option blocks are checked only when a
    chain was given and only where a plan returns one; draw (optional) must have the drawable shape."""
    if not isinstance(obj, dict):
        return ["the output is not a JSON object"]
    e: list[str] = []
    if obj.get("status") not in STATUS:
        e.append(f"status must be one of {', '.join(STATUS)}")
    d = obj.get("decision")
    if not isinstance(d, dict) or d.get("action") not in ACTIONS:
        e.append(f"decision must be an object with action one of {', '.join(ACTIONS)}")
    q = obj.get("q")
    if q is not None and not isinstance(q, dict):
        e.append("q must be an object")
    elif isinstance(q, dict) and q.get("plans") is not None:
        if not isinstance(q["plans"], list):
            e.append("q.plans must be a list")
        else:
            for i, p in enumerate(q["plans"]):
                if not isinstance(p, dict):
                    e.append(f"q.plans[{i}] must be an object")
                    continue
                e += scenario_errors(p, f"q.plans[{i}]")
                if is_none(p):
                    continue
                if chain and p.get("option") is not None:
                    e += check_option(p["option"], f"q.plans[{i}].option")
                else:
                    e += loose_options(p, f"q.plans[{i}]")
    if "draw" in obj and obj["draw"] is not None:
        e += _draw(obj["draw"])
    return e


def _draw(draw) -> list[str]:
    e: list[str] = []
    if not isinstance(draw, dict):
        return ["draw must be an object keyed by timeframe"]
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
            elif x.get("family") is not None and x.get("family") not in LINE_FAMILIES:
                e.append(f"draw.{tf}.lines[{i}].family must be one of {', '.join(LINE_FAMILIES)}")
        for i, x in enumerate(d.get("zones") or []):
            if not isinstance(x, dict) or not ((_num(x.get("low")) and _num(x.get("high"))) or
                                               (_num(x.get("proximal")) and _num(x.get("distal")))):
                e.append(f"draw.{tf}.zones[{i}] needs proximal, distal (or low, high)")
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


def _plans(q: dict, *, chain: bool = True) -> list[str]:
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
        e += scenario_errors(p, f"q.plans[{i}]")
        if is_none(p):                                         # "none" scenario: only scenario + none are needed
            continue
        miss = [k for k in PLAN_KEYS if k not in p and (chain or k != "option")]
        if miss:
            e.append(f"q.plans[{i}] misses {', '.join(miss)}")
        if p.get("type") not in PLAN_TYPES:
            e.append(f"q.plans[{i}].type must be A or B")
        a = p.get("area")
        if not isinstance(a, dict) or not _num(a.get("low")) or not _num(a.get("high")):
            e.append(f"q.plans[{i}].area needs low, high")
        if not chain:                                          # no chain given: no option trade is required
            e += loose_options(p, f"q.plans[{i}]")
            continue
        e += check_option(p.get("option"), f"q.plans[{i}].option")
        others = p.get("options")
        if others is not None:
            if not isinstance(others, dict):
                e.append(f"q.plans[{i}].options must be an object (trade instrument -> option)")
            else:
                for name, o in others.items():
                    e += check_option(o, f"q.plans[{i}].options.{name}")
    return e


def is_none(p) -> bool:
    """A scenario the method cannot support: {"scenario": "B", "none": "<reason>"} (order AMW-SCN S1)."""
    return isinstance(p, dict) and p.get("none") is not None


def scenario_errors(p: dict, where: str) -> list[str]:
    """Order AMW-SCN S1, lenient: the scenario keys may be absent (older prompts); when present they must have the contract
    shape - scenario A | B | C; activation {when, price, tf} (price a number, null only for "now"; tf optional); area.members
    a string; none a non-empty reason that comes with its scenario id."""
    e: list[str] = []
    if "scenario" in p and p["scenario"] not in SCENARIOS:
        e.append(f"{where}.scenario must be one of {', '.join(SCENARIOS)}")
    if "none" in p and p["none"] is not None:
        if not isinstance(p["none"], str) or not p["none"].strip():
            e.append(f"{where}.none must be the reason (a non-empty string)")
        if "scenario" not in p:
            e.append(f"{where}.none needs its scenario (A | B | C)")
    act = p.get("activation")
    if act is not None:
        if not isinstance(act, dict) or act.get("when") not in ACTIVATION_WHEN:
            e.append(f"{where}.activation must be {{when ({'|'.join(ACTIVATION_WHEN)}), price, tf}}")
        else:
            if act["when"] != "now" and not _num(act.get("price")):
                e.append(f"{where}.activation.price must be a number for {act['when']}")
            elif act["when"] == "now" and act.get("price") is not None and not _num(act.get("price")):
                e.append(f"{where}.activation.price must be a number or null")
            if act.get("tf") is not None and act["tf"] not in ACTIVATION_TF:
                e.append(f"{where}.activation.tf must be one of {', '.join(ACTIVATION_TF)}")
    a = p.get("area")
    if isinstance(a, dict) and a.get("members") is not None and not isinstance(a["members"], str):
        e.append(f"{where}.area.members must be one line of text")
    return e


def loose_options(p: dict, where: str) -> list[str]:
    """Without a required option trade: `option` and each `options` entry may be absent or null; when given they must be
    objects, and any legs they list must have the leg shape (what sending reads)."""
    e: list[str] = []
    others = p.get("options")
    if others is not None and not isinstance(others, dict):
        e.append(f"{where}.options must be an object (trade instrument -> option)")
        others = None
    for name, o in [("option", p.get("option"))] + [(f"options.{k}", v) for k, v in (others or {}).items()]:
        if o is None:
            continue
        if not isinstance(o, dict):
            e.append(f"{where}.{name} must be an object or null")
            continue
        legs = o.get("legs")
        if legs in (None, []):
            continue
        if not isinstance(legs, list):
            e.append(f"{where}.{name}.legs must be a list")
            continue
        e += _leg_errors(legs, f"{where}.{name}", priced=False)
    return e


def _leg_errors(legs: list, where: str, *, priced: bool = True) -> list[str]:
    """`priced` False (no option chain given): a leg's price cannot come from a chain, so it may be text such as
    "chain not given" or null; action, type and strike stay required."""
    e = []
    for j, g in enumerate(legs):
        if not isinstance(g, dict) or str(g.get("action", "")).upper() not in ("BUY", "SELL") or \
                str(g.get("type", "")).upper() not in ("CE", "PE", "CALL", "PUT") or not _num(g.get("strike")) \
                or (priced and not _num(g.get("price"))):
            e.append(f"{where}.legs[{j}] needs action (BUY|SELL), type (CE|PE), strike" + (", price" if priced else ""))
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
    return e + _leg_errors(legs, where)


def _right(g: dict) -> str:
    return {"CALL": "CE", "PUT": "PE"}.get(str(g.get("type", "")).upper(), str(g.get("type", "")).upper())


def method_mismatch(option) -> list[str]:
    """Owner rule (prompt v1.9): an option trade is a hedged, net-credit option-selling structure. Lines (empty = fits):
    a sold option without its own bought option of the same type (and expiry, when given) further out of the money, no
    sold option at all, or - when every leg has a price - a net that is not a credit. A flag for the owner, never a
    reason to drop the read."""
    if not isinstance(option, dict) or not isinstance(option.get("legs"), list) or not option["legs"]:
        return []
    legs = [g for g in option["legs"] if isinstance(g, dict) and _num(g.get("strike"))
            and str(g.get("action", "")).upper() in ("BUY", "SELL") and _right(g) in ("CE", "PE")]
    sells = [g for g in legs if str(g["action"]).upper() == "SELL"]
    if not sells:
        return ["method mismatch: no sold option (owner rule: hedged net-credit option selling only)"]
    out = []
    for right in ("CE", "PE"):
        sign = 1.0 if right == "CE" else -1.0                 # further out of the money: higher call, lower put
        mine = sorted((g for g in sells if _right(g) == right), key=lambda g: sign * float(g["strike"]))
        free = sorted((g for g in legs if str(g["action"]).upper() == "BUY" and _right(g) == right),
                      key=lambda g: sign * float(g["strike"]))
        for g in mine:                                         # each sold leg takes the nearest free hedge beyond it
            hedge = next((b for b in free if sign * float(b["strike"]) > sign * float(g["strike"])
                          and (g.get("expiry") is None or b.get("expiry") is None or b["expiry"] == g["expiry"])), None)
            if hedge is None:
                out.append(f"method mismatch: sold {right} {float(g['strike']):g} has no bought {right} further out of "
                           "the money (owner rule: hedged only)")
            else:
                free.remove(hedge)
    if all(_num(g.get("price")) for g in legs) and len(legs) == len(option["legs"]):
        net = sum(float(g["price"]) * (1 if str(g["action"]).upper() == "SELL" else -1) for g in legs)
        if net <= 0:
            out.append(f"method mismatch: net {net:g} is not a credit (owner rule: net credit only)")
    return out


def check_review(obj) -> list[str]:
    """Prompt v2.9 (0b) REVIEW output: {verdict: PASS | FIX, findings: [{id, item, wrong, correct, rule}], recomputed: [...]}."""
    if not isinstance(obj, dict):
        return ["the output is not a JSON object"]
    e: list[str] = []
    if obj.get("verdict") not in VERDICTS:
        e.append(f"verdict must be one of {', '.join(VERDICTS)}")
    f = obj.get("findings")
    if not isinstance(f, list) or any(not isinstance(x, dict) for x in f):
        e.append("findings must be a list of {id, item, wrong, correct, rule}")
    elif obj.get("verdict") == "FIX" and not f:
        e.append("a FIX verdict needs its findings")
    if obj.get("recomputed") is not None and not isinstance(obj["recomputed"], list):
        e.append("recomputed must be a list")
    return e


def check_fix(obj, *, mode: str, chain: bool = True) -> list[str]:
    """Prompt v2.9 (0b) FIX output: the complete answer in the analyst's schema plus review_response [{id, fixed | kept, why}]."""
    e = check_check(obj, chain=chain) if mode == "CHECK" else check(obj, chain=chain)
    rr = obj.get("review_response") if isinstance(obj, dict) else None
    if not isinstance(rr, list) or any(not isinstance(x, dict) for x in rr):
        e.append("review_response must be a list of {id, fixed | kept, why}")
    return e


def review_counts(fixed_obj: dict | None, findings: list) -> tuple[int, int]:
    """(fixed, kept) from the FIX answer's review_response: an item is "kept" when the answer says kept, else fixed; a finding
    the response does not mention counts as fixed (the complete answer replaced the analyst's)."""
    answers = {}
    for x in (fixed_obj or {}).get("review_response") or []:
        if isinstance(x, dict):
            said = {str(v).strip().lower() for v in x.values() if isinstance(v, str)}
            answers[str(x.get("id"))] = "kept" if "kept" in said or x.get("kept") not in (None, False, "") else "fixed"
    kept = sum(1 for f in findings if isinstance(f, dict) and answers.get(str(f.get("id"))) == "kept")
    return len([f for f in findings if isinstance(f, dict)]) - kept, kept


def review_line(verdict: str | None, fixed: int = 0, kept: int = 0, note: str | None = None) -> str:
    """The card's first line (owner order): "Review: PASS" | "Review: 3 fixed" | "Review: 1 kept (analyst disagreed)"."""
    if note:
        return f"Review: {note}"
    if verdict == "PASS":
        return "Review: PASS"
    parts = ([f"{fixed} fixed"] if fixed else []) + ([f"{kept} kept (analyst disagreed)"] if kept else [])
    return "Review: " + (", ".join(parts) or "PASS")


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
            if not (_num(x.get("low")) and _num(x.get("high"))):         # prompt v2.0+: proximal / distal edges
                x = {**x, "low": min(float(x["proximal"]), float(x["distal"])),
                     "high": max(float(x["proximal"]), float(x["distal"]))}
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
