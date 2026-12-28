"""TG-GRADE (owner order 14, 24 Dec): the trade-grade read on every timeframe, built on the reviewed chart reading in
five stages, always in this order:

A  data and pivots - one pivot store for the instrument; a pivot found on one timeframe is the SAME pivot on every
   other one (the bar of that chart that holds it), referenced by `pivot_id` from every chart's labels.
B  wave analyst - ONE count tree: the largest count, the move after it, the forming wave's sub-count one degree lower
   (read on the first smaller chart, `parent_tf`), the inner legs of each of those legs on the plan timeframe, the inner
   legs of the plan timeframe's last leg on the trigger timeframe. Every chart draws a slice of the same tree, so a wave
   has the same pivots everywhere; a node whose last child is not confirmed carries "?" on every chart. The forming
   correction's forms with their legs, its completion zone from the book ratios and the projections of the move after
   it.
C  technical analyst - zones (state, strength), REZ inside the area of record, momentum, confluence.
D  trade planner - the plan of record on the plan timeframe (`ew_grade_plan`).
E  verification - an independent pass over the numbers, the rules, the cross-timeframe identity, the note-vs-chart
   identity, the zones and the plan fields (`ew_grade_review`).

Values the books do not give are owner settings (`settings_used`): a setting not given uses its provisional default
and is flagged `provisional` - never silently. The engine may use numbers internally; what is SHOWN follows the
signal-language policy of the consumer. Nothing here places, blocks or changes an order."""
from __future__ import annotations

from types import SimpleNamespace

ENGINE_STAGES = ("A", "B", "C", "D", "E")
DEGREE_NAMES = {0: "larger", 1: "current", 2: "minor", 3: "minute"}

# Section 2 of the order: values the books do not give. name -> (provisional default, where it is used)
PROVISIONAL = {
    "typical_move_points": (150.0, "D2: plan of record vs context (owner: 100-200)"),
    "horizon_sessions": (3, "D2: the target must be reachable within the horizon"),
    "sl_buffer_points": (0.0, "D5: stop beyond the correction extreme"),
    "commitment_timeframe": ("15m", "D4: the candle that confirms the entry"),
    "commitment_rule": ("close beyond the previous candle's high (long) / low (short)", "D4 (example setting)"),
    "refine_timeframe": ("5m", "C2: REZ refinement and the early alert"),
    "rsi_period": (None, "C4: divergence (empty = not checked)"),
    "spread_width": (None, "D7: option block (empty = not given)"),
    "strike_step": (None, "D7: the sold strike, first strike beyond the stop (empty = not given)"),
    "expiry_rule": (None, "D7: option expiry (empty = not given)"),
}


def _t(r) -> int:
    return int(r["t"] if isinstance(r, dict) else r.t)


def _f(r, k: str) -> float:
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _step(rows: list) -> int:
    from ew_chart_reading import _step as step
    return step(rows)


def text_of(name: str, degree: int) -> str:
    """The label text of a wave name at a degree: 0 as named (1 2 3 / A B C / W X Y), 1 in brackets ((w) (iv)),
    2 plain lower case (w iv), 3 in square brackets ([w] [iv])."""
    from ew_chart_reading import ROMAN
    if degree <= 0:
        return str(name)
    n = ROMAN.get(str(name), str(name).lower())
    return {1: f"({n})", 2: n}.get(degree, f"[{n}]")


def settings_used(data: dict | None, policy) -> dict:
    """{name: {value, provisional, used_in}}: the owner's value from the request's `grade_settings` (ATP: his AMW A1
    vision settings) when given, else the provisional default (flagged). `rsi_period` falls back to the policy's
    `plan_rsi_period`, the cluster / S/R tolerances are the policy's own values (printed, not provisional)."""
    given = dict(((data or {}).get("grade_settings") or {}))
    out: dict = {}
    for name, (default, used) in PROVISIONAL.items():
        v = given.get(name)
        if name == "rsi_period" and v in (None, ""):
            v = getattr(policy, "plan_rsi_period", None)
        if name == "typical_move_points" and isinstance(v, str):
            v = _range_top(v)
        prov = v in (None, "")
        out[name] = {"value": default if prov else v, "provisional": prov and default is not None, "used_in": used,
                     "given": not prov}
    out["cluster_tolerance"] = {"value": getattr(policy, "cluster_tolerance", None), "provisional": False,
                                "used_in": "B6 / B9: measurements that agree (fraction of the reference swing)",
                                "given": True}
    out["sr_tolerance_pct"] = {"value": getattr(policy, "sr_tolerance_pct", None), "provisional": False,
                               "used_in": "C3: swing prices within this percent are one level", "given": True}
    return out


