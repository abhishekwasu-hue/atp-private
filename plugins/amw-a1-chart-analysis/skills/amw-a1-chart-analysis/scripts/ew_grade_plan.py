"""TG-GRADE (owner order 14) stages B5-B9, C and D on the one count tree (ew_grade): the forming correction's forms with
their legs, its completion zone from the book ratios (members with formula and anchors, clustered when two or more
INDEPENDENT measurements agree), the projections of the move after it, the zones / REZ / momentum / confluence of the
technical analyst and the plan of record on the plan timeframe (states WATCH -> ARMED -> READY -> IN TRADE -> DONE /
VOID, trigger, entry, stop, targets, horizon verdict, option block). Book ratios only (Gorman & Kennedy, Frost &
Prechter); every other value is an owner setting (ew_grade.settings_used)."""
from __future__ import annotations

RETRACEMENTS = (.236, .382, .5, .618, .786)            # B6: retracement of the wave being corrected
EQUALITY = (1.0, .618, 1.618)                         # B6: C = A / Y = W family (and .618 beyond the first leg's end)
STATES = ("WATCH", "ARMED", "READY", "IN TRADE", "DONE", "VOID")
STRIKE_STEPS = {"NIFTY": 50, "NIFTY 50": 50, "BANKNIFTY": 100, "NIFTY BANK": 100, "SENSEX": 100, "FINNIFTY": 50}


def _t(r) -> int:
    return int(r["t"] if isinstance(r, dict) else r.t)


def _f(r, k: str) -> float:
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _p(piv, pid):
    x = piv.get(pid) if pid else None
    return None if x is None else float(x["price"])


def _r(x: float | None) -> float | None:
    return None if x is None else round(float(x), 2)


def forming_path(tree: dict) -> list[dict]:
    """The chain of last nodes below the move: [the forming parent wave, its last leg, that leg's last leg, ...]."""
    move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
    out, n = [], move
    while n is not None and n["children"]:
        n = n["children"][-1]
        out.append(n)
    return out


# --------------------------------------------------------------------------------------- B5: correction forms + legs
def correction_forms(tree: dict, piv) -> list[dict]:
    """B5: the forming correction's surviving forms (the primary pattern and its alternate) with their legs (each with
    its own sub-count from the next lower chart) and their rule check. A leg without its legs is UNVERIFIED."""
    path = forming_path(tree)
    if not path:
        return []
    c = path[0]
    legs = []
    for leg in c["children"]:
        legs.append({"label": leg["label"], "start": leg.get("start"), "end": leg.get("end"),
                     "start_price": _p(piv, leg.get("start")), "end_price": _p(piv, leg.get("end")),
                     "form": leg.get("pattern"), "legs": [x["label"] for x in leg["children"]],
                     "verified": bool(leg["children"]), "timeframe": leg["tf"]})
    out = [{"form": c.get("pattern"), "primary": True, "legs": legs, "rules": c.get("rules"),
            "unverified": [x["label"] for x in legs if not x["verified"]]}]
    if c.get("alternate"):
        out.append({"form": c["alternate"], "primary": False, "legs": [], "rules": None,
                    "unverified": ["legs not counted for the alternate form"]})
    return out


