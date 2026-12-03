"""One entry point for the Elliott-wave engine (M1-M10) used by analyze.py, advance_plans.py, screenshot_bundle.py,
overlay.py and auto_chart.py.

run(bars, data, cutoff) -> {"primary", "alternate", "agreement", "dual_plan", "levels", "clusters", "channels",
"thrust", "setups", "confirmations", "management", "policy", "warnings"}.

Context for the A1 lifecycle only: it never changes the A1 status, never sizes, never places orders
(execution_eligible is always False, C3). Closed bars up to `cutoff` only (C1). No clock logic (C2).
"""
from __future__ import annotations

import ew_channels as ch
import ew_lines as bl
import ew_fib as fib
from ew_counts import build
from ew_track import track
from types import SimpleNamespace

from ew_types import Policy

MOTIVE = ("impulse", "extended_1", "extended_3", "extended_5", "truncated")
DIAGONAL = ("leading", "ending")


def _row(bar) -> dict:
    return bar if isinstance(bar, dict) else {k: getattr(bar, k) for k in ("t", "open", "high", "low", "close")}


def base_pattern(name: str) -> str:
    """Validator output names (ending_contracting, expanded_flat, barrier_triangle...) -> M2 pattern names."""
    name = str(name)
    for base in ("leading", "ending"):
        if name.startswith(base):
            return base
    if "flat" in name:
        return "flat"
    if name.endswith("triangle") or name.startswith("triangle"):
        return "triangle"
    return name


def count_levels(count: dict | None) -> list[dict]:
    """M5 levels for the next leg of one count (projections are dashed on the chart; observed anchors solid)."""
    if not count:
        return []
    p = [a[1] for a in count["anchors"]]
    d, n, pattern = count["direction"], len(p), count["pattern"]
    out: list[dict] = []
    if pattern in MOTIVE or pattern in DIAGONAL:
        extended = int(pattern[-1]) if pattern.startswith("extended_") else None
        if n == 2:
            out = [lv for lv in fib.retracements(p, d) if lv["name"].startswith("w2")]
        elif n == 3:
            out = fib.wave3_levels(p, d)
        elif n == 4:
            out = [lv for lv in fib.retracements(p, d) if lv["name"].startswith("w4")]
        elif n == 5:
            out = fib.wave5_levels(p, d, extended) + fib.dividers(p[0], p[3], p[4], d)
        else:
            out = [lv for lv in fib.retracements(p, d) if lv["name"].startswith("impulse")]
    elif pattern == "zigzag" and n >= 3:
        out = fib.zigzag_levels(p[0], p[1], p[2], d)
    elif pattern == "flat" and n >= 2:
        b = p[2] if n >= 3 else None
        out = fib.expanded_flat_levels(p[0], p[1], b, d) + fib.regular_flat_levels(p[0], p[1], b, d)
        if n >= 3:
            out = [lv for lv in out if not lv["name"].startswith("B")]
    elif pattern == "double_zigzag" and n >= 3:
        out = fib.double_zigzag_levels(p[0], p[1], p[2], d)
    elif pattern == "triple_zigzag" and n >= 5:
        out = fib.triple_zigzag_levels(p[0], p[1], p[2], p[3], p[4], d)
    elif pattern.startswith("triangle") and 3 <= n < 6:
        kind = "expanding" if "expanding" in str(count.get("subtype")) else "contracting"
        out = fib.triangle_leg_levels(p, kind)
    for lv in out:
        lv["count"] = pattern
    return out


def book_lines(count: dict | None, bars: list[dict], policy: Policy) -> dict | None:
    """Prompt 8: the book's lines of one count (ew_lines.book_lines) on the closed bars; None without a count."""
    if not count:
        return None
    imap = {b["t"]: i for i, b in enumerate(bars)}
    pts = [(imap.get(a[0]), a[1]) for a in count["anchors"]]
    if any(x is None for x, _ in pts):
        return None
    return bl.book_lines(count["pattern"], count["direction"], pts, bars, policy)


def channels(count: dict | None, bars: list[dict], policy: Policy, report: dict | None = None) -> list[dict]:
    """The book lines as two-point segments (first anchor -> last closed bar) for the chart: solid base / 2-4 / B-D,
    dashed parallels; the label carries the line's value at the last bar. No line for a form without a book
    construction (prompt 8 CH9)."""
    report = report if report is not None else book_lines(count, bars, policy)
    if not report:
        return []
    end = len(bars) - 1
    out = []
    for ln in report["lines"]:
        x0 = min(a["bar"] for a in ln["anchors"]) if ln["kind"] != "parallel" else min(
            [a["bar"] for a in ln["anchors"]] + [ln["line"]["p1"][0]])
        # CH-OUT: the part beyond the count's last pivot is the projection - drawn lighter (light_from = its first
        # segment); the chart has no space right of the last closed bar, so the projection ends there.
        xp = max(x0, max(a["bar"] for a in report_anchors(report)))
        pts = [(bars[x0]["t"], bl.ch.value_at(ln["line"], x0))]
        if x0 < xp < end:
            pts.append((bars[xp]["t"], round(bl.ch.value_at(ln["line"], xp), 2)))
        pts.append((bars[end]["t"], ln["value_last"]))
        out.append({"name": ln["name"], "points": pts, "light_from": len(pts) - 2 if xp < end else None,
                    "style": ln["style"], "projected": ln["kind"] == "parallel", "value_last": ln["value_last"]})
    return out