def _range_top(text: str) -> float | None:
    """'100-200' -> 200.0; '150' -> 150.0; anything else None."""
    import re
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(text))]
    return max(nums) if nums else None


def setting(s: dict, name: str):
    return (s.get(name) or {}).get("value")


# ------------------------------------------------------------------------------------------------- stage A: pivots
class Pivots:
    """A4: one pivot store. Each pivot {id, tf (where it was read), t, price, kind high|low, on {tf: {t, price, own}}}:
    on a larger chart the bar that holds its time; on a smaller chart the bar inside the larger bar (t - span, t] whose
    high / low IS its price, else that window's extreme bar (`own` True: that chart's own price differs - another data
    source / an official session high or low)."""

    def __init__(self, rows_of: dict):
        self.rows_of = {tf: rows for tf, rows in rows_of.items() if rows}
        self.items: list[dict] = []

    def add(self, tf: str, t: int, price: float, kind: str) -> str:
        for p in self.items:
            on = p["on"].get(tf)
            if on and on["t"] == int(t) and abs(on["price"] - float(price)) < 1e-6 and p["kind"] == kind:
                return p["id"]
        pid = f"p{len(self.items) + 1}"
        item = {"id": pid, "tf": tf, "t": int(t), "price": round(float(price), 2), "kind": kind, "on": {}}
        for other in self.rows_of:
            got = self.locate(item, other)
            if got is not None:
                item["on"][other] = got
        self.items.append(item)
        return pid

    def locate(self, item: dict, tf: str) -> dict | None:
        rows, src = self.rows_of.get(tf) or [], self.rows_of.get(item["tf"]) or []
        if not rows or not src:
            return None
        t, price, key = item["t"], float(item["price"]), "high" if item["kind"] == "high" else "low"
        if tf == item["tf"]:
            return {"t": t, "price": price, "own": False}
        span, own = _step(src), _step(rows)
        if own >= span:
            bar = next((r for r in rows if _t(r) - own < t <= _t(r)), None)
            return None if bar is None else {"t": _t(bar), "price": price, "own": False}
        win = [r for r in rows if t - max(1, span) < _t(r) <= t]
        if not win:
            return None
        hit = [r for r in win if abs(_f(r, key) - price) < 1e-6]
        if hit:
            return {"t": _t(hit[0]), "price": price, "own": False}
        best = (max if key == "high" else min)(win, key=lambda r: _f(r, key))
        return {"t": _t(best), "price": round(_f(best, key), 2), "own": True}

    def get(self, pid: str) -> dict | None:
        return next((p for p in self.items if p["id"] == pid), None)

    def on(self, pid: str, tf: str) -> dict | None:
        p = self.get(pid)
        return None if p is None else p["on"].get(tf)

    def public(self) -> list[dict]:
        return [{"id": p["id"], "tf": p["tf"], "t": p["t"], "price": p["price"], "kind": p["kind"],
                 "on": {tf: dict(v) for tf, v in p["on"].items()}} for p in self.items]


# ----------------------------------------------------------------------------------------------- stage B: the tree
def _node(degree: int, label: str, pattern: str | None, start: str | None, end: str | None, tf: str) -> dict:
    return {"id": None, "degree": degree, "label": label, "pattern": pattern, "start": start, "end": end,
            "children": [], "state": "confirmed", "tf": tf, "rules": None}


def family(parent_pattern: str | None, label: str) -> str | None:
    """B5: the form family a wave's legs must have at its position (Gorman & Kennedy / Frost & Prechter): in a motive
    wave 1 3 5 are motive and 2 4 corrective; in a zigzag A and C motive, B corrective; in a flat A and B corrective, C
    motive; in a triangle and in a double / triple combination every leg corrective; a diagonal's legs either. None:
    any form."""
    from ew_rules import COMPOSITE, DIAGONAL, MOTIVE, TRIANGLE
    p, x = str(parent_pattern or ""), str(label).strip("()[]").lower()
    if p in MOTIVE:
        return "motive" if x in ("1", "3", "5", "i", "iii", "v") else "corrective"
    if p in DIAGONAL or not p:
        return None
    if p in COMPOSITE or p.startswith(("double_", "triple_")):
        # a combination's W / Y / Z are simple corrections (F&P: no combination inside a combination); X any
        if "zigzag" in p and x in ("w", "y", "z"):
            return "zigzag"
        return "corrective" if x == "x" else "simple"
    if p in TRIANGLE or "triangle" in p:
        return "corrective"
    if "flat" in p:
        return "motive" if x == "c" else "corrective"
    if "zigzag" in p:
        return "corrective" if x == "b" else "motive"
    return None


