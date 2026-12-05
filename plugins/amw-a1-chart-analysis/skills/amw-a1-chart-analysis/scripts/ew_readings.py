"""Prompt 6 G1-G3, Q1-Q2, N5: several pivot readings of the same bars, the iterative cross-check, the origin check.

G1  One reading per pivot width in Policy.reading_thresholds (small to large), each with equal-extreme merging on and
    off; each reading runs the full count engine (ew_counts.build) with the next smaller width as its lower degree.
G3  Readings whose primaries differ (pattern, direction or anchors) -> AMBIGUOUS, with every distinct primary and its
    weight; never a silent pick. Agreement -> AGREED.
Q1  Pass: pool every rule-passing count of every reading (one entry per pattern + anchors) -> weight = its mean
    likelihood share over the readings where it passes x its support (the share of readings where it passes) ->
    challenge the leader: a reading in which the leader's own anchors exist as a count that FAILS a rule falsifies it
    there (x Policy.falsified_factor, once per reading); then every alternate challenges it by price (its own
    invalidation crossed, or an alternate's confirmation crossed while the leader's is not; ew_readings.challenge,
    x Policy.falsified_factor once per challenge) -> re-rank.
Q2  Repeat until the order of the top Policy.ranking_top counts is unchanged for Policy.stable_passes passes, or
    Policy.max_passes; every pass is logged (leader, what changed and why).
N5  Origin: a count's first anchor is VERIFIED only when it is a confirmed swing extreme (window pivot) of the largest
    reading; otherwise - e.g. within that width of the first visible bar - it is UNVERIFIED and the report asks for a
    wider view (wider_view() then logs how the counts relabel once earlier bars are added).
Closed bars only: every reading uses the same cutoff; appending later bars does not change a reading at that cutoff.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from ew_counts import build
from ew_types import FAIL, Policy

TOP = 3                                   # the default of Policy.ranking_top (kept for callers that import it)


def _key(count: dict) -> tuple:
    return (count["pattern"], count.get("direction"), tuple((a[0], round(float(a[1]), 6)) for a in count["anchors"]))


def _primary_key(count: dict | None) -> tuple | None:
    if not count:
        return None
    a = count["anchors"]
    return (count["pattern"], count.get("direction"), a[0][0], a[-1][0])


def reading_policies(policy: Policy) -> list[tuple[int, bool, Policy]]:
    widths = sorted({int(w) for w in policy.reading_thresholds})
    out = []
    for k, w in enumerate(widths):
        lower = widths[k - 1] if k else max(1, w // 2)
        higher = widths[k + 1] if k + 1 < len(widths) else w * 2
        for merge in (True, False):
            out.append((w, merge, replace(policy, degree_widths={"higher": higher, "middle": w, "lower": lower},
                                          merge_equal_extremes=merge, degree_ladder=())))
    return out


ASK_WIDER = "the origin is at the edge of the visible bars - add earlier bars (a wider view)"


def origin_check(count: dict | None, rows: list, policy: Policy) -> dict:
    """N5: is the count's first anchor a confirmed swing extreme of the larger reading, or only the edge of the visible
    bars? Confirmed = a window pivot (ew_pivots.pivots, `width` bars on both sides) of the largest reading width, of the
    anchor's own kind (an edge extreme added by with_extremes is not confirmed). Rows without prices: only the bar
    distance from the first visible bar can be judged (the largest width)."""
    if not count or not rows:
        return {"status": "NONE"}
    first_t = count["anchors"][0][0]
    as_ns = [SimpleNamespace(**r) if isinstance(r, dict) else r for r in rows]
    times = [r.t for r in as_ns]
    edge = max(int(w) for w in policy.reading_thresholds)
    pos = times.index(first_t) if first_t in times else 0
    if pos < edge:
        return {"status": "UNVERIFIED", "bars_from_edge": pos, "ask": ASK_WIDER}
    if all(hasattr(r, "high") and hasattr(r, "low") for r in as_ns):
        from ew_pivots import pivots
        a = count["anchors"]
        kind = None
        if len(a) > 1:
            kind = "LOW" if a[1][1] > a[0][1] else "HIGH"           # the origin of an up count is a low
        confirmed = [p for p in pivots(as_ns, edge, "higher", merge_equal=policy.merge_equal_extremes)
                     if p.t == first_t and (kind is None or p.kind == kind)]
        if not confirmed:
            return {"status": "UNVERIFIED", "bars_from_edge": pos,
                    "ask": f"the origin is not a confirmed swing of the largest reading (w{edge}) - add earlier bars "
                           "(a wider view)"}
        return {"status": "VERIFIED", "bars_from_edge": pos, "confirmed_swing": f"w{edge}"}
    return {"status": "VERIFIED", "bars_from_edge": pos}


def run(bars, policy: Policy | None = None, *, cutoff: int | None = None, last_price: float | None = None) -> dict:
    policy = policy or Policy()
    rows = [SimpleNamespace(**b) if isinstance(b, dict) else b for b in bars]
    rows = [r for r in rows if cutoff is None or r.t <= cutoff]
    readings = []
    for width, merge, pol in reading_policies(policy):
        out = build(rows, pol, cutoff=cutoff, last_price=last_price)
        readings.append({"width": width, "merge_equal": merge, "primary": out["primary"], "alternate": out["alternate"],
                         "ranked": out["ranked"], "failed_keys": {_key(c) for c in out.get("_failed", [])},
                         "rejected_counts": out.get("rejected_counts", [])})
    nesting(readings, policy)
    out = combine(readings, policy, bars=rows)
    out["origin"] = origin_check(out["primary"], [vars(r) for r in rows], policy)
    out["five_position"] = five_positions(out, readings, policy)
    out["after_motive"] = after_motive_labels(rows, policy, cutoff=cutoff)
    return out


def after_motive_labels(rows: list, policy: Policy, *, cutoff: int | None = None) -> dict | None:
    """Prompt 9 E4 / K-E4 (EWP-C0) in the engine: after a complete motive move, a five against it is "A or 1" (never a
    complete correction) and the three that follows is "B" (ew_ewp.after_motive), read on each reading's swings from
    the smallest width up; the first reading where the sequence reads is reported with its width."""
    from ew_ewp import after_motive
    from ew_pivots import multi_degree
    for width, merge, pol in reading_policies(policy):
        if not merge:
            continue
        got = after_motive(multi_degree(rows, pol, cutoff=cutoff)["middle"], pol)
        if got:
            return {**got, "reading": f"w{width}"}
    return None


def five_positions(out: dict, readings: list[dict], policy: Policy | None = None) -> dict:
    """Prompt 9 E4 (EWP-C0): a complete five (primary / alternate) is placed in the next larger reading (same merge
    setting) before it may state the larger trend; a five that does not fit there is "A or 1", never a complete
    correction (ew_ewp.five_position)."""
    from ew_ewp import five_position
    widths = {_key(e["count"]): e["widths"] for e in out.get("pooled") or []}
    res = {}
    for role in ("primary", "alternate"):
        c = out.get(role)
        if not c:
            continue
        w = max(widths.get(_key(c)) or [0])
        up = sorted({r["width"] for r in readings if r["width"] > w})
        larger = [x for r in readings if up and r["width"] == up[0] for x in (r.get("ranked") or [])]
        got = five_position(c, larger, policy)
        if got is not None:
            res[role] = got
    return res


def fits_as_leg(count: dict, larger: list[dict]) -> bool:
    """G2: the count's first and last anchors are two consecutive anchors (one leg) of a rule-passing count of the
    larger reading."""
    a0, a1 = count["anchors"][0][0], count["anchors"][-1][0]
    for c in larger:
        if c.get("status") == FAIL:
            continue
        times = [x[0] for x in c["anchors"]]
        if any(t0 == a0 and t1 == a1 for t0, t1 in zip(times, times[1:])):
            return True
    return False


def nesting(readings: list[dict], policy: Policy | None = None) -> None:
    """G2: every count a reading puts forward (its primary and its alternate) must fit as one leg of a rule-passing
    count of the next larger reading (same merge setting). One that does not is NOT_NESTED: it is not accepted
    (Policy.nesting_reject; off = its pooled weight x Policy.nesting_factor). The largest reading - or a larger reading
    with no rule-passing count to nest into - has nothing to check against (UNCHECKED, never assumed). The count's own
    legs' match with the smaller reading is its subdivision evidence (unread inner swings stay UNVERIFIED)."""
    widths = sorted({r["width"] for r in readings})
    for r in readings:
        up = [x for x in readings if x["merge_equal"] == r["merge_equal"] and
              widths.index(x["width"]) == widths.index(r["width"]) + 1]
        larger = [c for c in (up[0].get("ranked") or []) if c.get("status") != FAIL] if up else []
        r["nesting_by_key"] = {}
        for c in (r.get("primary"), r.get("alternate")):
            if c:
                r["nesting_by_key"][_key(c)] = "UNCHECKED" if not larger else \
                    "FITS" if fits_as_leg(c, larger) else "NOT_NESTED"
        r["nesting"] = r["nesting_by_key"].get(_key(r["primary"])) if r.get("primary") else None


