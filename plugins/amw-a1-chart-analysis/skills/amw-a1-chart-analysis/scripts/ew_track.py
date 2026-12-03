"""Prompt 4, Part B: automatic self-correction of the wave markings (closed bars only, no look-ahead, no clock logic).

B1  The counts are re-evaluated at every closed-bar cutoff where the pivot set can change (each middle-degree pivot
    confirmation, newest `Policy.track_evaluations` of them) and at the last closed bar; the post-anchor scan reads
    every closed bar, so a crossing between two evaluations is found with its own bar.
B2  Post-anchor scan: each count is checked against all readable bars after its last anchor:
      ACTIVE       forming, its rules hold
      COMPLETED    finished (a later pivot exists), the next move under way, nothing it depends on crossed
      STALE        a level its projections depend on was crossed: price beyond the start of its last labelled leg
                   (e.g. beyond the end of B after a C label)
      INVALIDATED  a RULE level was crossed while it was forming (its invalidation, a live limit, or the start of the
                   forming leg: a motive leg's wave 2 never passes its start)
B3  When the held primary is STALE / INVALIDATED, or COMPLETED and a newer count ranks above it, or a challenger outranks a
    live primary by more than Policy.relabel_margin on Policy.relabel_confirm consecutive evaluations: re-rank and
    relabel. Hysteresis: within the margin the held count stays (no flip-flop between two counts on alternate bars).
B4  Every relabel is logged: old count, new count, trigger (rule or crossed level, price, bar index).
B5  The old count's setups are retired (INVALIDATED when its count was, never re-anchored); the new count's start fresh.
Breaks follow Policy.break_semantics: CLOSED_BAR (default) compares closes, INTRABAR the bar's high / low.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Callable

from ew_types import FAIL, Policy

ACTIVE, COMPLETED, STALE, INVALIDATED = "ACTIVE", "COMPLETED", "STALE", "INVALIDATED"
LIVE = (ACTIVE, COMPLETED)


def _row(bar) -> dict:
    return bar if isinstance(bar, dict) else {k: getattr(bar, k) for k in ("t", "open", "high", "low", "close")}


def same(a: dict | None, b: dict | None) -> bool:
    return bool(a and b) and a["pattern"] == b["pattern"] and [tuple(x[:2]) for x in a["anchors"]] == \
        [tuple(x[:2]) for x in b["anchors"]]


def summary(count: dict | None) -> dict | None:
    """A count in a few words for the relabel log: pattern, subtype and the anchor prices."""
    if not count:
        return None
    prices = [round(float(a[1]), 2) for a in count["anchors"]]
    name = str(count.get("subtype") or count["pattern"]).replace("flat_family_subtype_provisional", "flat")
    return {"pattern": count["pattern"], "subtype": count.get("subtype"), "anchors": prices,
            "label": f'{name.replace("_", " ")} ' + "-".join(f"{p:g}" for p in prices)}


def _crossed(after: list, level: float, side: int, policy: Policy):
    """First (bar index, price) after the anchor where price is beyond `level` on `side` (+1 above, -1 below)."""
    for i, r in after:
        value = r["close"] if policy.break_semantics == "CLOSED_BAR" else (r["high"] if side > 0 else r["low"])
        if side * (value - level) > 0:
            return i, value
    return None


def post_anchor_state(count: dict, rows: list[dict], policy: Policy) -> dict:
    """B2: the count's state from every closed bar after its last anchor. Returns {"state", "trigger"}."""
    anchors = count["anchors"]
    last_t = anchors[-1][0]
    after = [(i, r) for i, r in enumerate(rows) if r["t"] > last_t]
    d = count["direction"]
    legs = len(anchors) - 1
    leg_dir = d if legs % 2 == 1 else -d                      # direction of the last labelled leg
    leg_start = float(anchors[-2][1]) if legs >= 1 else None

    def hit(kind, level, side, reason):
        found = _crossed(after, float(level), side, policy)
        if not found:
            return None
        i, price = found
        return {"state": kind, "trigger": {"kind": kind, "reason": reason, "level": float(level), "price": price,
                                           "bar_index": i, "t": rows[i]["t"]}}

    if not count.get("complete"):
        checks = []
        inv = count.get("invalidation")
        if inv and inv.get("price") is not None:
            triangle = str(count["pattern"]).startswith("triangle") and inv.get("scope") == "WAVE_RULE"
            checks.append((inv["price"], d if triangle else -d, inv.get("reason") or "invalidation"))
        for lim in count.get("live_limits") or []:
            checks.append((lim["price"], leg_dir, lim.get("reason") or "live limit"))
        if leg_start is not None:
            checks.append((leg_start, -leg_dir, "price beyond the start of the forming leg: its label is invalid"))
        found = [h for h in (hit(INVALIDATED, lv, side, why) for lv, side, why in checks) if h]
        if found:
            return min(found, key=lambda h: h["trigger"]["bar_index"])
        return {"state": ACTIVE, "trigger": None}
    if leg_start is not None:
        h = hit(STALE, leg_start, -leg_dir,
                "price beyond the start of the last labelled leg (e.g. beyond the end of B after a C label): "
                "the projections that depend on it are stale")
        if h:
            return h
    return {"state": COMPLETED, "trigger": None}


def _tier(count: dict) -> tuple:
    from ew_counts import STATUS_RANK
    from ew_types import INSUFFICIENT
    missing = sum(v == INSUFFICIENT for v in count.get("rules", {}).values())
    return STATUS_RANK.get(count["status"], 9), missing