def allows(fam: str | None):
    from ew_rules import DIAGONAL, MOTIVE
    if fam is None:
        return None
    if fam == "motive":
        return lambda name: str(name) in MOTIVE | DIAGONAL
    if fam == "zigzag":
        return lambda name: str(name) == "zigzag"
    if fam == "simple":
        return lambda name: str(name) not in MOTIVE | DIAGONAL and not str(name).startswith(("double_", "triple_"))
    return lambda name: str(name) not in MOTIVE | DIAGONAL


def _inner(rows: list, live: list, policy, start: tuple[int, float], end: tuple[int, float] | None, d: int,
           fam: str | None = None):
    """The legs of one wave on this chart: the count of the move from `start` in direction `d` on this chart's own
    bars (ew_topdown.after_count), bounded by `end` (the bars up to it, the count must end there) or, for the forming
    wave, run to the extreme so far (new_move). None without a named pattern of 3+ legs."""
    import ew_topdown as TD
    from ew_chart_reading import new_move
    from ew_readings import _label_set
    s_t = int(start[0])
    bars = [r for r in rows if end is None or _t(r) <= int(end[0])]
    if len([r for r in bars if _t(r) >= s_t]) < 4:
        return None
    try:
        sub = TD.after_count(bars, policy, s_t, d, allowed=allows(fam))
    except Exception:  # noqa: BLE001 - no inner count on this chart
        return None
    if not sub or not sub.get("pattern") or len(sub.get("anchors") or []) < 4:
        return None
    if end is not None:
        a = [(int(x[0]), float(x[1])) for x in sub["anchors"]]
        if a[-1][0] != int(end[0]):
            return None
        names = _label_set(sub["pattern"])
        return {"pattern": sub["pattern"], "anchors": a, "names": names, "alternate": (sub.get("_alternate") or {})
                .get("pattern"), "sub": sub}
    mv = new_move(sub, [SimpleNamespace(**x) if isinstance(x, dict) else x for x in live], d)
    if not mv or len(mv["_anchors"]) < 4:
        return None
    return {"pattern": sub["pattern"], "anchors": [(int(t), float(p)) for t, p in mv["_anchors"]],
            "names": mv["_names"], "alternate": (sub.get("_alternate") or {}).get("pattern"), "sub": sub}


def _kind(prev: float, price: float) -> str:
    return "high" if price > prev else "low"