def combine(readings: list[dict], policy: Policy, *, bars=None) -> dict:
    """G3 + Q: agreement over the readings, the pooled ranking (cross-checked) and the pass log."""
    primaries = {}
    for r in readings:
        k = _primary_key(r["primary"])
        if k is not None and not _rejected_by_nesting(r, r["primary"], policy):
            primaries.setdefault(k, []).append(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}")
    pooled, passes = cross_check(readings, policy, bars=bars)
    leader = pooled[0] if pooled else None
    agreement = "AGREED" if len(primaries) == 1 else "AMBIGUOUS" if primaries else "NONE"
    by_primary = []
    for k, names in primaries.items():
        match = next((p for p in pooled if _primary_key(p["count"]) == k), None)
        by_primary.append({"pattern": k[0], "direction": k[1], "readings": names,
                           "weight": match["weight"] if match else 0.0})
    by_primary.sort(key=lambda x: -x["weight"])
    not_nested = [f"{c['pattern']} {c['anchors'][0][1]:g}-{c['anchors'][-1][1]:g} "
                  f"(w{r['width']}{'' if r['merge_equal'] else ' unmerged'})"
                  for r in readings for c in (r.get("primary"), r.get("alternate"))
                  if c and (r.get("nesting_by_key") or {}).get(_key(c)) == "NOT_NESTED"]
    return {"readings": [{k: v for k, v in r.items() if k not in ("ranked", "failed_keys", "nesting_by_key")}
                         for r in readings], "not_nested": not_nested,
            "agreement": agreement, "primaries": by_primary, "pooled": pooled[:12], "passes": passes,
            "primary": leader["count"] if leader else None,
            "alternate": pooled[1]["count"] if len(pooled) > 1 else None}