# ------------------------------------------------------------------------------------------ B6: the completion zone
def completion_members(tree: dict, piv, rows_of: dict) -> tuple[list[dict], dict | None]:
    """B6: every book measurement of where the forming correction may end, with its formula and anchors:
    retracements of the corrected wave; Y = W / C = A families of the correction and of its forming last leg; the
    1-3 channel's parallel through 2 (a 4th wave) at the newest bar. Returns (members, info) - info {d, start, extreme,
    corrected {start, end}, span}."""
    move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
    path = forming_path(tree)
    if move is None or not path or len(move["children"]) < 2:
        return [], None
    corr = path[0]
    s, e = _p(piv, corr.get("start")), _p(piv, corr.get("end"))
    if s is None or e is None or s == e:
        return [], None
    d = 1 if e > s else -1
    waves = move["children"]
    k = waves.index(corr)
    a0 = _p(piv, waves[k - 2]["end"]) if k >= 2 else _p(piv, move.get("start"))
    a1 = _p(piv, waves[k - 1]["end"])
    members: list[dict] = []
    if a0 is not None and a1 is not None and a1 != a0:
        wl = waves[k - 1]["label"]
        for r in RETRACEMENTS:
            members.append({"kind": "retracement", "price": _r(a1 - r * (a1 - a0)),
                            "formula": f"{r:g} retracement of wave {wl}",
                            "anchors": [waves[k - 2]["end"] if k >= 2 else move.get("start"), waves[k - 1]["end"]]})
    for node in path[:2]:
        members += _equality(node, piv)
    ch = _channel(move, k, piv, rows_of.get(tree["order"][-1]) or [])
    if ch:
        members.append(ch)
    info = {"d": d, "start": s, "extreme": e, "corrected": {"start": a0, "end": a1}, "span": abs(e - s),
            "node": corr["id"], "label": corr["label"]}
    return [m for m in members if m["price"] is not None], info


def _equality(node: dict, piv) -> list[dict]:
    """Y = W (double / triple), C = A (zigzag / flat) with .618 / 1.618 and ".618 of the first leg beyond its end";
    an expanded flat's C = 1.618 A. Measured once the first two legs exist."""
    kids = node["children"]
    pat = str(node.get("pattern") or "")
    if "triangle" in pat:
        return _triangle(node, piv)
    if len(kids) < 2 or not pat:
        return []
    s = _p(piv, node.get("start"))
    first, second = _p(piv, kids[0]["end"]), _p(piv, kids[1]["end"])
    if s is None or first is None or second is None:
        return []
    size = first - s
    a, b = (kids[0]["label"].upper(), kids[2]["label"].upper() if len(kids) > 2 else None)
    if pat.startswith(("double_", "triple_")):
        a, b, kind = "W", "Y", "y_vs_w"
    else:
        a, b, kind = "A", "C", "c_vs_a"
    of = f"{node['label']}" if node["degree"] else node["label"]
    out = []
    for r in EQUALITY:
        out.append({"kind": f"{kind} {of}", "price": _r(second + r * size),
                    "formula": f"{b} = {r:g} {a} in {of}", "anchors": [node.get("start"), kids[0]["end"], kids[1]["end"]]})
    out.append({"kind": f"{kind} {of}", "price": _r(first + .618 * size),
                "formula": f"{b} ends .618 {a} beyond {a}'s end in {of}", "anchors": [node.get("start"), kids[0]["end"]]})
    return out


def _triangle(node: dict, piv) -> list[dict]:
    """B6 triangle: the forming leg = .618 (contracting) / 1.618 (expanding) of the previous alternate leg, from the
    end of the leg before it; and the line through the ends of the legs two and four back (A-C / B-D), read at the
    forming leg's end time. Needs the forming leg and the three before it."""
    kids = node["children"]
    if len(kids) < 4:
        return []
    pts = [piv.get(node.get("start"))] + [piv.get(c["end"]) for c in kids]
    if not all(pts):
        return []
    j = len(kids)                                          # the forming leg's end is pts[j]
    prev_alt = pts[j - 2]["price"] - pts[j - 3]["price"]
    base = pts[j - 1]["price"]
    contracting = abs(pts[j - 1]["price"] - pts[j - 2]["price"]) < abs(pts[j - 3]["price"] - pts[j - 4]["price"])
    r = .618 if contracting else 1.618
    leg = kids[-1]["label"].upper()
    out = [{"kind": f"triangle {node['label']}", "price": _r(base + r * prev_alt),
            "formula": f"{leg} = {r:g} x the previous alternate leg in {node['label']}",
            "anchors": [pts[j - 3]["id"], pts[j - 2]["id"], pts[j - 1]["id"]]}]
    a, c = pts[j - 4], pts[j - 2]
    if c["t"] != a["t"]:
        slope = (c["price"] - a["price"]) / (c["t"] - a["t"])
        out.append({"kind": f"triangle line {node['label']}", "price": _r(a["price"] + slope * (pts[j]["t"] - a["t"])),
                    "formula": f"the {kids[j - 4]['label'].upper() if j >= 4 else 'start'}-{kids[j - 3]['label'].upper()} "
                               f"line of {node['label']}", "anchors": [a["id"], c["id"]]})
    return out