def build_tree(read: dict, ctx: dict, piv: Pivots) -> dict | None:
    """B1-B3: the one count tree. Root = the largest count (its labels); its child "move" = the move after it
    (move_points) whose last wave is the forming parent; that wave's children = the sub-count read on `parent_tf` (the
    first smaller chart with its own sub-count); each child's children = its legs on the plan timeframe (bounded by the
    child's own pivots); the plan timeframe's last leg's children = its legs on the trigger timeframe. Returns
    {root, parent_tf, plan_tf, trigger_tf} or None without a count."""
    policy, rows_of, live_of = ctx["policy"], ctx.get("rows_of") or {}, ctx.get("live_of") or {}
    order = [tf for tf in (ctx.get("order") or []) if isinstance(read.get(tf), dict)]
    top_tf = next((tf for tf in order if read[tf].get("labels")), None)
    if top_tf is None:
        return None
    top = read[top_tf]
    zero = sorted((x for x in top.get("labels") or [] if x.get("degree", 0) == 0 and x.get("kind") is None),
                  key=lambda x: int(x["t"]))
    wave = top.get("wave") or {}
    root = _node(0, "chart", None, None, None, top_tf)          # the instrument: the count, then the move after it
    count = _node(0, "count", wave.get("pattern"), None, None, top_tf)
    root["children"].append(count)
    prev = None
    for x in zero:
        p = float(x["price"])
        pid = piv.add(top_tf, int(x["t"]), p, _kind(prev, p) if prev is not None else "low")
        n = _node(0, str(x["label"]).rstrip("?"), None, None, pid, top_tf)
        count["children"].append(n)
        prev = p
    count["end"] = count["children"][-1]["end"] if count["children"] else None
    if wave.get("state") not in ("complete", None):
        count["state"] = "forming"
    out = {"root": root, "top_tf": top_tf, "parent_tf": None, "plan_tf": policy.plan_timeframe,
           "trigger_tf": policy.trigger_timeframe, "order": order}
    mp = top.get("move_points") or []
    nm = top.get("new_move") or {}
    if not mp or not zero:
        return out
    move = _node(0, "move", nm.get("pattern"), count["end"], None, top_tf)
    move["direction"] = nm.get("direction")
    prev = float(zero[-1]["price"])
    for x in mp:
        p = float(x["price"])
        pid = piv.add(top_tf, int(x["t"]), p, _kind(prev, p))
        move["children"].append(_node(0, str(x["label"]).rstrip("?"), None, None, pid, top_tf))
        prev = p
    move["end"] = move["children"][-1]["end"]
    _chain(move)
    root["children"].append(move)
    forming = move["children"][-1]
    forming["start"] = move["children"][-2]["end"] if len(move["children"]) >= 2 else move["start"]
    # the forming parent wave's sub-count: the first smaller chart that read it on its own bars
    smaller = order[order.index(top_tf) + 1:]
    parent_tf = next((tf for tf in smaller if (read[tf].get("sub_count") or {}).get("timeframe") == tf), None)
    out["parent_tf"] = parent_tf
    if parent_tf is None:
        return out
    pr = read[parent_tf]
    legs = sorted((x for x in pr.get("labels") or [] if x.get("kind") == "inner" and x.get("degree") == 1),
                  key=lambda x: int(x.get("t_live") or x["t"]))
    sc = pr.get("sub_count") or {}
    forming["pattern"] = sc.get("pattern")
    forming["alternate"] = sc.get("alternate")
    d = 1 if sc.get("direction") == "up" else -1
    st = sc.get("start") or {}
    if st.get("t") is not None:
        # the sub-count's own start on the parent chart (ew_chart_reading.own_start): the same pivot as the move's
        # point when that chart's bars hold its price, else that chart's own extreme (E3 names the difference)
        forming["start"] = piv.add(parent_tf, int(st["t"]), float(st["price"]), "low" if d > 0 else "high")
    s_on = piv.on(forming["start"], parent_tf)
    prev = s_on["price"] if s_on else None
    for x in legs:
        p = float(x["price"])
        kind = _kind(prev, p) if prev is not None else ("high" if d > 0 else "low")
        pid = piv.add(parent_tf, int(x.get("t_live") or x["t"]), p, kind)
        forming["children"].append(_node(1, str(x["label"]).rstrip("?").strip("()"), None, None, pid, parent_tf))
        prev = p
    _chain(forming)
    # the plan timeframe: the legs of each parent-tf leg on its own bars
    plan_tf, trig_tf = policy.plan_timeframe, policy.trigger_timeframe
    deeper = [(plan_tf, 2), (trig_tf, 3)]
    for tf, degree in deeper:
        if tf not in order or tf not in rows_of or order.index(tf) <= order.index(parent_tf):
            continue
        rows, live = rows_of[tf], live_of.get(tf) or rows_of[tf]
        leaf = _last_leaf(forming)
        if degree == 3 and (leaf is None or leaf["degree"] != 2):
            break                                          # the plan chart did not count the forming leg's legs
        targets = forming["children"] if degree == 2 else [leaf]
        made = []
        for n in targets:
            if n is None or n["start"] is None:
                continue
            s, e = piv.on(n["start"], tf), piv.on(n["end"], tf)
            if s is None or e is None:
                continue
            last = n is targets[-1]
            dd = 1 if e["price"] > s["price"] else -1
            owner = _owner(forming, n)
            fam = family(owner.get("pattern") if owner else None, n["label"])
            # every leg is counted up to its own end (the forming one: its extreme so far - what came after it is the
            # unconfirmed next move, so the leg keeps its "?")
            got = _inner(rows, live, policy, (s["t"], s["price"]), (e["t"], e["price"]), dd, fam)
            if not got:
                continue
            n["pattern"], n["alternate"] = got["pattern"], got.get("alternate")
            prevp = s["price"]
            for k, (tt, pp) in enumerate(got["anchors"][1:], start=1):
                name = got["names"][k] if k < len(got["names"]) else str(k)
                pid = piv.add(tf, tt, pp, _kind(prevp, pp))
                n["children"].append(_node(degree, str(name).strip("()").lower(), None, None, pid, tf))
                prevp = pp
            _chain(n)
            if last and n["children"]:
                # the forming leaf moved with the inner count: the parent's end is its inner count's end
                n["end"] = n["children"][-1]["end"]
            made.append(n)
        if not made:
            break
    return out