def _rejected_keys(reading: dict) -> set:
    out = set()
    for c in reading.get("rejected_counts", []):
        out.add((c["pattern"], tuple(round(float(x), 6) for x in c["anchors"])))
    return out


def _nest_state(r: dict, c: dict) -> str | None:
    by = r.get("nesting_by_key")
    if by is not None:
        return by.get(_key(c))
    return r.get("nesting") if c is r.get("primary") else None


def _rejected_by_nesting(r: dict, c: dict | None, policy: Policy) -> bool:
    return bool(c) and policy.nesting_reject and _nest_state(r, c) == "NOT_NESTED"


def _last_leg_dir(count: dict) -> int:
    a = count["anchors"]
    return 1 if a[-1][1] > a[-2][1] else -1


def _closes_after(bars, t) -> list[float]:
    return [float(b["close"] if isinstance(b, dict) else b.close) for b in bars or []
            if (b["t"] if isinstance(b, dict) else b.t) > t]


def challenge(lead: dict, others: list[dict], bars) -> list[str]:
    """Q1: try to falsify the leader with every alternate (by price, closed bars only): the leader's own invalidation
    crossed by a close after its last anchor, or an alternate's confirmation crossed by a close after that
    alternate's last anchor while the leader's confirmation is still not crossed. Returns what falsified it."""
    if not bars or len(lead["anchors"]) < 2:
        return []
    out = []
    d = _last_leg_dir(lead)
    closes = _closes_after(bars, lead["anchors"][-1][0])
    inv = (lead.get("invalidation") or {}).get("price")
    if inv is not None and any((x - inv) * -d > 0 for x in closes):
        out.append(f"{lead['pattern']}: a close beyond its invalidation {round(float(inv), 2)}")
    conf = (lead.get("confirmation") or {}).get("price")
    lead_confirmed = conf is not None and any((x - conf) * d > 0 for x in closes)
    for o in others:
        oc = (o.get("confirmation") or {}).get("price")
        if oc is None or lead_confirmed or len(o["anchors"]) < 2:
            continue
        od = _last_leg_dir(o)
        if any((x - oc) * od > 0 for x in _closes_after(bars, o["anchors"][-1][0])):
            out.append(f"alternate {o['pattern']} confirmed by a close beyond {round(float(oc), 2)}")
    return out