def report_anchors(report: dict) -> list[dict]:
    """Every pivot anchor the report's lines use (the count's last pivot ends the observed part of a line)."""
    return [a for ln in report["lines"] for a in ln["anchors"]]


def prior_lines(primary: dict | None, ranked: list, bars: list[dict], policy: Policy) -> dict | None:
    """Prompt 8 reference check: the lines of the motive wave the primary correction corrects - a ranked motive count
    (impulse / diagonal, rules passed) ending at the primary's first anchor. None when the primary is itself motive
    or no such count exists (no line from pivots that are not a wave of a rule-valid count, CH9)."""
    if not primary or primary["pattern"] in MOTIVE or primary["pattern"] in DIAGONAL:
        return None
    t0 = primary["anchors"][0][0]
    for c in ranked:
        if (c["pattern"] in MOTIVE or c["pattern"] in DIAGONAL) and c["anchors"][-1][0] == t0:
            return {"count": c["pattern"], "anchors": [a[1] for a in c["anchors"]], "report": book_lines(c, bars, policy)}
    return None


def lines_log(relabels: list, bars: list[dict], policy: Policy) -> list[dict]:
    """CH10: each relabel removes every line of the old count and builds the new count's lines (logged)."""
    out = []
    for e in relabels:
        cut = bars[:e["bar_index"] + 1] if isinstance(e.get("bar_index"), int) else bars   # no look-ahead
        old = book_lines(e.get("old_count"), cut, policy)
        new_count = e.get("new_count")
        new = book_lines(new_count, cut, policy) if new_count else None
        out.append({"t": e.get("t"), "bar_index": e.get("bar_index"), **bl.relabel_change(old, new)})
    return out


def thrust(count: dict | None, bars: list[dict]) -> dict | None:
    """Minimum thrust after a complete 5-leg triangle (start of A + ends of A..E)."""
    if not count or not count["pattern"].startswith("triangle") or len(count["anchors"]) != 6:
        return None
    imap = {b["t"]: i for i, b in enumerate(bars)}
    pts = [(imap.get(a[0]), a[1]) for a in count["anchors"]]
    if any(x is None for x, _ in pts):
        return None
    kind = "expanding" if "expanding" in str(count.get("subtype")) else "contracting"
    lv = fib.triangle_thrust(pts, -count["direction"], kind)
    lv["t"] = count["anchors"][-1][0]
    return lv


CLUSTER_MIN_LEVELS, CLUSTER_MIN_SOURCES = 3, 2           # notes_FibDecks C2


def cluster_band(count: dict | None, policy: Policy) -> float | None:
    """Price band = policy.cluster_tolerance x |reference swing|; the reference swing is the count's full price range
    (highest minus lowest anchor). P0 -> last collapses at a B wave, so the range is used (v0.9.2 calibration)."""
    if policy.cluster_tolerance is None or not count or len(count["anchors"]) < 2:
        return None
    prices = [a[1] for a in count["anchors"]]
    return policy.cluster_tolerance * (max(prices) - min(prices))


def price_clusters(levels: list[dict], count: dict | None, policy: Policy) -> list[dict]:
    """M5 clusters inside the band, kept only with >= 3 levels from >= 2 different source swings (anchor sets)."""
    band = cluster_band(count, policy)
    if band is None:
        return []
    out = []
    for c in fib.clusters(levels, band):
        sources = {lv["anchors"] for lv in c["levels"]}
        if c["count"] >= CLUSTER_MIN_LEVELS and len(sources) >= CLUSTER_MIN_SOURCES:
            out.append(dict(c, band=band))
    return out