def _owner(root: dict, child: dict) -> dict | None:
    """The node whose children hold `child`."""
    for n in nodes(root):
        if any(c is child for c in n["children"]):
            return n
    return None


def _chain(node: dict) -> None:
    """Each child starts where the one before it ends (the first at the parent's start)."""
    prev = node.get("start")
    for c in node["children"]:
        c["start"] = prev
        prev = c["end"]


def _last_leaf(node: dict) -> dict | None:
    while node and node["children"]:
        node = node["children"][-1]
    return node


def number(root: dict) -> None:
    k = 0

    def walk(n):
        nonlocal k
        k += 1
        n["id"] = f"n{k}"
        for c in n["children"]:
            walk(c)
    walk(root)


def confirm(tree: dict, piv: Pivots, live_of: dict) -> None:
    """B2: the chain of last nodes is forming until confirmed. A node with two or more children is confirmed when price
    has since gone beyond the end of its next-to-last child the other way (a correction's B / X / (iv) level - the
    book's confirmation); a leaf, when price has gone back beyond its own start. A parent is confirmed only when its
    last child is too. Checked on the finest chart's closed bars."""
    order = tree["order"]
    finest = order[-1]
    rows = live_of.get(finest) or []

    def beyond(level_pid: str | None, after_pid: str | None, d: int) -> bool:
        lv, af = piv.get(level_pid) if level_pid else None, piv.get(after_pid) if after_pid else None
        if lv is None or af is None:
            return False
        t0 = (af["on"].get(finest) or {}).get("t", af["t"])
        price = float(lv["price"])
        return any((_f(r, "high") > price if d < 0 else _f(r, "low") < price) for r in rows if _t(r) > t0)

    def walk(n: dict, last: bool) -> bool:
        kids = n["children"]
        for i, c in enumerate(kids):
            walk(c, last and i == len(kids) - 1)
        if not last:
            n["state"] = "confirmed"
            return True
        s, e = piv.get(n.get("start") or ""), piv.get(n.get("end") or "")
        d = 0 if s is None or e is None else (1 if e["price"] > s["price"] else -1)
        if kids:
            ok = len(kids) >= 2 and d != 0 and beyond(kids[-2]["end"], n["end"], d) and kids[-1]["state"] == "confirmed"
        else:
            ok = d != 0 and beyond(n.get("start"), n.get("end"), d)
        n["state"] = "confirmed" if ok else "forming"
        return ok
    walk(tree["root"], True)
    tree["root"]["state"] = "confirmed"                       # the instrument node itself is no wave


def rules_of_tree(tree: dict, piv: Pivots, policy) -> None:
    """E2 / B4: the rule check of every motive node of the tree (ew_chart_reading.count_check) - the forming move
    included. A rejected node is UNVERIFIED (its labels stay drawn, the note says so)."""
    from ew_chart_reading import count_check

    def walk(n):
        if n["children"] and n.get("pattern"):
            pts = [piv.get(n["start"])] + [piv.get(c["end"]) for c in n["children"]]
            if all(pts):
                c = {"pattern": n["pattern"], "anchors": [(p["t"], p["price"]) for p in pts],
                     "complete": n["state"] == "confirmed"}
                try:
                    chk = count_check(c, policy)
                except Exception:  # noqa: BLE001 - no rule check for this node
                    chk = None
                if chk:
                    n["rules"] = {"result": chk.get("result"), "failed": chk.get("failed") or [],
                                  "unverified": chk.get("unverified") or [], "text": chk.get("text")}
        for c in n["children"]:
            walk(c)
    walk(tree["root"])


def nodes(root: dict):
    yield root
    for c in root["children"]:
        yield from nodes(c)