def _channel(move: dict, k: int, piv, rows: list) -> dict | None:
    """Prompt 8 / F&P: a 4th wave tends to end at the parallel of the 1-3 line through 2, read at the newest bar."""
    if k != 3 or len(move["children"]) < 4 or not rows:
        return None
    p1, p2, p3 = (piv.get(move["children"][i]["end"]) for i in range(3))
    if not (p1 and p2 and p3) or p3["t"] == p1["t"]:
        return None
    slope = (p3["price"] - p1["price"]) / (p3["t"] - p1["t"])
    now = _t(rows[-1])
    return {"kind": "channel", "price": _r(p2["price"] + slope * (now - p2["t"])),
            "formula": "parallel of the 1-3 line through 2", "anchors": [p1["id"], p2["id"], p3["id"]]}


def zones_of_completion(members: list[dict], info: dict, policy) -> list[dict]:
    """B6: clusters of >= 2 independent members (different kinds) within cluster_tolerance x the correction's span,
    in the correction's direction from its start, nearest first (ew_check.clusters)."""
    from ew_check import clusters
    tol = float(policy.cluster_tolerance) * info["span"] if policy.cluster_tolerance else None
    found = clusters(info["d"], members, info["start"], tol, keep=int(policy.grade_completion_keep))
    for z in found:
        z["tolerance"] = _r(tol)
        z["line"] = " + ".join(m["formula"] for m in z["members"])
    return found


# ---------------------------------------------------------------------------------------------------- B9: targets
def projections(tree: dict, piv, p4: float | None, entry: float | None) -> list[dict]:
    """B9: the move after the correction, book only - wave 5 = wave 1, = .618 wave 1, = .382 / .618 net(1..3) from
    the end of 4, extended 5 = 1.618 net(1..3); (for a B / 2 / X correction: C = A / 3 = 1.618 1 families). Each in
    price and in points from the entry; a wave 5 short of the end of 3 is marked `truncated` (never a first target)."""
    move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
    if move is None or p4 is None:
        return []
    w = move["children"]
    pts = [_p(piv, move.get("start"))] + [_p(piv, c["end"]) for c in w]
    out = []
    if len(w) >= 4 and None not in pts[:4]:
        d = 1 if pts[1] > pts[0] else -1
        w1, net = pts[1] - pts[0], pts[3] - pts[0]
        for formula, price in (("5 = 1", p4 + w1), ("5 = .618 x 1", p4 + .618 * w1), ("5 = .382 x (1 to 3)", p4 + .382 * net),
                               ("5 = .618 x (1 to 3)", p4 + .618 * net), ("5 = 1.618 x (1 to 3)", p4 + 1.618 * net)):
            out.append({"formula": formula, "price": _r(price), "truncated": d * (price - pts[3]) <= 0})
    elif len(w) >= 2 and None not in pts[:3]:
        a = pts[1] - pts[0]
        for formula, r in (("C = A", 1.0), ("C = 1.618 A", 1.618), ("C = .618 A", .618)):
            out.append({"formula": formula, "price": _r(p4 + r * a), "truncated": False})
    for x in out:
        x["points_from_entry"] = None if entry is None else _r(abs(x["price"] - entry))
    d = 1 if (out and out[0]["price"] > p4) else -1
    return sorted(out, key=lambda x: d * (x["price"] - p4))