def outranks(challenger: dict, held: dict, policy: Policy) -> bool:
    """A better rule tier (status, missing evidence), or the same tier and a guide score higher by > relabel_margin."""
    tc, th = _tier(challenger), _tier(held)
    if tc != th:
        return tc < th
    return float(challenger.get("score") or 0) - float(held.get("score") or 0) > policy.relabel_margin


def evaluation_cutoffs(rows: list[dict], policy: Policy) -> list[int]:
    """Close times where the counts are re-read: the newest middle-pivot confirmations and the last closed bar."""
    from ew_pivots import multi_degree
    bars = [SimpleNamespace(**r) for r in rows]
    middle = multi_degree(bars, policy)["middle"]
    cuts = sorted({p.known for p in middle if p.known <= rows[-1]["t"]})
    cuts = cuts[-int(policy.track_evaluations):]
    if not cuts or cuts[-1] != rows[-1]["t"]:
        cuts.append(rows[-1]["t"])
    return cuts


def track(rows, policy: Policy | None = None, *, cutoff: int | None = None,
          build_fn: Callable | None = None) -> dict:
    """Replay the counts over the evaluation cutoffs with hysteresis. Returns the last build result with the held
    primary / alternate, every ranked count's `count_state`, the relabel log and the stale counts."""
    from ew_counts import build, implied_direction
    policy = policy or Policy()
    build_fn = build_fn or build
    rows = [_row(r) for r in rows if cutoff is None or _row(r)["t"] <= cutoff]
    if len(rows) < 3:
        return {"primary": None, "alternate": None, "agreement": None, "dual_plan": False, "ranked": [],
                "demoted": [], "rejected": 0, "relabels": [], "stale": [], "rejected_counts": []}
    held: dict | None = None
    streak: dict = {"key": None, "n": 0}
    log: list[dict] = []
    stale: list[dict] = []
    res: dict = {}
    for c in evaluation_cutoffs(rows, policy):
        part = [r for r in rows if r["t"] <= c]
        res = build_fn(part, policy, cutoff=c, last_price=part[-1]["close"])
        ranked = res["ranked"]
        for x in ranked:
            x["count_state"] = post_anchor_state(x, part, policy)
        eligible = [x for x in ranked if x["count_state"]["state"] in LIVE]
        top = eligible[0] if eligible else None
        if held is None:
            held, streak = top, {"key": None, "n": 0}
            continue
        current = next((x for x in ranked if same(x, held)), None)
        if current is None:                                   # no longer generated (older window / demoted): re-read
            current = dict(held)
            last_pivot = res.get("last_pivot_t")
            current["complete"] = bool(held.get("complete")) or (last_pivot is not None
                                                                   and held["anchors"][-1][0] < last_pivot)
            current["count_state"] = post_anchor_state(current, part, policy)
            if any(same(x, held) and x["status"] == FAIL for x in res.get("demoted", [])):
                current["count_state"] = {"state": INVALIDATED, "trigger": {
                    "kind": INVALIDATED, "reason": "invalidation breached", "bar_index": len(part) - 1,
                    "t": part[-1]["t"], "price": part[-1]["close"],
                    "level": (held.get("invalidation") or {}).get("price")}}
        state = current["count_state"]["state"]
        trigger = None
        if state in (STALE, INVALIDATED):
            trigger = current["count_state"]["trigger"]
            stale.append(dict(current))
        elif state == COMPLETED and top is not None and not same(top, current):
            # A finished count describes the past: it gives way when a count of the move after it exists (its last anchor
            # is newer), or when a count ranks above it.
            from ew_counts import _key
            if top["anchors"][-1][0] > current["anchors"][-1][0] or _key(top) < _key(current):
                trigger = {"kind": "COMPLETED", "reason": "the held count is complete and a newer count ranks above it",
                           "bar_index": len(part) - 1, "t": c, "price": part[-1]["close"], "level": None}
        elif state == ACTIVE and top is not None and not same(top, current) and outranks(top, current, policy):
            key = (top["pattern"], tuple(a[:2] for a in top["anchors"]))
            streak = {"key": key, "n": streak["n"] + 1 if streak["key"] == key else 1}
            if streak["n"] >= policy.relabel_confirm:
                trigger = {"kind": "OUTRANKED", "reason": f"a challenger outranked it by more than the relabel margin on "
                                                          f"{streak['n']} evaluations", "bar_index": len(part) - 1,
                           "t": c, "price": part[-1]["close"], "level": None}
        else:
            streak = {"key": None, "n": 0}
        if trigger is not None:
            new = top if top is not None and not same(top, current) else None
            log.append({"t": c, "bar_index": len(part) - 1, "old": summary(current), "new": summary(new),
                        "trigger": trigger, "old_count": current, "new_count": new})
            held, streak = new, {"key": None, "n": 0}
        else:
            held = current
    ranked = res.get("ranked", [])
    primary = next((x for x in ranked if same(x, held)), held)
    alternate = next((x for x in ranked if not same(x, primary) and x["count_state"]["state"] in LIVE), None) \
        if primary else None
    agreement = None
    if primary and alternate:
        agreement = "AGREE" if implied_direction(primary) == implied_direction(alternate) else "OPPOSE"
    return {**res, "primary": primary, "alternate": alternate, "agreement": agreement,
            "dual_plan": agreement == "OPPOSE", "relabels": log,
            "stale": [s for s in stale if not same(s, primary)][-3:]}
