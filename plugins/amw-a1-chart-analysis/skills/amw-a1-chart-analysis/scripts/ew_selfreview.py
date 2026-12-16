"""AMW-SELFREVIEW (owner-approved): the coded self-review of the chart reading (ew_chart_reading.readings).

The read is checked item by item as an examiner would, recomputing from the closed bars, then corrected, then checked
again (review -> fix -> re-review, at most Policy.review_fix_rounds fix rounds and Policy.review_rebuilds rebuilds). Every check only removes or corrects what the engine
already produced; none adds a trading rule, and every number is an existing Policy setting.

R1  Elliott rules: ew_rules.validate_count on the drawn count with its anchor prices. A rule FAIL drops that count; the
    next one of the engine's own ranked pool is drawn (ew_chart_reading._read with `drop`).
R2  Labels: each label sits on the bar whose high (a peak) / low (a trough) IS its price, and no bar between the labels
    before and after it goes beyond that price (the swing's true extreme); degree 0 plain, degree 1 in parentheses.
    A label off its extreme moves to the extreme candle (the same level in the read moves with it).
R6  Areas: on the plan's side and between the corrected leg's start and the last price; at least two kinds of member;
    edges = the lowest / highest member; width within Policy.cluster_tolerance x the corrected leg. Zones (the plan's
    zones and the REZ): FRESH on the closed bars (market.zone_state), STRONG (ew_plan.strong) when the swings are given,
    one candle (owner ZONE-1C, Policy.zone_span), the REZ on the plan's side inside the area. A failing one is removed.
R4/R5 Plan consistency: Invalid on the far side of price from the plan's side, Decides not beyond Invalid, Next on the
    plan's side, the same side on every timeframe, READY only with every step recomputed on the closed bars (area
    reached, the correction's pattern / divergence / speed, the commitment candle). A failure makes the plan WAIT with
    the reason named.
R9  Chart lint of what the plan drawing shows: no structure tags, no two labels on one bar of one chart, the levels the
    read states (the plan's Invalid, the trend note's deciding level) equal the levels drawn. A failure redraws or drops.
R10 Nothing invented: every stated level traces to a bar price or a computed measurement (the count's book levels, the
    retracements between the read's own points, the area's `basis`). An untraceable level is removed.

The report card (grade / summary / the CLI) measures past reads forward with ew_track's crossing rule; it never changes
a rule. Closed bars only; no look-ahead (the review sees only the bars the read was made from); no clock logic.
"""
from __future__ import annotations

import copy
import json
import sys
from types import SimpleNamespace

STRUCTURE_TAGS = frozenset({"HH", "HL", "LH", "LL", "EQH", "EQL", "SH", "SL", "BOS", "CHOCH", "MSS"})
EPS = 0.006                                               # price equality after rounding to the paise (2 decimals)


# --- helpers ----------------------------------------------------------------------------------------------------------

def _f(r, k):
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _t(r):
    return int(r["t"] if isinstance(r, dict) else r.t)


def _eq(a, b) -> bool:
    return a is not None and b is not None and abs(round(float(a), 2) - round(float(b), 2)) < EPS


def _q1(plan: dict | None) -> int:
    return {"up": 1, "down": -1}.get((plan or {}).get("side"), 0)