# ------------------------------------------------------------------------------------ C: zones, REZ, momentum, lines
def zone_rows(rows: list, policy, zone_policy: dict | None, last: float, rng: dict | None) -> list[dict]:
    """C1: this chart's own fresh zones (ew_plan.zones: owner ZONE-1C, the origin candle) with their state and
    strength (the departure candle's body share of its range: at least Policy.zone_strong_body_share = 'strong',
    else 'weaker' - MK), nearest fresh above and below price only (inside the relevance range)."""
    import ew_plan
    from ew_plan import _ns
    try:
        found = ew_plan.zones(rows, zone_policy)
    except Exception:  # noqa: BLE001 - no zones on this chart
        return []
    bars = _ns(rows)
    at = {int(b.t): k for k, b in enumerate(bars)}
    out = []
    for z in found:
        k = at.get(int(z["formed"]))
        if k is None or k + 1 >= len(bars):
            continue
        dep = bars[k + 1]
        rng_ = float(dep.high) - float(dep.low)
        share = abs(float(dep.close) - float(dep.open)) / rng_ if rng_ > 0 else 0.0
        base = bars[k]
        z = dict(z, kind="demand" if z["side"] > 0 else "supply", strength="strong" if share >= float(policy.zone_strong_body_share) else "weaker",
                 leg_out_body=round(share, 2), from_bar=int(z["formed"]),
                 base_height=round(float(base.high) - float(base.low), 2), height=round(z["high"] - z["low"], 2))
        out.append(z)
    fresh = [z for z in out if z["state"] == "FRESH" and (rng is None or rng["low"] <= z["low"] and z["high"] <= rng["high"])]
    below = sorted((z for z in fresh if z["high"] < last), key=lambda z: last - z["high"])[:1]
    above = sorted((z for z in fresh if z["low"] > last), key=lambda z: z["low"] - last)[:1]
    return below + above


def rez_of(area: dict | None, by_tf: dict, refine: list[str]) -> dict | None:
    """C2: the one fresh zone of the refine timeframe (then 15m) inside the area of record; None = 'REZ none'."""
    if not area:
        return None
    for tf in refine:
        for z in by_tf.get(tf) or []:
            if z["low"] >= area["low"] - 1e-9 and z["high"] <= area["high"] + 1e-9:
                return dict(z, timeframe=tf)
    return None