def cross_check(readings: list[dict], policy: Policy, *, bars=None) -> tuple[list[dict], list[dict]]:
    """Q1 / Q2: the pooled ranking and the pass log."""
    pool: dict[tuple, dict] = {}
    n = len(readings) or 1
    for r in readings:
        # What a reading puts forward: its primary and alternate, sharing 100 % by their likelihood (an alternate
        # without a likelihood, or a primary alone, gets the whole share). G2: a count that does not nest in the
        # larger reading is not accepted (Policy.nesting_reject) or weighs less (x Policy.nesting_factor).
        peers = [c for c in (r["primary"], r.get("alternate")) if c and c.get("status") != FAIL
                 and not _rejected_by_nesting(r, c, policy)]
        total = sum(float(c.get("weight_raw", 0.0)) for c in peers)
        for c in peers:
            e = pool.setdefault(_key(c), {"count": c, "shares": [], "readings": [], "widths": [], "penalty": 1.0,
                                          "falsified": []})
            e["shares"].append(100.0 * float(c.get("weight_raw", 0.0)) / total if total else 100.0 / len(peers))
            e["widths"].append(r["width"])
            if _nest_state(r, c) == "NOT_NESTED" and "nesting" not in e["falsified"]:
                e["falsified"].append("nesting")
                e["penalty"] *= policy.nesting_factor             # G2: not one leg of the larger reading
            e["readings"].append(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}")
    rejected = [(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}", _rejected_keys(r)) for r in readings]
    floor = float(policy.support_floor)

    def weigh():
        for e in pool.values():
            support = len(e["readings"]) / n
            e["raw"] = (sum(e["shares"]) / n) * e["penalty"] * (floor + (1 - floor) * support)   # absent readings 0
        total = sum(e["raw"] for e in pool.values()) or 1.0
        for e in pool.values():
            e["weight"] = round(100.0 * e["raw"] / total, 1)
        # Ties: the count put forward by the larger reading first (the chart is read at the largest degree that still
        # shows enough swings - OPEN_QUESTIONS Q22), then the one that starts earlier (more of the chart explained).
        return sorted(pool.values(), key=lambda e: (-round(e["raw"], 6), -max(e["widths"]), e["count"]["anchors"][0][0]))

    passes, stable, order = [], 0, None
    ranked = weigh()
    for k in range(1, policy.max_passes + 1):
        changed = []
        if ranked:
            lead = ranked[0]
            plain = (lead["count"]["pattern"], tuple(round(float(a[1]), 6) for a in lead["count"]["anchors"]))
            for name, keys in rejected:
                if plain in keys and name not in lead["falsified"]:
                    lead["falsified"].append(name)
                    lead["penalty"] *= policy.falsified_factor
                    changed.append(f"{lead['count']['pattern']} fails a rule in reading {name}")
            # Q1: challenged by every alternate (price evidence after the anchors, closed bars only).
            for why in challenge(lead["count"], [e["count"] for e in ranked[1:]], bars):
                if why not in lead["falsified"]:
                    lead["falsified"].append(why)
                    lead["penalty"] *= policy.falsified_factor
                    changed.append(why)
        ranked = weigh()
        now = [_key(e["count"]) for e in ranked[:policy.ranking_top]]
        stable = stable + 1 if now == order and not changed else 1      # this pass starts a new stable run
        order = now
        passes.append({"pass": k, "leader": ranked[0]["count"]["pattern"] if ranked else None,
                       "leader_weight": ranked[0]["weight"] if ranked else None, "changed": changed or ["no change"]})
        if stable >= policy.stable_passes:
            break
    return ranked, passes


def _label_set(pattern: str) -> list[str]:
    if "triangle" in pattern:
        return ["0", "A", "B", "C", "D", "E"]
    if pattern.startswith(("double_", "triple_")):
        return ["0", "W", "X", "Y", "X", "Z"]
    if pattern in ("zigzag", "flat") or "flat" in pattern:
        return ["0", "A", "B", "C"]
    return ["0", "1", "2", "3", "4", "5"]


def relabel_log(cut: dict | None, wide: dict | None) -> list[dict]:
    """K-J: how each anchor of the narrow view's count reads in the wider view's count: the same anchor (its label at
    the wider count), a sub-wave strictly inside one wider leg ("inside wave <label>"), or outside the wider count."""
    if not cut or not wide:
        return []
    names_c, names_w = _label_set(cut["pattern"]), _label_set(wide["pattern"])
    wt = [a[0] for a in wide["anchors"]]
    out = []
    for k, (t, price, *_rest) in enumerate(cut["anchors"]):
        row = {"t": t, "price": float(price), "was": f"{names_c[k]} ({cut['pattern']})"}
        if t in wt:
            row["now"] = f"{names_w[wt.index(t)]} ({wide['pattern']})"
        else:
            leg = next((j for j in range(len(wt) - 1) if wt[j] < t < wt[j + 1]), None)
            row["now"] = f"sub-wave inside wave {names_w[leg + 1]} ({wide['pattern']})" if leg is not None else \
                "outside the wider count"
        out.append(row)
    return out


def wider_view(narrow_rows, wide_rows, policy: Policy | None = None, *, cutoff: int | None = None) -> dict:
    """N5 / K-J: the same chart read on the visible bars and with earlier bars added. Returns both origins, whether the
    origin moved (to an earlier confirmed swing), and the relabel log of the narrow view's count."""
    policy = policy or Policy()
    narrow, wide = run(narrow_rows, policy, cutoff=cutoff), run(wide_rows, policy, cutoff=cutoff)
    n0 = narrow["primary"]["anchors"][0] if narrow["primary"] else None
    w0 = wide["primary"]["anchors"][0] if wide["primary"] else None
    return {"narrow": {"origin": narrow["origin"], "primary": narrow["primary"]},
            "wide": {"origin": wide["origin"], "primary": wide["primary"]},
            "origin_moved": bool(n0 and w0 and w0[0] < n0[0]),
            "relabel": relabel_log(narrow["primary"], wide["primary"])}