def _step(rows: list) -> int:
    ts = sorted(_t(r) for r in rows)
    gaps = sorted(b - a for a, b in zip(ts, ts[1:]) if b > a)
    return gaps[len(gaps) // 2] if gaps else 0


def top_of(read: dict, rows_by_tf: dict) -> str | None:
    """The timeframe whose reading holds the one count (its own anchors and labels), the largest such."""
    tfs = [tf for tf, r in read.items() if isinstance(r, dict) and r.get("_anchors") and r.get("labels")]
    if not tfs:
        return None
    return max(tfs, key=lambda tf: (_step(rows_by_tf.get(tf) or []), str(tf)))


def _finest(rows_by_tf: dict) -> list:
    tfs = [tf for tf, rows in rows_by_tf.items() if rows]
    if not tfs:
        return []
    return rows_by_tf[min(tfs, key=lambda tf: (_step(rows_by_tf[tf]) or 10 ** 12, str(tf)))]


def _live(rows_by_tf: dict, tf: str) -> list:
    """This timeframe's closed bars and, after its last one, the smallest timeframe's closed bars (as readings())."""
    own = list(rows_by_tf.get(tf) or [])
    fine = _finest(rows_by_tf)
    if not own:
        return list(fine)
    return own + [r for r in fine if _t(r) > _t(own[-1])]


def _last(rows_by_tf: dict) -> float | None:
    rows = [r for rs in rows_by_tf.values() for r in rs or []]
    if not rows:
        return None
    return _f(max(rows, key=_t), "close")


def _finding(fid: str, item: str, wrong: str, correct: str, rule: str, fix: dict) -> dict:
    return {"id": fid, "item": item, "wrong": wrong, "correct": correct, "rule": rule, "fix": fix}


def _core(label: str) -> str:
    return str(label).rstrip("?").strip("()").strip()


# --- R1 ---------------------------------------------------------------------------------------------------------------

def rule_failures(pattern: str, anchors: list, policy, *, complete: bool) -> list[str]:
    """The book rule IDs a count fails (ew_rules.validate_count). A count whose last wave is still forming is judged with
    the incomplete-wave rules (complete=False) and its last anchor is provisional (the wave's extreme so far): a rule
    that fails now but holds once that wave goes further in its own direction (e.g. a forming 5 not yet beyond 3) is not
    a failure yet; one that still fails there (e.g. a forming 4 already inside 1's territory) is. The extension is the
    count's own span (no new number). Raises ValueError for anchors the rules cannot read."""
    from ew_rules import FAIL, rule_id, validate_count
    a = [(int(t), float(p)) for t, p in anchors]
    d = 1 if a[1][1] > a[0][1] else -1

    def failed(points):
        got = validate_count({"pattern": pattern, "direction": d, "anchors": [(t, p, t) for t, p in points]}, policy,
                             complete=complete)
        return {k for k, v in got["rules"].items() if v == FAIL}
    now = failed(a)
    if complete or not now or len(a) < 2:
        return list(dict.fromkeys(rule_id(pattern, k) for k in sorted(now)))
    leg = 1 if a[-1][1] > a[-2][1] else -1
    span = max(p for _, p in a) - min(p for _, p in a)
    later = failed(a[:-1] + [(a[-1][0], a[-1][1] + leg * span)])
    return list(dict.fromkeys(rule_id(pattern, k) for k in sorted(now & later)))


SUB_FORMS = {"i": ("impulse", "leading", "ending"), "a": ("zigzag", "flat", "triangle", "triangle_running"),
             "w": ("double_zigzag", "double_three", "triple_zigzag", "triple_three")}


def check_rules(read: dict, top_tf: str | None, policy) -> list[dict]:
    """R1: the drawn count (pattern + anchors) and each chart's degree-1 sub-count re-run through the rules, the forming
    last wave with the incomplete-wave rules. A main-count FAIL drops that count (the next of the ranked pool is drawn);
    a sub-count that fails under every form its letters can name drops only the sub-count."""
    from ew_rules import PATTERNS, expected_anchors
    r = read.get(top_tf) if top_tf else None
    if not r:
        return []
    out = []
    a = r.get("_anchors") or []
    wave = r.get("wave") or {}
    pattern = wave.get("pattern")
    if len(a) >= 2 and pattern in PATTERNS:
        prices = "-".join(f"{float(p):.2f}" for _, p in a)
        try:
            failed = rule_failures(pattern, a, policy, complete=wave.get("state") == "complete")
        except ValueError as exc:
            failed = [str(exc)]
        if failed:
            out.append(_finding("R1", f"count {top_tf}", f"{pattern} {prices} fails {', '.join(failed)}",
                                "the next count of the ranked list that passes every rule",
                                "R1 Elliott rules " + ", ".join(failed), {"kind": "drop_count", "tf": top_tf}))
    if len(a) >= 2:
        origin = (int(a[-2][0]), float(a[-2][1]))
        for tf, rr in read.items():
            if not isinstance(rr, dict):
                continue
            sub = sorted((x for x in rr.get("labels") or [] if x.get("degree") == 1), key=lambda x: int(x["t"]))
            if len(sub) < 2:
                continue
            forms = SUB_FORMS.get(_core(sub[0]["label"]), ())
            pts = [origin] + [(int(x.get("t_live") or x["t"]), float(x["price"])) for x in sub]
            if not forms or any(b[0] <= q[0] for q, b in zip(pts, pts[1:])):
                continue                                  # letters naming no form, or a label not after the one before
            closed = not str(sub[-1]["label"]).endswith("?")
            why = []
            for form in forms:
                try:
                    bad = rule_failures(form, pts, policy, complete=closed and len(pts) >= expected_anchors(form))
                except ValueError:
                    bad = ["anchors"]
                if not bad:
                    why = []
                    break
                why.append(f"{form} {', '.join(bad)}")
            if why:
                text = " ".join(str(x["label"]) for x in sub)
                out.append(_finding("R1", f"sub-count {tf}", f"{text} fails as " + "; ".join(why),
                                    "the sub-count not drawn (the main count stays)", "R1 Elliott rules (degree 1)",
                                    {"kind": "drop_labels", "tf": tf, "degree": 1, "g": None}))
    return out


# --- R2 ---------------------------------------------------------------------------------------------------------------

def _groups(r: dict, degree: int) -> list[list[dict]]:
    out: dict = {}
    for x in r.get("labels") or []:
        if x.get("degree") == degree:
            out.setdefault(x.get("g", 0) if degree == 0 else 0, []).append(x)
    return [sorted(g, key=lambda x: int(x["t"])) for g in out.values()]


def _extreme_label(g: list[dict], k: int, rows: list, origin: tuple | None) -> dict | None:
    """None when label k of group g is on its swing's true extreme; else {"t", "price", "had"} of that extreme."""
    x = g[k]
    if x.get("t_live") is not None:
        return None                                       # drawn on the chart's last bar for a later price: not native
    t, p = int(x["t"]), float(x["price"])
    bar = next((b for b in rows if _t(b) == t), None)
    if bar is None:
        return None                                       # not a bar of this chart (a larger chart's label)
    prev = g[k - 1] if k > 0 else ({"t": origin[0], "price": origin[1]} if origin else None)
    nxt = g[k + 1] if k + 1 < len(g) else None
    ref = prev or nxt
    if ref is None:
        return None
    peak = p > float(ref["price"]) if prev is not None else p > float(nxt["price"])
    key = "high" if peak else "low"
    sgn = 1 if peak else -1
    lo_t = int(prev["t"]) if prev is not None else t - 1
    win = [b for b in rows if lo_t < _t(b) and (nxt is None or _t(b) < int(nxt["t"]))]
    if prev is not None:
        # the swing ends where price goes beyond the label before it the other way (a new swing has begun there)
        other = "low" if peak else "high"
        end = next((_t(b) for b in win if _t(b) > t and -sgn * (_f(b, other) - float(prev["price"])) > 0), None)
        if end is not None:
            win = [b for b in win if _t(b) < end]
    if not win:
        return None
    best = max(win, key=lambda b: (sgn * _f(b, key), -_t(b)))
    on_bar = _eq(_f(bar, key), p)
    if on_bar and sgn * (_f(best, key) - p) <= EPS:
        return None
    return {"t": _t(best), "price": round(_f(best, key), 2), "had": (t, p), "side": key}


def check_labels(read: dict, rows_by_tf: dict, top_tf: str | None) -> list[dict]:
    """R2: true extremes (degree 0 on the count's own chart, degree 1 on every chart where they are its own bars) and
    one notation per degree."""
    out = []
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        rows = rows_by_tf.get(tf) or []
        anchors = r.get("_anchors") or (read.get(top_tf) or {}).get("_anchors") or []
        for degree in (0, 1):
            if degree == 0 and tf != top_tf:
                continue                                  # the one count's degree 0 is checked on its own chart
            for g in _groups(r, degree):
                origin = None
                if degree == 0 and anchors and g and any(_eq(g[0]["price"], a[1]) and int(g[0]["t"]) == int(a[0])
                                                         for a in anchors[1:2]):
                    origin = (int(anchors[0][0]), float(anchors[0][1]))
                elif degree == 1 and len(anchors) >= 2:
                    origin = (int(anchors[-2][0]), float(anchors[-2][1]))
                for k in range(len(g)):
                    got = _extreme_label(g, k, rows, origin)
                    if got is None:
                        continue
                    x = g[k]
                    out.append(_finding("R2", f"label {x['label']} {tf}",
                                        f"at {got['had'][1]:.2f}, not the swing's true {got['side']}",
                                        f"at the {got['side']} {got['price']:.2f} (bar {got['t']})",
                                        "R2 label at the true bar high / low",
                                        {"kind": "move_label", "tf": tf, "degree": degree, "label": x["label"],
                                         "old": [int(x["t"]), float(x["price"])], "new": [got["t"], got["price"]]}))
        for x in r.get("labels") or []:
            text = str(x.get("label") or "")
            minor = text.startswith("(")
            if (x.get("degree") == 0 and minor) or (x.get("degree") == 1 and not minor):
                import ew_chart_reading as CR
                fixed = _core(text) if x.get("degree") == 0 else CR.minor(_core(text))
                fixed += "?" if text.endswith("?") else ""
                out.append(_finding("R2", f"label {text} {tf}", f"degree {x.get('degree')} written {text}",
                                    f"written {fixed}", "R2 one notation per degree",
                                    {"kind": "notation", "tf": tf, "t": int(x["t"]), "label": text, "new": fixed}))
    return out


# --- R6 ---------------------------------------------------------------------------------------------------------------

def _zone_findings(z: dict, tf: str, where: str, rows_by_tf: dict, swings_by_tf: dict | None, policy, q1: int,
                   running: dict | None, band: tuple | None) -> list[str]:
    """What is wrong with one zone (empty = nothing)."""
    from market import zone_state
    import ew_plan as EP
    bad = []
    rows = rows_by_tf.get(tf) or []
    base_t = (z.get("base") or [z.get("formed")])[0]
    o = next((b for b in rows if _t(b) == int(base_t)), None) if base_t is not None else None
    if o is None:
        bad.append("origin candle not on the chart")
    else:
        lo, hi = (_f(o, "low"), _f(o, "high")) if policy.zone_span == "wick" else \
            (min(_f(o, "open"), _f(o, "close")), max(_f(o, "open"), _f(o, "close")))
        if not (_eq(lo, z["low"]) and _eq(hi, z["high"])):
            bad.append("not one candle")
    try:
        st = zone_state(SimpleNamespace(**{k: z[k] for k in ("side", "low", "high", "proximal", "distal", "confirmed")}),
                        [SimpleNamespace(**b) if isinstance(b, dict) else b for b in _live(rows_by_tf, tf)])
        if st["state"] != "FRESH":
            bad.append(f"not fresh ({st['state'].lower()})")
    except (KeyError, TypeError, ValueError):
        bad.append("state not readable")
    if swings_by_tf is not None and tf in swings_by_tf and not EP.strong(z, swings_by_tf[tf], running):
        bad.append("not strong")
    if where == "rez":
        if z.get("side") != q1:
            bad.append("not on the plan's side")
        if band is not None and (z["low"] < band[0] - EPS or z["high"] > band[1] + EPS):
            bad.append("outside the area")
    return bad


def check_areas(read: dict, rows_by_tf: dict, policy, top_tf: str | None, swings_by_tf: dict | None = None) -> list[dict]:
    """R6 on every timeframe's area, the plan's zones and its REZ."""
    out = []
    plan = (read.get(top_tf) or {}).get("plan") if top_tf else None
    q1 = _q1(plan)
    last = _last(rows_by_tf)
    if not q1 or last is None:
        return out
    side = "demand" if q1 > 0 else "supply"
    seen = set()
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        area = r.get("area")
        if not area or id(area) in seen:
            continue
        seen.add(id(area))
        bad = []
        if area.get("side") != side:
            bad.append(f"{area.get('side')} on a {plan['side']} plan")
        if q1 * (last - float(area["high" if q1 > 0 else "low"])) <= 0:
            bad.append("not on the trend side of price")
        leg = area.get("leg")
        if leg:
            if q1 * (float(area["low" if q1 > 0 else "high"]) - float(leg["start"])) <= 0:
                bad.append("beyond the corrected leg's start")
            if policy.cluster_tolerance is not None:
                limit = float(policy.cluster_tolerance) * abs(float(leg["end"]) - float(leg["start"]))
                if float(area["high"]) - float(area["low"]) > limit + EPS:
                    bad.append(f"width {float(area['high']) - float(area['low']):.2f} over {limit:.2f}")
        basis = area.get("basis")
        if basis is not None:
            prices = [float(m["price"]) for m in basis]
            if len({m["kind"] for m in basis}) < 2:
                bad.append("fewer than two kinds of measurement")
            if not prices or not (_eq(min(prices), area["low"]) and _eq(max(prices), area["high"])):
                bad.append("edges are not its members")
        if bad:
            out.append(_finding("R6", f"area {tf}", f"{area['low']:.2f}-{area['high']:.2f}: " + "; ".join(bad),
                                "no area", "R6 area on the trend side, from agreeing measurements",
                                {"kind": "drop_area", "tf": tf}))
    if not plan:
        return out
    leg = plan.get("leg")
    running = None if (read.get(top_tf) or {}).get("_done") or not leg else {"side": q1, "start_t": leg["end_t"]}
    for tf, zs in (plan.get("zones") or {}).items():
        for z in zs or []:
            bad = _zone_findings(z, tf, "zone", rows_by_tf, swings_by_tf, policy, q1,
                                 running if tf == plan.get("timeframe") else None, None)
            if bad:
                out.append(_finding("R6", f"zone {tf}", f"{z['low']:.2f}-{z['high']:.2f}: " + "; ".join(bad),
                                    "not shown", "R6 zones FRESH and STRONG, one candle",
                                    {"kind": "drop_zone", "tf": tf, "formed": z.get("formed"), "side": z.get("side"),
                                     "low": z.get("low"), "high": z.get("high")}))
    rez = plan.get("rez")
    area = plan.get("area")
    if rez:
        band = None
        if area:
            lo, hi = area["low"], area["high"]
            rule = plan.get("invalid")
            if rule is not None:
                lo, hi = (min(lo, rule), hi) if q1 > 0 else (lo, max(hi, rule))
            band = (lo, hi)
        tf = rez.get("tf") or plan.get("timeframe")
        bad = _zone_findings(rez, tf, "rez", rows_by_tf, swings_by_tf, policy, q1,
                             running if tf == plan.get("timeframe") else None, band)
        if not area:
            bad.append("no area")
        if bad:
            out.append(_finding("R6", f"REZ {tf}", f"{rez['low']:.2f}-{rez['high']:.2f}: " + "; ".join(bad),
                                "no REZ (the whole area is used)", "R6 one REZ inside the area",
                                {"kind": "drop_rez"}))
    return out


# --- R4 / R5 ----------------------------------------------------------------------------------------------------------

def _wait_reason(plan: dict, why: str) -> bool:
    return why in ((plan.get("q4") or {}).get("missing") or [])


def check_plan(read: dict, rows_by_tf: dict, policy, top_tf: str | None) -> list[dict]:
    """R4 / R5: sides of Invalid, Decides and Next; one side on every timeframe; READY recomputed step by step."""
    out = []
    top = read.get(top_tf) if top_tf else None
    plan = (top or {}).get("plan")
    if not plan or "q4" not in plan:
        return out
    status = plan["q4"].get("status")
    if status == "NO_TRADE":
        return out                                        # the plan already ended (a close beyond its rule level)
    q1 = _q1(plan)
    last = _last(rows_by_tf)
    if not q1 or last is None:
        return out
    word = plan["side"]

    def wait(why: str, item: str, wrong: str, rule: str):
        if not _wait_reason(plan, why):
            out.append(_finding("R4" if "Q1" in rule or "timeframe" in rule else "R5", item, wrong, f"WAIT: {why}",
                                rule, {"kind": "plan_wait", "why": why}))
    inv = plan.get("invalid")
    if inv is not None and q1 * (last - float(inv)) <= 0:
        wait("Invalid on the wrong side of price", "Invalid", f"{float(inv):.2f} vs price {last:.2f} on a {word} plan",
             "R5 levels on the correct side")
    pinv = plan.get("plan_invalidation")
    if pinv is not None and q1 * (last - float(pinv)) <= 0:
        wait("the corrected leg's start is on the wrong side of price", "leg start",
             f"{float(pinv):.2f} vs price {last:.2f} on a {word} plan", "R5 levels on the correct side")
    dec = (top or {}).get("deciding_level")
    if dec is not None and inv is not None and q1 * (float(inv) - float(dec)) > 0:
        wait("Decides beyond Invalid", "Decides", f"{float(dec):.2f} beyond Invalid {float(inv):.2f}",
             "R5 levels on the correct side")
    bad_next = [x for x in plan.get("next") or [] if q1 * (float(x) - last) <= 0]
    if bad_next:
        wait("a next level on the wrong side of price", "Next",
             ", ".join(f"{float(x):.2f}" for x in bad_next) + f" vs price {last:.2f} on a {word} plan",
             "R5 levels on the correct side")
    side = "demand" if q1 > 0 else "supply"
    for tf, r in read.items():
        if not isinstance(r, dict) or r.get("plan") is None:
            continue
        other = r["plan"]
        if other.get("side") != word or (r.get("trend") not in (None, word)) or \
                ((r.get("area") or {}).get("side") not in (None, side)):
            wait("the timeframes contradict", f"timeframe {tf}",
                 f"trend {r.get('trend')}, plan {other.get('side')}, area {(r.get('area') or {}).get('side')}",
                 "R4 one Q1 side on every timeframe")
    if status == "READY":
        for why in ready_missing(plan, rows_by_tf, policy, q1):
            wait(why, "READY", f"READY without: {why}", "R5 READY only with every step")
    return out


def ready_missing(plan: dict, rows_by_tf: dict, policy, q1: int) -> list[str]:
    """Each step of READY (ew_plan P3-P6) recomputed on the closed bars; the ones that do not hold."""
    miss = []
    area = plan.get("area")
    if not area:
        return ["no area"]
    since = plan.get("since_t")
    rows_plan = _live(rows_by_tf, plan.get("timeframe"))
    reached = any((_f(r, "low") <= area["high"]) if q1 > 0 else (_f(r, "high") >= area["low"])
                  for r in rows_plan if since is None or _t(r) > int(since))
    if not reached:
        miss.append("price has not reached the area")
    weak = plan.get("weakening") or {}
    if not weak.get("pattern"):
        miss.append("correction pattern not near completion")
    if weak.get("divergence") is False:
        miss.append("no RSI divergence")
    if weak.get("slower") is False:
        miss.append("correction not slower than the leg it corrects")
    band = plan.get("rez") or area
    trig = _live(rows_by_tf, plan.get("trigger_timeframe"))
    word = "up" if q1 > 0 else "down"
    if not trig:
        miss.append(f"no commitment candle closing {word} out of the area yet")
        return miss
    b = trig[-1]
    rng = _f(b, "high") - _f(b, "low")
    body = q1 * (_f(b, "close") - _f(b, "open"))
    out_of = _f(b, "close") > band["high"] if q1 > 0 else _f(b, "close") < band["low"]
    touched = any((_f(r, "low") <= band["high"]) if q1 > 0 else (_f(r, "high") >= band["low"])
                  for r in trig if since is None or _t(r) > int(since))
    if not (touched and body > 0 and rng > 0 and body >= float(policy.commitment_body_share) * rng and out_of):
        miss.append(f"no commitment candle closing {word} out of the area yet")
    return miss


# --- R9 ---------------------------------------------------------------------------------------------------------------

def _note_level(note: str | None) -> float | None:
    if not note or "decides " not in note:
        return None
    try:
        return float(note.split("decides ")[1].split()[0].rstrip(",;"))
    except (IndexError, ValueError):
        return None


def _note_with(note: str | None, value: float) -> str | None:
    """The trend note with its "decides" level replaced by `value` (the rest of the words unchanged)."""
    if not note or "decides " not in note:
        return note
    head, tail = note.split("decides ", 1)
    rest = tail.split(None, 1)
    return f"{head}decides {float(value):.2f}" + ("" if len(rest) < 2 else " " + rest[1])


def check_lint(read: dict, top_tf: str | None) -> list[dict]:
    """R9 on what the plan drawing shows: labels without structure tags, one label per bar per chart, the stated
    levels equal the drawn ones."""
    out = []
    plan = (read.get(top_tf) or {}).get("plan") if top_tf else None
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        labels = r.get("labels") or []
        for x in labels:
            if str(x.get("label") or "").strip("()?[] ").upper() in STRUCTURE_TAGS:
                out.append(_finding("R9", f"label {x['label']} {tf}", "a structure tag among the count labels",
                                    "not drawn", "R9 no structure tags",
                                    {"kind": "drop_labels", "tf": tf, "degree": x.get("degree"), "g": x.get("g")}))
        by_t: dict = {}
        for x in labels:
            by_t.setdefault(int(x["t"]), []).append(x)
        for t, on_bar in by_t.items():
            sides = [_label_side(x, labels) for x in on_bar]
            # a peak label (drawn above its bar) and a trough label (below it) on one bar do not overlap; a label
            # without a neighbour to tell its side overlaps any other label there
            xs = [x for i, x in enumerate(on_bar) if any(j != i and (sides[i] == sides[j] or 0 in (sides[i], sides[j]))
                                                         for j in range(len(on_bar)))]
            if len(xs) < 2:
                continue
            zero = [x for x in xs if x.get("degree") == 0]
            parent = max((x for x in labels if x.get("degree") == 0), key=lambda x: int(x["t"]), default=None)
            if len(zero) == 1 and zero[0] is parent and len(xs) > 1:
                # a degree-1 wave ending on its parent wave's own end so far (e.g. (iii) at the forming C's extreme):
                # both are drawn, the degree-1 label beside the parent's - never dropped
                for x in xs:
                    if x.get("degree") == 1 and x.get("beside") != parent["label"]:
                        out.append(_finding("R9", f"labels {x['label']} / {parent['label']} {tf}",
                                            "two labels on one bar", f"{x['label']} drawn beside {parent['label']}",
                                            "R9 no label over another label",
                                            {"kind": "beside", "tf": tf, "t": t, "label": x["label"],
                                             "parent": parent["label"]}))
                continue
            live = [x for x in xs if x.get("t_live") is not None]
            if live:
                # a label drawn on this chart's last bar for a price made after it: that provisional mark gives way
                drop = live[-1]
                fx = {"kind": "drop_label", "tf": tf, "t": t, "label": drop["label"]}
            else:
                drop = max(xs, key=lambda x: (x.get("degree", 0), -int(x.get("g") or 0)))
                if all(x.get("degree") == drop.get("degree") for x in xs):
                    drop = min(xs, key=lambda x: int(x.get("g") or 0))  # the larger structure's group gives way
                fx = {"kind": "drop_labels", "tf": tf, "degree": drop.get("degree"), "g": drop.get("g")}
            out.append(_finding("R9", f"labels {' / '.join(str(x['label']) for x in xs)} {tf}",
                                "two labels on one bar", f"{drop['label']} not drawn",
                                "R9 no label over another label", fx))
        if plan is not None and r.get("plan") is not None and not _eq(r.get("invalidation"), plan.get("invalid")) \
                and not (r.get("invalidation") is None and plan.get("invalid") is None):
            out.append(_finding("R9", f"Invalid {tf}", f"drawn {r.get('invalidation')}, plan {plan.get('invalid')}",
                                f"drawn {plan.get('invalid')}", "R9 the note's levels equal the chart's",
                                {"kind": "set_level", "tf": tf, "field": "invalidation", "value": plan.get("invalid")}))
        lvl = _note_level(r.get("q1_note"))
        rec = r.get("deciding_level")
        if lvl is not None and rec is None:
            out.append(_finding("R9", f"Decides {tf}", f"note decides {lvl:.2f}, none drawn", f"drawn {lvl:.2f}",
                                "R9 the note's levels equal the chart's",
                                {"kind": "set_level", "tf": tf, "field": "deciding_level", "value": lvl}))
        elif lvl is not None and not _eq(lvl, rec):
            # the trend note (the summary line's first part) names the price structure's turning swing while the
            # chart draws the reading's deciding level of record (e.g. the margin between two counts): one level only
            out.append(_finding("R9", f"trend note {tf}", f"note decides {lvl:.2f}, chart Decides {float(rec):.2f}",
                                f"note decides {float(rec):.2f}", "R9 the note's levels equal the chart's",
                                {"kind": "note_level", "tf": tf, "value": round(float(rec), 2)}))
    return out


def _label_side(x: dict, labels: list) -> int:
    """+1 a peak label (drawn above its bar), -1 a trough label: against the label before it of the same degree and
    group (the first one against the label after it)."""
    seq = sorted((y for y in labels if y.get("degree") == x.get("degree") and y.get("g") == x.get("g")),
                 key=lambda y: (int(y.get("t_live") or y["t"]), int(y["t"])))
    k = next((i for i, y in enumerate(seq) if y is x), None)
    if k is None or len(seq) < 2:
        return 0
    ref = seq[k - 1] if k > 0 else seq[k + 1]
    up = float(x["price"]) > float(ref["price"])
    return (1 if up else -1) if k > 0 else (-1 if float(x["price"]) < float(ref["price"]) else 1)


# --- R10 --------------------------------------------------------------------------------------------------------------

def _bar_prices(rows_by_tf: dict) -> set:
    return {round(_f(b, k), 2) for rows in rows_by_tf.values() for b in rows or [] for k in ("open", "high", "low", "close")}


def measurements(read: dict, rows_by_tf: dict, policy, top_tf: str | None) -> set:
    """Every computed level the read may state: the count's book levels (each prefix of its anchors, the last one also
    at the extremes reached since), the new move's book levels, Policy.prior_retracements between the read's own points
    (anchors, the correction's end, the corrected legs)."""
    from ew_engine import count_levels
    top = read.get(top_tf) or {}
    a = [(int(t), float(p)) for t, p in top.get("_anchors") or []]
    pattern = (top.get("wave") or {}).get("pattern")
    out: set = set()

    def levels(pat, d, anchors):
        try:
            for lv in count_levels({"pattern": pat, "direction": d, "anchors": [(t, p, t) for t, p in anchors]}, policy):
                if lv.get("price") is not None:
                    out.add(round(float(lv["price"]), 2))
        except Exception:  # noqa: BLE001, S110 - a form without book levels adds none
            pass
    rows = _live(rows_by_tf, top_tf) if top_tf else []
    points = [p for _, p in a]
    if pattern and len(a) >= 2:
        d = 1 if a[1][1] > a[0][1] else -1
        for k in range(2, len(a) + 1):
            levels(pattern, d, a[:k])
        for k in range(2, len(a)):
            after = [r for r in rows if _t(r) > a[k - 1][0]]
            for key in ("high", "low"):
                if after:
                    b = max(after, key=lambda r: _f(r, key)) if key == "high" else min(after, key=lambda r: _f(r, key))
                    levels(pattern, d, a[:k] + [(_t(b), _f(b, key))])
                    points.append(_f(b, key))
    move = top.get("_move")
    mp = ((top.get("new_move") or {}).get("pattern"))
    if move and mp:
        ma = [(int(t), float(p)) for t, p in move[0]]
        q1 = 1 if (top.get("trend") == "up") else -1
        levels(mp, q1, ma)
        levels(mp, q1, ma[:-1])
        points += [p for _, p in ma]
    if top.get("_end"):
        points.append(float(top["_end"][1]))
    for r in read.values():
        if isinstance(r, dict):
            for src in ((r.get("area") or {}).get("leg"), ((r.get("plan") or {}).get("leg"))):
                if src:
                    points += [float(src["start"]), float(src["end"])]
    pts = sorted(set(round(p, 2) for p in points))
    for s in pts:
        for e in pts:
            if s != e:
                for rr in policy.prior_retracements:
                    out.add(round(e - (e - s) * float(rr), 2))
    return out


def check_traced(read: dict, rows_by_tf: dict, policy, top_tf: str | None) -> list[dict]:
    """R10: every stated level traces to a bar price or a computed measurement."""
    bars = sorted(_bar_prices(rows_by_tf))
    pool = sorted(set(bars) | measurements(read, rows_by_tf, policy, top_tf))

    def near(x, xs):
        from bisect import bisect_left
        x = round(float(x), 2)
        i = bisect_left(xs, x - EPS)
        return i < len(xs) and abs(xs[i] - x) < EPS

    def ok(x):
        return near(x, pool)
    out = []
    seen = set()
    top = read.get(top_tf) or {}
    for field in ("invalidation", "count_invalidation", "deciding_level"):
        x = top.get(field)
        if x is not None and not ok(x):
            out.append(_finding("R10", f"{field} {top_tf}", f"{float(x):.2f} traces to no bar or measurement",
                                "removed", "R10 nothing invented", {"kind": "drop_level", "field": field, "value": x}))
            seen.add((field, round(float(x), 2)))
    for x in top.get("next") or []:
        if not ok(x):
            out.append(_finding("R10", f"next {top_tf}", f"{float(x):.2f} traces to no bar or measurement",
                                "removed", "R10 nothing invented", {"kind": "drop_level", "field": "next", "value": x}))
    plan = top.get("plan") or {}
    for field in ("invalid", "plan_invalidation"):
        x = plan.get(field)
        if x is not None and not ok(x) and ("invalidation", round(float(x), 2)) not in seen:
            out.append(_finding("R10", f"plan {field}", f"{float(x):.2f} traces to no bar or measurement", "removed",
                                "R10 nothing invented", {"kind": "drop_plan_level", "field": field}))
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        for x in r.get("labels") or []:
            if not near(x["price"], bars):
                out.append(_finding("R10", f"label {x['label']} {tf}", f"{float(x['price']):.2f} is no bar price",
                                    "not drawn", "R10 nothing invented",
                                    {"kind": "drop_labels", "tf": tf, "degree": x.get("degree"), "g": x.get("g")}))
        area = r.get("area")
        for m in (area or {}).get("basis") or []:
            kind, p = m.get("kind"), float(m["price"])
            good = kind == "channel" or (kind in ("swing", "zone", "fourth_wave") and near(p, bars)) or \
                (kind in ("retracement", "projection") and ok(p))
            if not good:
                out.append(_finding("R10", f"area {tf}", f"member {kind} {p:.2f} traces to nothing", "no area",
                                    "R10 nothing invented", {"kind": "drop_area", "tf": tf}))
                break
    return out


# --- review / fix -----------------------------------------------------------------------------------------------------

def review(read: dict, rows_by_tf: dict, policy, *, swings_by_tf: dict | None = None, top_tf: str | None = None) -> dict:
    """{verdict: PASS | FIX, findings: [{id, item, wrong, correct, rule, fix}]} - R1, R2, R6, R4 / R5, R9, R10 on the
    read, recomputed from `rows_by_tf` (each timeframe's own closed bars the read was made from)."""
    top_tf = top_tf or top_of(read, rows_by_tf)
    findings = []
    for check in (lambda: check_rules(read, top_tf, policy),
                  lambda: check_labels(read, rows_by_tf, top_tf),
                  lambda: check_areas(read, rows_by_tf, policy, top_tf, swings_by_tf),
                  lambda: check_plan(read, rows_by_tf, policy, top_tf),
                  lambda: check_lint(read, top_tf),
                  lambda: check_traced(read, rows_by_tf, policy, top_tf)):
        findings += check()
    return {"verdict": "FIX" if findings else "PASS", "findings": findings}


def _sync_plan(read: dict, plan: dict | None) -> None:
    if not plan:
        return
    for r in read.values():
        if isinstance(r, dict) and r.get("plan") is not None:
            r["plan"] = plan
            if "q4" in plan:
                r["commitment"] = plan["q4"]["text"]


def _wait(plan: dict, why: str) -> None:
    q = dict(plan.get("q4") or {})
    if q.get("status") == "NO_TRADE":
        return
    missing = list(q.get("missing") or [])
    if why not in missing:
        missing.append(why)
    q.update(status="WAIT", missing=missing, text="WAIT: " + "; ".join(missing))
    plan["q4"] = q
    plan["commitment"] = dict(plan.get("commitment") or {}, text=q["text"])


def fix(read: dict, findings: list[dict], *, ctx: dict | None = None, rebuild=None) -> dict:
    """The corrected read (a copy; the input is never changed). See _fix."""
    return _fix(read, findings, ctx or {}, rebuild)[0]


def _fix(read: dict, findings: list[dict], ctx: dict, rebuild) -> tuple[dict, dict, list[str]]:
    """Apply each finding's correction. R1 (a count failing a rule) rebuilds the whole read without that count, so the
    other findings of this pass are left to the re-review. Returns (read, ctx, the findings fixed)."""
    drops = [f for f in findings if f["fix"]["kind"] == "drop_count"]
    if drops and rebuild is not None:
        keys = {}
        for f in drops:
            k = (ctx.get("key_of") or {}).get(f["fix"]["tf"])
            if k is not None:
                keys.setdefault(f["fix"]["tf"], set()).add(k)
        if keys:
            new, nctx = rebuild(keys)
            return new, nctx, [_tag(f) for f in drops]
    out = copy.deepcopy(read)
    top_tf = ctx.get("top_tf") or top_of(out, ctx.get("rows_of") or {})
    top = out.get(top_tf) or {}
    plan = top.get("plan")
    done = []
    for f in findings:
        fx = f["fix"]
        kind = fx["kind"]
        if kind == "move_label":
            (ot, op), (nt, np_) = fx["old"], fx["new"]
            for tf, r in out.items():
                if not isinstance(r, dict):
                    continue
                for x in r.get("labels") or []:
                    if fx["degree"] == 1 and tf != fx["tf"]:
                        break                             # a degree-1 label is each chart's own
                    if x.get("degree") == fx["degree"] and x["label"] == fx["label"] and _eq(x["price"], op) and \
                            (tf != fx["tf"] or int(x["t"]) == int(ot)):
                        x["price"] = float(np_)
                        if tf == fx["tf"] or x.get("t_live") is None and int(x["t"]) == int(ot):
                            x["t"] = int(nt)
            if fx["degree"] == 0 and top.get("_anchors"):
                top["_anchors"] = [(int(nt), float(np_)) if int(t) == int(ot) and _eq(p, op) else (t, p)
                                   for t, p in top["_anchors"]]
            for r in out.values():
                if isinstance(r, dict):
                    for field in ("invalidation", "count_invalidation", "deciding_level"):
                        if _eq(r.get(field), op):
                            r[field] = round(float(np_), 2)
            if plan is not None and _eq(plan.get("invalid"), op):
                plan["invalid"] = round(float(np_), 2)
        elif kind == "notation":
            for x in (out.get(fx["tf"]) or {}).get("labels") or []:
                if int(x["t"]) == fx["t"] and x["label"] == fx["label"]:
                    x["label"] = fx["new"]
        elif kind == "drop_area":
            r = out.get(fx["tf"]) or {}
            r["area"] = None
            if plan is not None and fx["tf"] == plan.get("timeframe"):
                plan.update(area=None, rez=None, in_area=False, why="no area")
                if "q4" in plan:
                    _wait(plan, "no area")
        elif kind == "drop_zone" and plan is not None:
            zs = dict(plan.get("zones") or {})
            zs[fx["tf"]] = [z for z in zs.get(fx["tf"]) or []
                            if not (z.get("formed") == fx["formed"] and z.get("side") == fx["side"] and
                                    _eq(z.get("low"), fx["low"]) and _eq(z.get("high"), fx["high"]))]
            plan["zones"] = zs
        elif kind == "drop_rez" and plan is not None:
            plan["rez"] = None
        elif kind == "plan_wait" and plan is not None:
            _wait(plan, fx["why"])
        elif kind == "drop_labels":
            r = out.get(fx["tf"]) or {}
            r["labels"] = [x for x in r.get("labels") or [] if not (x.get("degree") == fx["degree"] and
                                                                   (fx["degree"] != 0 or x.get("g") == fx.get("g")))]
        elif kind == "beside":
            for x in (out.get(fx["tf"]) or {}).get("labels") or []:
                if int(x["t"]) == fx["t"] and x["label"] == fx["label"]:
                    x["beside"] = fx["parent"]
        elif kind == "drop_label":
            r = out.get(fx["tf"]) or {}
            r["labels"] = [x for x in r.get("labels") or [] if not (int(x["t"]) == fx["t"] and x["label"] == fx["label"])]
        elif kind == "note_level":
            r = out.get(fx["tf"]) or {}
            r["q1_note"] = _note_with(r.get("q1_note"), fx["value"])
            if plan is not None and plan.get("q1_note"):
                plan["q1_note"] = _note_with(plan["q1_note"], fx["value"])
        elif kind == "set_level":
            (out.get(fx["tf"]) or {})[fx["field"]] = fx["value"]
        elif kind == "drop_level":
            for r in out.values():
                if not isinstance(r, dict):
                    continue
                if fx["field"] == "next":
                    r["next"] = [x for x in r.get("next") or [] if not _eq(x, fx["value"])]
                elif _eq(r.get(fx["field"]), fx["value"]):
                    r[fx["field"]] = None
            if plan is not None:
                if fx["field"] == "next":
                    plan["next"] = [x for x in plan.get("next") or [] if not _eq(x, fx["value"])]
                elif fx["field"] == "invalidation" and _eq(plan.get("invalid"), fx["value"]):
                    plan["invalid"] = None
        elif kind == "drop_plan_level" and plan is not None:
            plan[fx["field"]] = None
        else:
            continue
        done.append(_tag(f))
    _sync_plan(out, plan)
    return out, ctx, done


def _tag(f: dict) -> str:
    return f"{f['id']} {f['item']}"


TEXT_FIXES = frozenset({"note_level"})        # REV-Q2: fixes that only reword a note - nothing on the chart moves


def note_line(verdict: str | None, fixed: list[str], reworded: bool = False) -> str:
    """The note's one line: "Review: PASS" or "Review: FIX - <short list>". REV-DRAW (owner 16 Dec, REV-Q2): `fixed`
    holds only the fixes that change something drawn; when the only fixes reworded a note (`reworded`), the line is
    "Review: PASS (note reworded)"."""
    if verdict is None:
        return "Review: not run"
    if fixed:
        return "Review: FIX - " + "; ".join(dict.fromkeys(fixed))
    if reworded:
        return "Review: PASS (note reworded)"
    if verdict == "PASS":
        return "Review: PASS"
    return "Review: FIX - "


def reviewed(read: dict, ctx: dict, *, rebuild=None, keep: dict | None = None) -> dict:
    """The final read: review -> fix -> re-review (at most Policy.review_fix_rounds fix rounds and
    Policy.review_rebuilds R1 rebuilds). Every timeframe's reading gets
    `review` {verdict (the first review), findings (each pass's), fixed, final (the last re-review's verdict),
    left (what the last re-review still finds)} and `note` (its one line). A review that fails internally never costs
    the read: it is returned unchanged with verdict None."""
    rows = ctx.get("rows_of") or {}
    found: list = []
    try:
        first, found, fixed = None, [], []
        rounds, rebuilds, rv = 0, 0, None
        passes, most = int(ctx["policy"].review_fix_rounds), int(ctx["policy"].review_rebuilds)
        while rounds < passes:
            rv = review(read, rows, ctx["policy"], swings_by_tf=ctx.get("swings_of"))
            first = first or rv
            if rv["verdict"] == "PASS":
                break
            found += rv["findings"]
            can = rebuild if rebuilds < most else None
            r1 = can is not None and any(f["fix"]["kind"] == "drop_count" for f in rv["findings"])
            findings = rv["findings"] if can is not None else [f for f in rv["findings"]
                                                                if f["fix"]["kind"] != "drop_count"]
            read, ctx, done = _fix(read, findings, dict(ctx), can)
            rows = ctx.get("rows_of") or rows
            fixed += done
            rv = None                                     # the read changed: the next review is a new one
            if r1 and done:
                rebuilds += 1                             # a rebuild is its own round: the other findings re-reviewed
            else:
                rounds += 1
        final = rv if rv is not None else review(read, rows, ctx["policy"], swings_by_tf=ctx.get("swings_of"))
        first = first or final
        info = {"verdict": first["verdict"], "findings": [{k: v for k, v in f.items() if k != "fix"} for f in found],
                "fixed": list(dict.fromkeys(fixed)), "final": final["verdict"],
                "left": [{k: v for k, v in f.items() if k != "fix"} for f in final["findings"]]}
    except Exception as exc:  # noqa: BLE001 - the read stands without its review
        info = {"verdict": None, "findings": [], "fixed": [], "final": None, "left": [], "error": type(exc).__name__}
    if keep is not None:
        keep["ctx"] = ctx                                 # REV-DRAW: the context of the final read (its drawn counts)
    kinds = {_tag(f): f["fix"]["kind"] for f in found} if info["verdict"] is not None else {}
    drawn = [t for t in info["fixed"] if kinds.get(t) not in TEXT_FIXES]
    line = note_line(info["verdict"], drawn, reworded=len(drawn) < len(info["fixed"]))
    for r in read.values():
        if isinstance(r, dict):
            r["review"] = info
            r["note"] = line
    return read


# --- report card (measures only) --------------------------------------------------------------------------------------

def grade(read: dict, later_by_tf: dict, policy) -> dict | None:
    """One past read graded forward on the closed bars after it (the plan timeframe's): did price reach the area,
    did Invalid break first (ew_track's crossing rule, Policy.break_semantics), and for READY, which came first - the
    first next level (else the corrected leg's end) in the plan's direction, or Invalid. Measures only."""
    from ew_track import _crossed
    plan = next((r.get("plan") for r in read.values() if isinstance(r, dict) and r.get("plan")), None)
    if not plan:
        return None
    q1 = _q1(plan)
    rows = [b if isinstance(b, dict) else {k: getattr(b, k) for k in ("t", "open", "high", "low", "close")}
            for b in later_by_tf.get(plan.get("timeframe")) or []]
    after = list(enumerate(rows))
    area = plan.get("area")
    reach = None
    if area:
        reach = next((i for i, r in after if ((r["low"] <= area["high"]) if q1 > 0 else (r["high"] >= area["low"]))),
                     None)
    inv = plan.get("invalid")
    brk = _crossed(after, float(inv), -q1, policy) if inv is not None else None
    status = (plan.get("q4") or {}).get("status")
    out = {"status": status, "side": plan.get("side"), "area": None if not area else [area["low"], area["high"]],
           "invalid": inv, "bars_after": len(rows), "reached_area": reach is not None,
           "invalid_broke": brk is not None,
           "invalid_first": brk is not None and (reach is None or brk[0] < reach),
           "review": (next(iter(read.values())) or {}).get("review", {}).get("verdict") if read else None}
    if status == "READY":
        goal = (plan.get("next") or [None])[0]
        if goal is None and plan.get("leg"):
            goal = plan["leg"]["end"]
        hit = _crossed(after, float(goal), q1, policy) if goal is not None else None
        out["ready"] = ("with" if hit is not None and (brk is None or hit[0] < brk[0]) else
                        "against" if brk is not None else "open")
    return out


def summary(grades: list) -> dict:
    """The run's report card: counts of the graded reads (never a change of any rule)."""
    g = [x for x in grades if x]
    with_area = [x for x in g if x["area"]]
    ready = [x for x in g if x["status"] == "READY"]
    return {"reads": len(g), "with_area": len(with_area),
            "reached_area": sum(1 for x in with_area if x["reached_area"]),
            "invalid_first": sum(1 for x in g if x["invalid_first"]),
            "status": {s: sum(1 for x in g if x["status"] == s) for s in ("READY", "WAIT", "NO_TRADE")},
            "ready": {k: sum(1 for x in ready if x.get("ready") == k) for k in ("with", "against", "open")},
            "review": {k: sum(1 for x in g if x.get("review") == k) for k in ("PASS", "FIX")}}


def _bars(raw) -> list[dict]:
    out = []
    for b in raw or []:
        if isinstance(b, dict):
            out.append({k: (int(b[k]) if k == "t" else float(b[k])) for k in ("t", "open", "high", "low", "close")})
        else:
            out.append({"t": int(b[0]), "open": float(b[1]), "high": float(b[2]), "low": float(b[3]),
                        "close": float(b[4])})
    return sorted(out, key=lambda r: r["t"])


def card(frames: dict, cutoffs: list[int], data: dict | None = None) -> dict:
    """Read at each cutoff (closed bars only) and grade each read forward on the bars after it."""
    from ew_chart_reading import readings
    from ew_types import Policy
    policy = Policy.from_data(data or {})
    grades = []
    for c in cutoffs:
        read = readings(frames, data or {}, c)
        later = {tf: [b for b in rows if b["t"] > c] for tf, rows in frames.items()}
        g = grade(read, later, policy)
        if g is not None:
            g["as_of"] = int(c)
            some = next((r for r in read.values() if isinstance(r, dict) and r.get("review")), {})
            g["findings"] = [f["id"] for f in (some.get("review") or {}).get("findings") or []]
        grades.append(g)
    return {"grades": [x for x in grades if x], "summary": summary(grades)}


def main(argv: list[str] | None = None) -> int:
    """CLI: python ew_selfreview.py BARS.json [--every N] [--last K] [--cutoffs t1,t2]
    BARS.json = {timeframe: [[t, open, high, low, close], ...] or [{t, open, ...}, ...]}. The cutoffs are the smallest
    timeframe's bar times (every N-th of the last K, or the given list). Prints the report card as JSON."""
    import argparse
    ap = argparse.ArgumentParser(description="AMW self-review report card (measures only)")
    ap.add_argument("bars")
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--last", type=int, default=0)
    ap.add_argument("--cutoffs", default="")
    a = ap.parse_args(argv)
    with open(a.bars) as fh:
        frames = {tf: _bars(v) for tf, v in json.load(fh).items()}
    if a.cutoffs:
        cuts = [int(x) for x in a.cutoffs.split(",") if x.strip()]
    else:
        fine = _finest(frames)
        times = [r["t"] for r in fine][-a.last:] if a.last else [r["t"] for r in fine]
        cuts = times[::max(1, a.every)]
    json.dump(card(frames, cuts), sys.stdout, default=str)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