def run(bars, data: dict | None = None, cutoff: int | None = None, ranked: dict | None = None) -> dict:
    """ranked: an ew_counts.rank result to use instead of the automatic counts (analyst hypotheses, v0.9.1)."""
    data = data or {}
    policy = Policy.from_data(data)
    rows = [_row(b) for b in bars if cutoff is None or _row(b)["t"] <= cutoff]
    if len(rows) < 3:
        return {"primary": None, "alternate": None, "agreement": None, "dual_plan": False, "levels": [],
                "clusters": [], "channels": [], "thrust": None, "setups": [], "confirmations": [],
                "management": [], "ranked": [], "demoted": [], "rejected": 0,
                "policy": policy.as_dict(), "warnings": ["not enough closed bars"],
                "execution_eligible": False}
    last = rows[-1]["close"]
    # Prompt 4, Part B: automatic counts are tracked over the closed-bar cutoffs (states, hysteresis, relabel log).
    counts = ranked if ranked is not None else track(rows, policy, cutoff=cutoff)
    degree = int(policy.degree_widths.get("middle", 0))
    if ranked is None and policy.degree_ladder:
        counts, policy, degree = pick_degree(rows, policy, counts, cutoff)
    primary, alternate = counts["primary"], counts["alternate"]
    lines = {"primary": book_lines(primary, rows, policy), "alternate": book_lines(alternate, rows, policy)}
    lines["prior"] = prior_lines(primary, counts.get("ranked", []), rows, policy)
    levels = count_levels(primary) + [dict(lv, alternate=True) for lv in count_levels(alternate)]
    # Prompt 8 CH-OUT: channel targets join the target clusters as one more independent anchor set.
    levels += bl.channel_levels(lines["primary"] or {}, (primary or {}).get("pattern"))
    out = {"primary": primary, "alternate": alternate, "agreement": counts["agreement"],
           "dual_plan": counts["dual_plan"], "demoted": counts["demoted"], "rejected": counts["rejected"],
           "ranked": counts["ranked"],
           "levels": levels, "clusters": price_clusters(levels, primary, policy),
           "channels": channels(primary, rows, policy, lines["primary"])
                       + [dict(c, name="Alt " + c["name"], alternate=True)
                          for c in channels(alternate, rows, policy, lines["alternate"])]
                       + [dict(c, name="Prior " + c["name"], prior=True)
                          for c in channels(None, rows, policy, (lines["prior"] or {}).get("report"))],
           "lines": lines, "lines_log": lines_log(counts.get("relabels", []), rows, policy),
           "thrust": thrust(primary, rows) or thrust(alternate, rows),
           "relabels": [{k: v for k, v in e.items() if k not in ("old_count", "new_count")} for e in counts.get("relabels", [])],
           "stale": [stale_view(c) for c in counts.get("stale", [])],
           "rejected_counts": counts.get("rejected_counts", []),
           "count_state": (primary or {}).get("count_state"),
           "degree_width": degree,
           "retired_setups": [],
           "setups": [], "confirmations": [], "management": [], "policy": policy.as_dict(),
           "warnings": (primary or {}).get("warnings", []), "execution_eligible": False}
    _attach_m7_m9(out, rows, data, policy)
    _retire_setups(out, counts.get("relabels", []), rows, policy)
    if ranked is None and data.get("full_engine", True):
        out["full"] = _full(rows, data, cutoff)
    return out


def _full(rows: list[dict], data: dict, cutoff: int | None) -> dict:
    """Prompt 6: the readings, the cross-check, the matrix of the latest correction, the verification (ew_full)."""
    from ew_full import analyze, marathi_tables
    rep = analyze(rows, data, cutoff=cutoff)
    rd = rep["readings"]
    return {"agreement": rd["agreement"], "primaries": rd["primaries"], "passes": rd["passes"], "origin": rd["origin"],
            "pooled": [{"pattern": e["count"]["pattern"], "anchors": [a[1] for a in e["count"]["anchors"]],
                        "weight": e["weight"], "readings": e["readings"], "why": e["count"].get("why_text")}
                       for e in rd["pooled"][:4]],
            "matrix": None if not rep["matrix"] else {
                "position": rep["matrix"]["position"], "levels": rep["matrix"]["levels"],
                "rows": [{"form": r["form"], "parts": r["parts"], "result": r["result"], "weight": r.get("weight"),
                          "character": r["character"], "depth": r["depth"], "failed_ids": r.get("failed_ids", [])}
                         for r in rep["matrix"]["rows"]]},
            "scenarios": rep["scenarios"], "verification": rep["verification"], "status": rep["status"],
            "marathi": marathi_tables(rep)}