def labels_on(tree: dict, piv: Pivots, tf: str) -> list[dict]:
    """The tree's labels drawn on chart `tf` (section 8): the largest count and its move on every chart; the parent
    sub-count (degree 1) on the parent chart and every smaller one; the plan timeframe's legs (degree 2) on the plan and
    trigger charts; the trigger timeframe's legs (degree 3) on the trigger chart. Each at the pivot's bar on this
    chart; "?" on every node that is not confirmed."""
    order = tree["order"]
    if tf not in order:
        return []
    rank = order.index(tf)
    show = {0: True}
    for degree, src in ((1, tree.get("parent_tf")), (2, tree.get("plan_tf")), (3, tree.get("trigger_tf"))):
        show[degree] = src in order and rank >= order.index(src)
    out = []
    for n in nodes(tree["root"]):
        if n is tree["root"] or n["label"] in ("move", "count") or n.get("end") is None or not show.get(n["degree"]):
            continue
        on = piv.on(n["end"], tf)
        if on is None:
            continue
        txt = text_of(n["label"], n["degree"])
        if n["state"] != "confirmed":
            txt += "?"
        out.append({"t": on["t"], "price": on["price"], "label": txt, "degree": n["degree"], "pivot_id": n["end"],
                    "node": n["id"], "kind": None if n["degree"] == 0 and n["tf"] == tree["top_tf"] else "inner"})
    # one label per pivot: the higher degree's (a lower confirmed wave ending there ends with it). A forming ("?") wave
    # keeps its own label at the shared pivot: every forming wave of the chain ends at the latest extreme, and the count
    # line names each of them, so each is drawn on the charts that show its degree (owner 27 Dec, "Not satisfactory":
    # only 4? was drawn while the line named 4? · (y)? · c? · [v]?).
    best: dict = {}
    for x in out:
        if x["pivot_id"] not in best or x["degree"] < best[x["pivot_id"]]["degree"]:
            best[x["pivot_id"]] = x
    keep = list(best.values()) + [x for x in out if x["label"].endswith("?") and x is not best[x["pivot_id"]]]
    return sorted(keep, key=lambda x: (x["t"], x["degree"]))


def tree_line(tree: dict) -> str | None:
    """B2 / F5: the count of every degree as ONE line from the tree - 'D: 4? of a leading diagonal · 1h: (y)? of 4 ·
    15m: c? of (y)'."""
    tfw = {"1D": "D", "1H": "1h", "15m": "15m", "5m": "5m"}
    parts = []
    path = []
    n = tree["root"]
    while n["children"]:
        n = n["children"][-1]
        if n["label"] != "move":
            path.append(n)
        elif n.get("pattern"):
            n["_words"] = _pattern_words(n["pattern"])
    parent_name = None
    move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
    for n in path:
        txt = text_of(n["label"], n["degree"]) + ("?" if n["state"] != "confirmed" else "")
        count = next((c for c in tree["root"]["children"] if c["label"] == "count"), {})
        of = parent_name or (f"a {_pattern_words(move['pattern'])}" if move and move.get("pattern") else
                             f"the {_pattern_words(count.get('pattern'))}")
        if n["degree"] == 0 and move and move.get("rules") and move["rules"].get("result") == "rejected":
            of += f" (rules {', '.join(move['rules']['failed'])} not met: UNVERIFIED)"
        parts.append(f"{tfw.get(n['tf'], n['tf'])}: {txt} of {of}")
        parent_name = text_of(n["label"], n["degree"])
    return " · ".join(parts) or None


def _pattern_words(p: str | None) -> str:
    if not p:
        return "move"
    words = {"leading": "leading diagonal", "ending": "ending diagonal", "double_three": "double three",
             "double_zigzag": "double zigzag", "triple_three": "triple three", "flat": "flat"}
    return words.get(p, str(p).replace("_", " "))


def public_tree(n: dict) -> dict:
    return {"id": n["id"], "degree": n["degree"], "label": n["label"], "pattern": n.get("pattern"),
            "alternate": n.get("alternate"), "start": n.get("start"), "end": n.get("end"), "state": n["state"],
            "timeframe": n["tf"], "rules": n.get("rules"), "children": [public_tree(c) for c in n["children"]]}