def momentum(rows: list, q1: int, start_t: int | None, info: dict, tree: dict, piv, period, reached: bool) -> dict:
    """C4: (a) RSI divergence on the correction's last pushes (only with the owner's RSI period; else 'not checked');
    (b) speed: points per bar of the correction against the wave it corrects (ew_time.velocity_ratio) - slower is
    weakening; (c) the correction reached its completion zone."""
    import ew_plan
    from ew_time import velocity_ratio
    rsi = "not checked"
    if period and start_t is not None:
        try:
            got = ew_plan.divergence(rows, q1, int(start_t), int(period), 2)
            rsi = "seen" if got and got.get("seen") else "not seen"
        except Exception:  # noqa: BLE001 - RSI not evaluated this read
            rsi = "not checked"
    ratio = None
    move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
    path = forming_path(tree)
    if move is not None and path:
        corr = path[0]
        k = move["children"].index(corr)
        if k >= 1:
            prev = move["children"][k - 1]
            ps, pe = piv.get(prev.get("start")), piv.get(prev.get("end"))
            cs, ce = piv.get(corr.get("start")), piv.get(corr.get("end"))
            if ps and pe and cs and ce:
                step = max(1, _step(rows))
                v = velocity_ratio(abs(ce["price"] - cs["price"]), max(1, (ce["t"] - cs["t"]) // step),
                                   abs(pe["price"] - ps["price"]), max(1, (pe["t"] - ps["t"]) // step))
                ratio = v.get("ratio")
    return {"rsi_div": rsi, "speed_ratio": ratio, "slower": None if ratio is None else ratio < 1,
            "pattern_in_zone": bool(reached)}


def _step(rows):
    from ew_chart_reading import _step as s
    return s(rows)


# ------------------------------------------------------------------------------------------ D: the plan of record
def plan_of_record(tree: dict, piv, ctx: dict, read: dict, settings: dict, symbol: str | None = None) -> dict:
    """D1-D8 on the plan timeframe's closed bars. Side = against the forming correction (Q1); area = the completion
    zone of the forming correction nearest to its extreme so far; states from the closed bars; trigger per the
    commitment rule; entry = the next bar's open; stop beyond the correction's extreme (WATCH: the area's far edge,
    planned) and never beyond the rule level; T1-T3 = the nearest projections beyond the end of 3 / the targets'
    direction; horizon verdict; option block. Every field is present (None = not available, with the reason)."""
    from ew_grade import setting
    policy, rows_of, live_of = ctx["policy"], ctx.get("rows_of") or {}, ctx.get("live_of") or {}
    ptf = tree.get("plan_tf") if tree.get("plan_tf") in rows_of else tree["order"][-1]
    ctf = setting(settings, "commitment_timeframe") or ptf
    rows = live_of.get(ctf) or rows_of.get(ctf) or live_of.get(ptf) or rows_of.get(ptf) or []
    members, info = completion_members(tree, piv, rows_of)
    plan: dict = {"timeframe": ptf, "commitment_timeframe": ctf, "side": None, "kind": "A", "area": None,
                  "context_area": None, "completion_zones": [], "members": members, "trigger": None, "entry": None,
                  "sl": None, "t1": None, "t2": None, "t3": None, "r_multiple": None, "horizon_verdict": None,
                  "state": None, "missing": [], "invalid": None, "projections": [], "cases": []}
    if info is None or not rows:
        plan["missing"].append("no forming correction on the count")
        plan["state"] = "WATCH"
        return plan
    d = info["d"]
    side = -d
    plan["side"] = "long" if side > 0 else "short"
    zones = zones_of_completion(members, info, policy)
    plan["completion_zones"] = zones
    ext = info["extreme"]
    if zones:
        def dist(z):
            if z["low"] <= ext <= z["high"]:
                return 0.0
            return min(abs(ext - z["low"]), abs(ext - z["high"]))
        area = min(zones, key=dist)
        plan["area"] = {"low": area["low"], "high": area["high"], "line": area["line"], "kinds": area["kinds"],
                        "members": area["members"], "tolerance": area["tolerance"]}
    else:
        plan["missing"].append("no completion zone: fewer than two measurements agree")
    top = read.get(tree["top_tf"]) or {}
    ca = (top.get("plan") or {}).get("area") or top.get("area")
    if ca:
        plan["context_area"] = {"low": _r(ca.get("low")), "high": _r(ca.get("high")), "timeframe": tree["top_tf"]}
    # the rule level of the count (beyond it the count is wrong)
    inv = (read.get(ptf) or {}).get("count_invalidation") or (read.get(ptf) or {}).get("invalidation")
    inv = float(inv["price"]) if isinstance(inv, dict) and inv.get("price") is not None else (
        float(inv) if isinstance(inv, (int, float)) else None)
    plan["invalid"] = _r(inv)
    buf = float(setting(settings, "sl_buffer_points") or 0)
    last = rows[-1]
    a = plan["area"]
    # state machine on the commitment timeframe's closed bars after the correction's last leg began
    path = forming_path(tree)
    leg_start = piv.get(path[-1].get("start")) if path else None
    t_from = (leg_start or {}).get("on", {}).get(ctf, {}).get("t") if leg_start else None
    seg = [r for r in rows if t_from is None or _t(r) > int(t_from)]
    reached_at = None
    if a:
        for i, r in enumerate(seg):
            if (d < 0 and _f(r, "low") <= a["high"]) or (d > 0 and _f(r, "high") >= a["low"]):
                reached_at = i
                break
    state, trigger, entry, sl, extreme_bar = "WATCH", None, None, None, None
    voided = inv is not None and any((d < 0 and _f(r, "low") < inv) or (d > 0 and _f(r, "high") > inv) for r in seg)
    rule = setting(settings, "commitment_rule")
    if a is None:
        state = "WATCH"
    elif reached_at is None:
        state = "WATCH"
        trigger = {"rule": f"after the area: a {ctf} candle closes beyond the previous candle's "
                           f"{'high' if side > 0 else 'low'}", "price": _r(a["high"] if side > 0 else a["low"]),
                   "planned": True}
        sl = _r((a["low"] - buf) if side > 0 else (a["high"] + buf))
        plan["missing"].append("price has not reached the area")
    else:
        after = seg[reached_at:]
        key = "low" if side > 0 else "high"
        k_ext = min(range(len(after)), key=lambda i: side * _f(after[i], key))
        extreme_bar = after[k_ext]
        sl = _r(_f(extreme_bar, key) - side * buf)
        commit = None
        for i in range(max(1, k_ext), len(after)):
            prev, cur = after[i - 1], after[i]
            if i >= k_ext and ((side > 0 and _f(cur, "close") > _f(prev, "high")) or
                               (side < 0 and _f(cur, "close") < _f(prev, "low"))):
                commit = i
                break
        if commit is None:
            state = "ARMED"
            trigger = {"rule": f"a {ctf} candle closes {'above' if side > 0 else 'below'} the previous candle's "
                               f"{'high' if side > 0 else 'low'} ({rule})",
                       "price": _r(_f(last, "high") if side > 0 else _f(last, "low")), "planned": False,
                       "at": _t(last)}
            plan["missing"].append(f"no {ctf} commitment candle yet")
        else:
            cbar = after[commit]
            trigger = {"rule": f"a {ctf} candle closed {'above' if side > 0 else 'below'} the previous candle's "
                               f"{'high' if side > 0 else 'low'}", "price": _r(_f(after[commit - 1],
                                                                             "high" if side > 0 else "low")),
                       "planned": False, "at": _t(cbar)}
            state = "READY"
            if commit + 1 < len(after):
                ebar = after[commit + 1]
                entry = {"price": _r(_f(ebar, "open")), "at": _t(ebar), "rule": "the next bar's open"}
                state = "IN TRADE"
            else:
                plan["missing"].append("entry at the next bar's open")
    if voided:
        state = "VOID"
        plan["missing"] = [f"price went beyond the rule level {inv:,.2f}: the count is void"]
    if sl is not None and inv is not None and side * (sl - inv) < 0:
        state = "VOID"
        plan["missing"].append("the stop would lie beyond the count's rule level")
    if entry is None and trigger is not None:
        entry = {"price": trigger["price"], "at": None, "rule": "the next bar's open after the trigger", "planned": True}
    # the end of the correction: its extreme once the area is reached; before that the area's near edge (the first
    # touch - where the planned trigger sits)
    p4 = _f(extreme_bar, "low" if side > 0 else "high") if extreme_bar is not None else (
        (a["high"] if side > 0 else a["low"]) if a else None)
    ep = entry["price"] if entry else None
    proj = projections(tree, piv, p4, ep)
    plan["projections"] = proj
    ahead = [x for x in proj if not x["truncated"] and ep is not None and side * (x["price"] - ep) > 0]
    for i, name in enumerate(("t1", "t2", "t3")):
        plan[name] = dict(ahead[i]) if i < len(ahead) else None
    if state == "IN TRADE" and plan["t2"] and any(side * (_f(r, "high" if side > 0 else "low") - plan["t2"]["price"]) >= 0
                                                  for r in rows if entry and entry.get("at") and _t(r) >= entry["at"]):
        state = "DONE"
    if state == "IN TRADE" and sl is not None and any(side * (_f(r, "low" if side > 0 else "high") - sl) <= 0
                                                      for r in rows if entry and entry.get("at") and _t(r) > entry["at"]):
        state = "DONE"
        plan["missing"].append("the stop was reached")
    plan.update(state=state, trigger=trigger, entry=entry,
                sl=None if sl is None else {"price": sl, "points": _r(abs(ep - sl)) if ep is not None else None,
                                            "planned": state == "WATCH", "rule": "beyond the correction's extreme"
                                            + (f" by {buf:g}" if buf else "")})
    if plan["t1"] and plan["sl"] and plan["sl"]["points"]:
        plan["r_multiple"] = _r(plan["t1"]["points_from_entry"] / plan["sl"]["points"])
    plan["horizon_verdict"] = horizon_verdict(plan, settings, rows_of.get(tree["top_tf"]) or [])
    plan["option"] = option_block(plan, settings, symbol)
    # B7: a correction that may continue sideways - both cases are shown
    if a and reached_at is None and members:
        shallow = [m for m in members if m["kind"] == "retracement" and abs(m["price"] - ext) <= (a.get("tolerance") or 0)]
        if shallow:
            t = [x for x in projections(tree, piv, ext, None) if not x["truncated"] and side * (x["price"] - ext) > 0]
            plan["cases"].append({"case": "complete at its extreme so far", "at": _r(ext),
                                  "formula": shallow[0]["formula"], "t1": t[0] if t else None})
        plan["cases"].append({"case": "deeper / sideways into the area", "at": f"{a['low']:,.2f}-{a['high']:,.2f}",
                              "formula": a["line"], "t1": plan["t1"]})
    plan["state"] = state
    return plan


def horizon_verdict(plan: dict, settings: dict, daily: list) -> dict:
    """D2: a trade only when T1 lies within the owner's typical move and can finish within horizon_sessions (the
    average daily range of the recent sessions x the horizon); else 'context, not a trade' with the reason."""
    from ew_grade import setting
    tm, hs = setting(settings, "typical_move_points"), setting(settings, "horizon_sessions")
    t1 = plan.get("t1")
    if not t1 or t1.get("points_from_entry") is None:
        return {"verdict": "context, not a trade", "reason": "no first target"}
    pts = float(t1["points_from_entry"])
    recent = daily[-10:]
    adr = sum(_f(r, "high") - _f(r, "low") for r in recent) / len(recent) if recent else None
    reach = None if adr is None or not hs else adr * float(hs)
    if tm is not None and pts > float(tm):
        return {"verdict": "context, not a trade", "reason": f"T1 is {pts:,.0f} points, beyond the typical move "
                                                            f"{float(tm):,.0f}", "points": _r(pts), "reach": _r(reach)}
    if reach is not None and pts > reach:
        return {"verdict": "context, not a trade", "reason": f"T1 needs {pts:,.0f} points, more than {hs} sessions "
                                                            f"usually move ({reach:,.0f})", "points": _r(pts), "reach": _r(reach)}
    return {"verdict": "trade", "reason": f"T1 {pts:,.0f} points within the typical move and {hs} sessions",
            "points": _r(pts), "reach": _r(reach)}


def option_block(plan: dict, settings: dict, symbol: str | None) -> dict:
    """D7 (Bennett, owner OPT-FIT v2): a hedged net-credit structure only - long: bull put spread, short: bear call
    spread; the sold strike = the first strike beyond the stop; width = spread_width; expiry per the owner's rule;
    credit / max loss / breakeven need the option chain (the engine has none: 'chain not given')."""
    from ew_grade import setting
    side = plan.get("side")
    sl = (plan.get("sl") or {}).get("price")
    step = setting(settings, "strike_step")
    prov_step = False
    if step is None and symbol:
        step = STRIKE_STEPS.get(str(symbol).upper())
        prov_step = step is not None
    width = setting(settings, "spread_width")
    out = {"structure": None, "sold_strike": None, "bought_strike": None, "width": width, "expiry_rule":
           setting(settings, "expiry_rule"), "credit": "chain not given", "max_loss": "chain not given",
           "breakeven": "chain not given", "strike_step": step, "strike_step_provisional": prov_step}
    if side is None or sl is None:
        return out
    out["structure"] = "bull put spread" if side == "long" else "bear call spread"
    if step:
        import math
        k = math.floor(sl / step) * step if side == "long" else math.ceil(sl / step) * step
        if k == sl:
            k = k - step if side == "long" else k + step
        out["sold_strike"] = k
        if width:
            out["bought_strike"] = k - float(width) if side == "long" else k + float(width)
    return out


def confluence(plan: dict, rez: dict | None, sr: list, lines: list) -> str | None:
    """C5: what agrees inside the area of record, in one line: 'Area 25,1xx-25,1xx = Y = W + .236 retracement + REZ'."""
    a = plan.get("area")
    if not a:
        return None
    parts = [m["formula"] for m in a["members"]]
    if rez:
        parts.append(f"REZ {rez.get('timeframe')}")
    for lv in sr or []:
        if a["low"] - (a.get("tolerance") or 0) <= float(lv.get("price") or 0) <= a["high"] + (a.get("tolerance") or 0):
            parts.append(f"{lv.get('kind')} {float(lv['price']):,.2f}")
    return f"Area {a['low']:,.2f}-{a['high']:,.2f} = " + " + ".join(parts)
