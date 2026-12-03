"""Prompt 6 G1-G3, Q1-Q2, N5: several pivot readings of the same bars, the iterative cross-check, the origin check.

G1  One reading per pivot width in Policy.reading_thresholds (small to large), each with equal-extreme merging on and
    off; each reading runs the full count engine (ew_counts.build) with the next smaller width as its lower degree.
G3  Readings whose primaries differ (pattern, direction or anchors) -> AMBIGUOUS, with every distinct primary and its
    weight; never a silent pick. Agreement -> AGREED.
Q1  Pass: pool every rule-passing count of every reading (one entry per pattern + anchors) -> weight = its mean
    likelihood share over the readings where it passes x its support (the share of readings where it passes) ->
    challenge the leader: a reading in which the leader's own anchors exist as a count that FAILS a rule falsifies it
    there (x Policy.at_limit_factor, once per reading) -> re-rank.
Q2  Repeat until the order of the top counts is unchanged for Policy.stable_passes passes, or Policy.max_passes; every
    pass is logged (leader, what changed and why).
N5  Origin: a count whose first anchor lies within the largest reading's width of the first visible bar cannot be a
    confirmed swing of that reading - its origin is UNVERIFIED and the report asks for a wider view.
Closed bars only: every reading uses the same cutoff; appending later bars does not change a reading at that cutoff.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from ew_counts import build
from ew_types import FAIL, Policy

TOP = 3                                   # the order of this many leaders decides "ranking unchanged"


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


def origin_check(count: dict | None, rows: list, policy: Policy) -> dict:
    """N5: is the count's first anchor a confirmed swing, or only the edge of the visible bars?"""
    if not count or not rows:
        return {"status": "NONE"}
    first_t = count["anchors"][0][0]
    times = [r["t"] if isinstance(r, dict) else r.t for r in rows]
    edge = max(int(w) for w in policy.reading_thresholds)
    pos = times.index(first_t) if first_t in times else 0
    if pos < edge:
        return {"status": "UNVERIFIED", "bars_from_edge": pos,
                "ask": "the origin is at the edge of the visible bars - add earlier bars (a wider view)"}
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
    nesting(readings)
    out = combine(readings, policy)
    out["origin"] = origin_check(out["primary"], [vars(r) for r in rows], policy)
    return out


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


def nesting(readings: list[dict]) -> None:
    """G2: each reading's primary must fit as one leg of a count in the next larger reading (same merge setting);
    one that does not is marked NOT_NESTED (its pooled weight is cut once); the largest reading has nothing above it
    (UNCHECKED). Its own legs' match with the smaller reading is the subdivision evidence (ew_patterns)."""
    widths = sorted({r["width"] for r in readings})
    for r in readings:
        up = [x for x in readings if x["merge_equal"] == r["merge_equal"] and
              widths.index(x["width"]) == widths.index(r["width"]) + 1]
        if not r["primary"]:
            r["nesting"] = None
        elif not up:
            r["nesting"] = "UNCHECKED"
        else:
            r["nesting"] = "FITS" if fits_as_leg(r["primary"], up[0]["ranked"]) else "NOT_NESTED"


def combine(readings: list[dict], policy: Policy) -> dict:
    """G3 + Q: agreement over the readings, the pooled ranking (cross-checked) and the pass log."""
    primaries = {}
    for r in readings:
        k = _primary_key(r["primary"])
        if k is not None:
            primaries.setdefault(k, []).append(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}")
    pooled, passes = cross_check(readings, policy)
    leader = pooled[0] if pooled else None
    agreement = "AGREED" if len(primaries) == 1 else "AMBIGUOUS" if primaries else "NONE"
    by_primary = []
    for k, names in primaries.items():
        match = next((p for p in pooled if _primary_key(p["count"]) == k), None)
        by_primary.append({"pattern": k[0], "direction": k[1], "readings": names,
                           "weight": match["weight"] if match else 0.0})
    by_primary.sort(key=lambda x: -x["weight"])
    return {"readings": [{k: v for k, v in r.items() if k not in ("ranked", "failed_keys")} for r in readings],
            "agreement": agreement, "primaries": by_primary, "pooled": pooled[:12], "passes": passes,
            "primary": leader["count"] if leader else None,
            "alternate": pooled[1]["count"] if len(pooled) > 1 else None}


def _rejected_keys(reading: dict) -> set:
    out = set()
    for c in reading.get("rejected_counts", []):
        out.add((c["pattern"], tuple(round(float(x), 6) for x in c["anchors"])))
    return out


def cross_check(readings: list[dict], policy: Policy) -> tuple[list[dict], list[dict]]:
    """Q1 / Q2: the pooled ranking and the pass log."""
    pool: dict[tuple, dict] = {}
    n = len(readings) or 1
    for r in readings:
        # What a reading puts forward: its primary and alternate, sharing 100 % by their likelihood (an alternate
        # without a likelihood, or a primary alone, gets the whole share).
        peers = [c for c in (r["primary"], r.get("alternate")) if c and c.get("status") != FAIL]
        total = sum(float(c.get("weight_raw", 0.0)) for c in peers)
        for c in peers:
            e = pool.setdefault(_key(c), {"count": c, "shares": [], "readings": [], "widths": [], "penalty": 1.0,
                                          "falsified": []})
            e["shares"].append(100.0 * float(c.get("weight_raw", 0.0)) / total if total else 100.0 / len(peers))
            e["widths"].append(r["width"])
            if c is r["primary"] and r.get("nesting") == "NOT_NESTED" and "nesting" not in e["falsified"]:
                e["falsified"].append("nesting")
                e["penalty"] *= policy.at_limit_factor           # G2: not one leg of the larger reading
            e["readings"].append(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}")
    rejected = [(f"w{r['width']}{'' if r['merge_equal'] else ' unmerged'}", _rejected_keys(r)) for r in readings]

    def weigh():
        for e in pool.values():
            support = len(e["readings"]) / n
            e["raw"] = (sum(e["shares"]) / n) * e["penalty"] * (0.5 + 0.5 * support)   # absent readings count 0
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
                    lead["penalty"] *= policy.at_limit_factor
                    changed.append(f"{lead['count']['pattern']} fails a rule in reading {name}")
        ranked = weigh()
        now = [_key(e["count"]) for e in ranked[:TOP]]
        stable = stable + 1 if now == order and not changed else 1      # this pass starts a new stable run
        order = now
        passes.append({"pass": k, "leader": ranked[0]["count"]["pattern"] if ranked else None,
                       "leader_weight": ranked[0]["weight"] if ranked else None, "changed": changed or ["no change"]})
        if stable >= policy.stable_passes:
            break
    return ranked, passes