def apply(read: dict, ctx: dict, data: dict | None = None) -> dict | None:
    """Stages A-E on the reviewed read (in place): every timeframe gets `pivots`, `count_tree`, `tree_line`, its
    tree labels (replacing the per-chart sub-count labels), and the grade fields of the later stages. Returns the
    grade dict (also stored as read[tf]["grade"]) or None without a count."""
    policy = ctx["policy"]
    piv = Pivots(ctx.get("rows_of") or {})
    tree = build_tree(read, ctx, piv)
    if tree is None:
        return None
    number(tree["root"])
    confirm(tree, piv, ctx.get("live_of") or {})
    rules_of_tree(tree, piv, policy)
    line = tree_line(tree)
    grade = {"engine_stages": list(ENGINE_STAGES), "settings_used": settings_used(data, policy),
             "count_tree": public_tree(tree["root"]), "tree_line": line, "parent_tf": tree["parent_tf"]}
    for tf in tree["order"]:
        r = read[tf]
        keep = [x for x in r.get("labels") or [] if x.get("kind") is not None and x.get("kind") != "inner"]
        own = [x for x in r.get("labels") or [] if x.get("kind") is None and x.get("degree", 0) == 0]
        drawn = labels_on(tree, piv, tf)
        # the largest count's own labels stay where the reading drew them; the move and the sub-counts come from the tree
        move = next((c for c in tree["root"]["children"] if c["label"] == "move"), None)
        mps = r.get("move_points") or []
        if move is not None and len(mps) == len(move["children"]):
            for m, c in zip(mps, move["children"]):
                m["label"] = text_of(c["label"], 0) + ("?" if c["state"] != "confirmed" else "")
                m["pivot_id"] = c["end"]
        r["labels"] = sorted(own + keep + [x for x in drawn if x["degree"] >= 1], key=lambda x: (int(x["t"]),
                                                                                                    x.get("degree", 0)))
        r["tree_line"] = line
        r["grade"] = grade
    # stages B5-B9, C, D (ew_grade_plan)
    import ew_grade_plan as GP
    from ew_plan import relevance
    rows_of, live_of = ctx.get("rows_of") or {}, ctx.get("live_of") or {}
    zp = (data or {}).get("zone_policy") if isinstance((data or {}).get("zone_policy"), dict) else {}
    daily = rows_of.get(tree["top_tf"]) or []
    symbol = (data or {}).get("symbol") or (data or {}).get("instrument")
    plan = GP.plan_of_record(tree, piv, ctx, read, grade["settings_used"], symbol)
    zones_by_tf = {}
    for tf in tree["order"]:
        rows = live_of.get(tf) or rows_of.get(tf) or []
        if not rows:
            continue
        last = float(rows[-1]["close"])
        zp_tf = zp.get(tf) if isinstance(zp.get(tf), dict) else (zp or None)
        zones_by_tf[tf] = GP.zone_rows(rows_of.get(tf) or rows, policy, zp_tf, last, relevance(daily, last, policy))
    refine = [setting(grade["settings_used"], "refine_timeframe"), tree.get("plan_tf")]
    rez = GP.rez_of(plan.get("area"), zones_by_tf, [x for x in refine if x])
    ptf = plan["timeframe"]
    prow = live_of.get(ptf) or rows_of.get(ptf) or []
    path = GP.forming_path(tree)
    st = piv.get(path[0].get("start")) if path else None
    info = {"d": -1 if plan.get("side") == "long" else 1}
    mom = GP.momentum(prow, 1 if plan.get("side") == "long" else -1, (st or {}).get("on", {}).get(ptf, {}).get("t"),
                      info, tree, piv, setting(grade["settings_used"], "rsi_period"),
                      plan.get("state") not in ("WATCH", None))
    pr = read.get(ptf) or {}
    grade.update(correction_forms=GP.correction_forms(tree, piv), plan=plan, zones=zones_by_tf,
                 rez=rez, momentum=mom, projections=plan.get("projections"),
                 confluence=GP.confluence(plan, rez, pr.get("sr_levels") or [], pr.get("trend_lines") or []))
    grade["pivots"] = piv.public()
    grade["review"] = review(read, grade, tree, piv, policy)
    ctx["grade_internals"] = {"pivots": piv, "tree": tree}      # never in the read (it stays plain data)
    return grade