def pick_degree(rows: list[dict], policy: Policy, counts: dict, cutoff: int | None) -> tuple[dict, Policy, int]:
    """K-E: the largest middle width (configured or on the ladder) whose alternating swings number at least
    policy.min_degree_swings on these bars; the counts are read again there (lower = the next smaller width)."""
    from ew_pivots import alternate, pivots, with_extremes
    bars = [SimpleNamespace(**r) for r in rows]
    base = int(policy.degree_widths["middle"])
    widths = sorted({base, *(int(w) for w in policy.degree_ladder if int(w) > base)})
    chosen, lower = base, int(policy.degree_widths["lower"])
    for prev, width in zip([None, *widths], widths):
        swings = with_extremes(alternate(pivots(bars, width, "middle", cutoff=cutoff)), bars, "middle", cutoff=cutoff)
        if width != base and len(swings) >= policy.min_degree_swings:
            chosen, lower = width, int(prev)
    if chosen == base:
        return counts, policy, base
    p = Policy(**{**policy.as_dict(), "degree_widths": {"lower": lower, "middle": chosen, "higher": 2 * chosen}})
    return track(rows, p, cutoff=cutoff), p, chosen


def stale_view(count: dict) -> dict:
    """A count that was primary and went STALE / INVALIDATED: its anchors and its levels, drawn grey ("stale"),
    never as live targets (prompt 4, B4)."""
    return {"pattern": count["pattern"], "subtype": count.get("subtype"), "anchors": count["anchors"],
            "direction": count["direction"], "state": (count.get("count_state") or {}).get("state"),
            "trigger": (count.get("count_state") or {}).get("trigger"),
            "levels": [dict(lv, stale=True) for lv in count_levels(count)]}


def _retire_setups(out: dict, relabels: list[dict], rows: list[dict], policy: Policy) -> None:
    """Prompt 4, B5: the setups of a count that was relabelled away are retired with that count's state (INVALIDATED
    when its count was invalidated or went stale), never re-anchored; the new count's setups start fresh."""
    if not relabels:
        return
    import ew_setups as st
    last = relabels[-1]
    old = last.get("old_count")
    if not old:
        return
    try:
        found = st.setups(old, policy, bars=[SimpleNamespace(**r) for r in rows if r["t"] <= last["t"]])
    except (ValueError, KeyError, IndexError, TypeError):
        found = []
    state = "INVALIDATED" if last["trigger"]["kind"] in ("INVALIDATED", "STALE") else "RETIRED"
    out["retired_setups"] = [{"id": x.get("id"), "side": x.get("side"), "state": state,
                              "count": (last.get("old") or {}).get("label"),
                              "reason": last["trigger"]["reason"]} for x in found]


def _lower_counts(rows: list[dict], count: dict | None, policy: Policy) -> list[dict]:
    """Lower-degree counts of the bars since the count's last-leg start (the lower width plays the middle role)."""
    if not count or len(count["anchors"]) < 2:
        return []
    start = count["anchors"][-2][0]
    part = [r for r in rows if r["t"] >= start]
    if len(part) < 5:
        return []
    widths = dict(policy.degree_widths)
    lower = Policy(**{**policy.as_dict(), "degree_widths": {"higher": widths["middle"], "middle": widths["lower"],
                                                             "lower": widths["lower"]}})
    return build(part, lower)["ranked"][:6]


def _attach_m7_m9(out: dict, rows: list[dict], data: dict, policy: Policy) -> None:
    """M7 setups and M8 confirmations for the primary (and the alternate when it implies the other side).
    M9 (structural stop phases) runs per open setup in the caller's replay; here only the initial level is given."""
    import ew_confirm as cf
    import ew_setups as st
    primary, alternate = out["primary"], out["alternate"]
    if not primary:
        return
    bars = [SimpleNamespace(**r) for r in rows]
    targets = [lv for lv in out["levels"] if not lv.get("alternate")]
    alt_targets = [lv for lv in out["levels"] if lv.get("alternate")]
    try:
        band = cluster_band(primary, policy)                  # S14 compares price with clusters in price units
        found = st.setups(primary, Policy(**{**policy.as_dict(), "cluster_tolerance": band}), bars=bars, lower_count=_lower_counts(rows, primary, policy) or None,
                          alternate=alternate, targets=targets, alternate_targets=alt_targets,
                          alternate_lower_count=_lower_counts(rows, alternate, policy) or None,
                          clusters=out["clusters"])
    except (ValueError, KeyError, IndexError) as error:
        found = []
        out["warnings"] = out["warnings"] + [f"setups not computed: {error}"]
    out["setups"] = found
    out["management"] = [{"setup": x["id"], "phase": "ARMED", "stop_level": x["invalidation_level"]}
                         for x in found if x.get("invalidation_level") is not None]
    values = cf.rsi(bars, policy.rsi_period)
    for name, count in (("primary", primary), ("alternate", alternate)):
        if not count:
            continue
        probe = dict(count, pattern="impulse" if count["pattern"] in MOTIVE else count["pattern"])
        tag = cf.wave_pair_divergence(probe, values, bars)
        side = st.implied_side(count)
        tag["count"] = name
        if side is not None:
            tag["agreement"] = cf.conflict(side, [tag.get("type")])["tag"]
        out["confirmations"].append(tag)