def review(read: dict, grade: dict, tree: dict, piv: Pivots, policy) -> dict:
    """Stage E - the verification analyst, a separate pass after the drawing exists. E1 recompute the plan's points
    and R multiple from its prices; E2 the rules of every node (a rejected node is UNVERIFIED); E3 every drawn label's
    pivot sits on that pivot's bar on its chart, a confirmed parent has a confirmed last child, a pivot whose price
    differs on a chart is named; E4 the count line names only drawn nodes; E5 zones: at most one fresh zone above and
    one below per chart, no zone taller than its base candle; E6 the plan's fields; E7 the label budget per chart (a
    fix: the deepest labels are dropped). Result PASS / "n fixed" / UNVERIFIED items - never silent."""
    fixed, unverified, notes = [], [], []
    plan = grade.get("plan") or {}
    # E1
    ep = (plan.get("entry") or {}).get("price")
    for name in ("t1", "t2", "t3"):
        t = plan.get(name)
        if t and ep is not None and t.get("points_from_entry") is not None:
            if abs(abs(t["price"] - ep) - t["points_from_entry"]) > .011:
                t["points_from_entry"] = round(abs(t["price"] - ep), 2)
                fixed.append(f"E1 {name} points recomputed")
    sl = plan.get("sl") or {}
    if sl.get("price") is not None and ep is not None and sl.get("points") is not None \
            and abs(abs(ep - sl["price"]) - sl["points"]) > .011:
        sl["points"] = round(abs(ep - sl["price"]), 2)
        fixed.append("E1 stop points recomputed")
    # E2
    for n in nodes(tree["root"]):
        if (n.get("rules") or {}).get("result") == "rejected":
            unverified.append(f"E2 {n['label']} ({n.get('pattern')}): rules {', '.join(n['rules']['failed'])} not met")
    # E3
    for tf in tree["order"]:
        for x in read[tf].get("labels") or []:
            pid = x.get("pivot_id")
            if not pid:
                continue
            on = piv.on(pid, tf)
            if on is None or on["t"] != int(x["t"]):
                unverified.append(f"E3 {x['label']} on {tf} is off its pivot")
    for p in piv.items:
        for tf, on in p["on"].items():
            same = abs(on["price"] - p["price"]) <= abs(p["price"]) * float(policy.sr_tolerance_pct) / 100.0
            if on.get("own") and not same:
                notes.append(f"E3 pivot {p['price']:,.2f} ({p['tf']}) is {on['price']:,.2f} on {tf} (its own bars)")
    for n in nodes(tree["root"]):
        if n is tree["root"]:
            continue
        if n["children"] and n["state"] == "confirmed" and n["children"][-1]["state"] != "confirmed":
            n["state"] = "forming"
            fixed.append(f"E3 {n['label']} marked forming (its last leg is)")
    # E4
    drawn = {str(x.get("label")) for tf in tree["order"] for x in (read[tf].get("labels") or [])} | \
        {str(x.get("label")) for tf in tree["order"] for x in (read[tf].get("move_points") or [])}
    for part in (grade.get("tree_line") or "").split(" · "):
        word = part.split(": ", 1)[-1].split(" of ", 1)[0] if part else ""
        if word and word not in drawn and word.rstrip("?") not in {w.rstrip("?") for w in drawn}:
            unverified.append(f"E4 the count line names {word}, which no chart draws")
    # E5
    for tf, zs in (grade.get("zones") or {}).items():
        if len([z for z in zs if z["side"] > 0]) > 1 or len([z for z in zs if z["side"] < 0]) > 1:
            unverified.append(f"E5 {tf}: more than one zone on a side")
        for z in zs:
            if z["height"] > z["base_height"] + .011:
                unverified.append(f"E5 {tf}: a zone taller than its base")
    # E6
    need = ("side", "area", "trigger", "entry", "sl", "t1", "horizon_verdict", "state")
    missing = [k for k in need if not plan.get(k)]
    if not plan.get("t2"):
        missing.append("t2")
    if missing:
        unverified.append("E6 plan fields not available: " + ", ".join(missing))
    # E7
    budget = int(getattr(policy, "chart_label_budget", 20) or 20)
    for tf in tree["order"]:
        labels = read[tf].get("labels") or []
        if len(labels) > budget:
            keep = sorted(labels, key=lambda x: (x.get("degree", 0), -int(x["t"])))[:budget]
            read[tf]["labels"] = sorted(keep, key=lambda x: (int(x["t"]), x.get("degree", 0)))
            fixed.append(f"E7 {tf}: labels cut to {budget}")
    result = "UNVERIFIED" if unverified else ("PASS" if not fixed else f"{len(fixed)} fixed")
    return {"result": result, "fixed": fixed, "unverified": unverified, "notes": notes}
