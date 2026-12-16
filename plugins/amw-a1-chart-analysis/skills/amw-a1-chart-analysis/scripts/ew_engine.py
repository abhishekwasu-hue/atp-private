"""One entry point for the Elliott-wave engine (M1-M10) used by analyze.py, advance_plans.py, screenshot_bundle.py,
overlay.py and auto_chart.py.

run(bars, data, cutoff) -> {"primary", "alternate", "agreement", "dual_plan", "levels", "clusters", "channels",
"thrust", "setups", "confirmations", "management", "policy", "warnings"}; with data["wider_bars"] (earlier closed bars)
the chart is read with them added and "wider_view" logs the relabel (prompt 6 K-J).
run_group({name: (bars, data)}, data) -> the same per instrument plus the Policy.instrument_groups comparisons
(prompt 6 S1 / S2), printed as the Comparison section of each member's Marathi tables (L1).
Prompt 12 X2 / X3: every run() report also carries "top_down" (ew_topdown: readings by swing size, largest / following
/ forming structures, NEST-1 rejects, origin, the five's position) and "discrimination" (PRIMARY / AMBIGUOUS with the
deciding level); run_timeframes({tf: (bars, data)}) reads several timeframes of one instrument, larger first (X2.5).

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


def count_levels(count: dict | None, policy: Policy | None = None, *, ewp: bool = False) -> list[dict]:
    """M5 levels for the next leg of one count (projections are dashed on the chart; observed anchors solid), plus the
    prompt 9 EWP anchors when `ewp` (ew_ewp.extra_levels: F10 golden division / sharp retracements / Y = W, F11 a-leg
    thrust, F14 commodity wave-5 targets) - independent anchors for the clusters; the drawn levels stay without them."""
    if not count:
        return []
    from ew_ewp import extra_levels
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
            # P2: after an extended fifth the reversal targets wave ii of the extension - when the fifth's own
            # subwaves were read (ew_counts.lower_evidence), never assumed.
            ext5 = None
            if extended == 5:
                from ew_counts import lower_evidence
                sub5 = (lower_evidence(count).get("subwaves") or {}).get(5)
                if sub5 and len(sub5) >= 3:
                    ext5 = (float(sub5[1][1]), float(sub5[2][1]))
            out = [lv for lv in fib.retracements(p, d, ext5_wave2=ext5)
                   if lv["name"].startswith(("impulse", "wave 2 of extended 5"))]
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
    if ewp:
        out = out + extra_levels(count, policy)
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
                    "style": ln["style"], "projected": ln["kind"] == "parallel", "value_last": ln["value_last"],
                    # CH-OUT: the line one bar right of the last closed bar (bar count, no time); a chart with a slot
                    # there draws that part lighter.
                    "next_value": round(bl.ch.value_at(ln["line"], end + 1), 2)})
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


def thrust(count: dict | None, bars: list[dict], pool: list[dict] | None = None) -> dict | None:
    """Minimum thrust after a complete 5-leg triangle (start of A + ends of A..E). Order 1 M5 (spec 3.3): when this
    triangle is the E leg of a larger complete triangle in `pool`, the larger triangle is measured."""
    if not count or not count["pattern"].startswith("triangle") or len(count["anchors"]) != 6:
        return None
    imap = {b["t"]: i for i, b in enumerate(bars)}

    def points(c):
        pts = [(imap.get(a[0]), a[1]) for a in c["anchors"]]
        return None if any(x is None for x, _ in pts) else pts

    def kind_of(c):
        return "expanding" if "expanding" in str(c.get("subtype")) else "contracting"

    pts = points(count)
    if pts is None:
        return None
    larger, larger_kind = None, None
    for other in pool or []:
        if other is count or not str(other.get("pattern", "")).startswith("triangle") or len(other["anchors"]) != 6:
            continue
        if other.get("status") == "FAIL":
            continue
        op = points(other)
        if op is not None and fib.contains_as_e(op, pts):
            larger, larger_kind = op, kind_of(other)
            break
    lv = fib.triangle_thrust_for(pts, -count["direction"], kind_of(count), larger, larger_kind)
    lv["t"] = count["anchors"][-1][0]
    return lv


def thrust_a_leg(count: dict | None) -> dict | None:
    """Prompt 9 F11 (EWP-T5): the thrust after a complete triangle = the a-leg's width from the end of e (next to the
    book's line-gap thrust above, which is kept)."""
    if not count or not str(count["pattern"]).startswith("triangle") or len(count["anchors"]) != 6:
        return None
    from ew_ewp import thrust_a_leg as a_leg
    p = [a[1] for a in count["anchors"]]
    lv = a_leg(p[0], p[1], p[5])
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


def source_swing(level: dict) -> frozenset:
    """Order 2 item 8 (notes_FibDecks C2 "levels from at least 2 different source swings"): the swing a level is
    measured from = its first two anchors (every M5 formula's base: retracement of P0-P1, w3 from P2 on w1, C from B on
    A, w5 from P4 on net(P0..P3), the B-D / 2-4 base of a channel line). A retracement of a swing and a projection of
    the same swing from a later pivot share one source swing. Prices only (the labels differ between modules)."""
    anchors = list(level.get("anchors") or ())
    return frozenset(round(float(p), 10) for _, p in anchors[:2])


def price_clusters(levels: list[dict], count: dict | None, policy: Policy) -> list[dict]:
    """M5 clusters inside the band, kept only with >= 3 levels from >= 2 different source swings (anchor sets)."""
    band = cluster_band(count, policy)
    if band is None:
        return []
    out = []
    for c in fib.clusters(levels, band):
        sources = {source_swing(lv) for lv in c["levels"]}
        if c["count"] >= CLUSTER_MIN_LEVELS and len(sources) >= CLUSTER_MIN_SOURCES:
            out.append(dict(c, band=band))
    return out


def run(bars, data: dict | None = None, cutoff: int | None = None, ranked: dict | None = None) -> dict:
    """ranked: an ew_counts.rank result to use instead of the automatic counts (analyst hypotheses, v0.9.1)."""
    data = data or {}
    policy = Policy.from_data(data)
    rows = [_row(b) for b in bars if cutoff is None or _row(b)["t"] <= cutoff]
    # Prompt 6 N5 / K-J: `wider_bars` = closed bars BEFORE the visible ones (the "wider view" the origin check asks for).
    # The chart is then read with them added (the origin may move to an earlier confirmed swing) and the visible-bars
    # reading's labels are logged against the wider count (ew_readings.wider_view / relabel_log).
    narrow = None
    if data.get("wider_bars") and rows:
        first = rows[0]["t"]
        earlier = sorted({r["t"]: r for r in (_row(b) for b in data["wider_bars"]) if r["t"] < first}.values(),
                         key=lambda r: r["t"])
        if earlier:
            narrow, rows = rows, earlier + rows
    if len(rows) < 3:
        return {"primary": None, "alternate": None, "agreement": None, "dual_plan": False, "levels": [],
                "clusters": [], "channels": [], "thrust": None, "setups": [], "confirmations": [],
                "management": [], "ranked": [], "demoted": [], "rejected": 0,
                "policy": policy.as_dict(), "warnings": ["not enough closed bars"],
                "execution_eligible": False, "top_down": None, "discrimination": None}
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
           "levels": levels,
           # Prompt 9 F10 / F11 / F14: the EWP anchors join the clusters as independent anchors (not drawn as levels).
           "ewp_levels": [lv for lv in count_levels(primary, policy, ewp=True) if lv.get("item")],
           "clusters": price_clusters(levels + [lv for lv in count_levels(primary, policy, ewp=True) if lv.get("item")],
                                      primary, policy),
           "channels": channels(primary, rows, policy, lines["primary"])
                       + [dict(c, name="Alt " + c["name"], alternate=True)
                          for c in channels(alternate, rows, policy, lines["alternate"])]
                       + [dict(c, name="Prior " + c["name"], prior=True)
                          for c in channels(None, rows, policy, (lines["prior"] or {}).get("report"))],
           "lines": lines, "lines_log": lines_log(counts.get("relabels", []), rows, policy),
           "thrust": thrust(primary, rows, counts.get("ranked")) or thrust(alternate, rows, counts.get("ranked")),
           "thrust_a_leg": thrust_a_leg(primary) or thrust_a_leg(alternate),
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
    lower = out.pop("_lower_primary", None)
    out["last_close"] = last
    out["pivot_coverage"] = pivot_coverage(rows, primary, policy)
    out["sub_count"] = forming_sub_count(primary, lower, last)
    out["retracements"] = prior_retracements(lines["prior"], policy)
    out["gaps"] = drawable_gaps(primary, rows)
    # Prompt 10/11 CP2 / NX (report only): the confusion pair with its deciding level, and the nearest book examples.
    out["deciding"] = decide_view(primary, alternate, last, policy)
    out["nearest_examples"] = nearest_view(primary, data, policy)
    if ranked is None and data.get("full_engine", True):
        out["full"] = _full(rows, data, cutoff)
        # Prompt 6 I1-I3 / J2: the live state of the full engine's verified primary (target zone, STALE projections,
        # the forming leg's sub-count, plans at two degrees). The chart draws the zone box and the stale projections.
        out["live"] = out["full"].get("live")
        # Prompt 8 CH-OUT: the line table (line, anchors, value at the last bar, distance, events) in the report.
        out["full"]["marathi"] += "\n".join(bl.marathi_section(lines))
        from ew_decide import marathi_lines as decide_lines
        from golden_nearest import marathi_lines as nearest_lines
        extra = decide_lines(out["deciding"]) + nearest_lines(out["nearest_examples"])
        if extra:
            out["full"]["marathi"] += "\n" + "\n".join(extra)
        if narrow is not None:
            from ew_full import wider_section
            from ew_readings import wider_view
            view = wider_view(narrow, rows, policy, cutoff=cutoff)
            out["wider_view"] = {"narrow_origin": view["narrow"]["origin"], "wide_origin": view["wide"]["origin"],
                                 "origin_moved": view["origin_moved"], "relabel": view["relabel"],
                                 "narrow_primary": view["narrow"]["primary"] and view["narrow"]["primary"]["pattern"],
                                 "wide_primary": view["wide"]["primary"] and view["wide"]["primary"]["pattern"]}
            out["full"]["marathi"] += "\n" + "\n".join(wider_section(view))
    attach_top_down(out, rows, data, policy)
    return out


def count_report(primary: dict | None, alternate: dict | None, rows: list[dict], policy: Policy) -> dict:
    """REV-DRAW (owner 16 Dec, REV-Q1): the drawable part of run()'s report for GIVEN counts - the reviewed chart
    reading's primary and alternate - on this timeframe's rows: their levels, clusters, channels and triangle thrust,
    exactly as run() builds them for its own counts (no tracking, setups or full engine). ew_overlay.items draws it."""
    if not primary or not rows:
        return {"primary": None, "alternate": None, "levels": [], "clusters": [], "channels": [], "thrust": None,
                "setups": []}
    lines = {"primary": book_lines(primary, rows, policy), "alternate": book_lines(alternate, rows, policy)}
    levels = count_levels(primary) + [dict(lv, alternate=True) for lv in count_levels(alternate)]
    levels += bl.channel_levels(lines["primary"] or {}, primary.get("pattern"))
    ewp = [lv for lv in count_levels(primary, policy, ewp=True) if lv.get("item")]
    return {"primary": primary, "alternate": alternate, "levels": levels,
            "clusters": price_clusters(levels + ewp, primary, policy),
            "channels": channels(primary, rows, policy, lines["primary"])
                        + [dict(c, name="Alt " + c["name"], alternate=True)
                           for c in channels(alternate, rows, policy, lines["alternate"])],
            "lines": lines, "thrust": thrust(primary, rows) or thrust(alternate, rows), "setups": [],
            "last_close": rows[-1]["close"], "gaps": drawable_gaps(primary, rows)}


def attach_top_down(out: dict, rows: list[dict], data: dict, policy: Policy) -> None:
    """Prompt 12 X2 / X3 (report only): report["top_down"] (ew_topdown.analyze over the whole visible series; with
    data["topdown_context"] the higher timeframe's structure, X2.5) and report["discrimination"]: the top two counts at
    the current position - the top-down pool in screenshot mode (Policy.whole_series), else the engine's own primary
    and alternate weighed together - PRIMARY or AMBIGUOUS with the deciding level (X3.2)."""
    import ew_topdown as TD
    if not policy.topdown:
        out["top_down"], out["discrimination"], out["chart_reading"] = None, None, None
        return
    td = TD.analyze(rows, policy, context=data.get("topdown_context"))
    # Owner G0 round 1: the chart reading (ew_chart_reading) - the top-down count, the highest-weight primary of the
    # top-down pool, the consistency check and complete / extending - is what the chart draws for this timeframe.
    from ew_chart_reading import build as chart_reading
    out["chart_reading"] = chart_reading(td, rows, policy,
                                         disc=TD.discrimination(td.get("_pool") or [], out.get("last_close"), policy))
    pool = td.pop("_pool", [])
    for key in ("_largest", "_following", "_forming", "_key_swings", "_branch"):
        td.pop(key, None)
    if not policy.whole_series:
        from ew_likelihood import assign
        pool = [dict(c) for c in (out.get("primary"), out.get("alternate")) if c]
        assign(pool, policy, group=lambda c: 0)
    out["top_down"] = td
    out["discrimination"] = TD.discrimination(pool, out.get("last_close"), policy)
    if out["discrimination"] is not None:
        out["discrimination"]["source"] = "top_down" if policy.whole_series else "engine"


def run_timeframes(frames: dict, data: dict | None = None, cutoff: int | None = None) -> dict:
    """Prompt 12 X2.5: several timeframes of ONE instrument in one run. `frames` = {timeframe: (bars, data)}; the
    timeframe with the longest bar step is read first and its top-down structure becomes the `topdown_context` of the
    next smaller one (larger sets the degree context, smaller nests: report["top_down"]["nested_in_context"]); every
    timeframe's full report is returned (both reported)."""
    def step(bars):
        ts = sorted(_row(b)["t"] for b in bars)
        gaps = sorted(b - a for a, b in zip(ts, ts[1:]) if b > a)
        return gaps[len(gaps) // 2] if gaps else 0
    order = sorted(frames, key=lambda tf: (-step(frames[tf][0]), str(tf)))
    reports, context = {}, None
    for tf in order:
        bars, d = frames[tf]
        d = {**(data or {}), **(d or {})}
        if context is not None:
            d["topdown_context"] = context
        rep = run(bars, d, cutoff)
        reports[tf] = rep
        td = rep.get("top_down") or {}
        if td.get("largest"):
            context = {"timeframe": tf, "largest": td["largest"], "following": td.get("following"),
                       "bar_span": step(bars)}
    return {"order": order, "reports": reports}


def decide_view(primary: dict | None, alternate: dict | None, last: float | None, policy: Policy) -> dict | None:
    """CP2: the pair view (ew_decide.deciding) with the CP1 library's book prior when the library is available."""
    from ew_decide import book_prior, deciding

    prior = None
    if primary and alternate:
        prior = book_prior(primary.get("pattern"), alternate.get("pattern"), _cp_library())
    return deciding(primary, alternate, last, policy, prior)


_CP_LIBRARY: dict = {}


def _cp_library() -> list[dict] | None:
    """The CP1 confusion-pair library from the local trade-data checkout (never bundled), or None."""
    import golden_cases as GC

    base = GC.golden_dir()
    path = base / "confusion_pairs.yaml" if base else None
    if not path or not path.is_file():
        return None
    if str(path) not in _CP_LIBRARY:
        try:
            import yaml

            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if isinstance(raw, dict):                         # every list of pair entries in the file
                raw = [e for v in raw.values() if isinstance(v, list) for e in v if isinstance(e, dict)]
            _CP_LIBRARY[str(path)] = raw
        except Exception:                                    # unreadable library: no prior, nothing guessed
            _CP_LIBRARY[str(path)] = None
    return _CP_LIBRARY[str(path)]


def nearest_view(primary: dict | None, data: dict, policy: Policy) -> list[dict]:
    """NX: up to two golden cases with the primary's pattern and position (instrument class when known); empty
    without the local golden folder or when the input sets `nearest_examples: false`."""
    if not primary or data.get("nearest_examples") is False:
        return []
    import golden_cases as GC
    from golden_nearest import nearest

    if GC.golden_dir() is None:
        return []
    klass = GC.instrument_class(data.get("instrument")) if data.get("instrument") else policy.instrument_class
    return nearest(primary.get("pattern"), primary.get("position"), klass, exclude=data.get("golden_exclude"))


def run_group(instruments: dict, data: dict | None = None, cutoff: int | None = None) -> dict:
    """Prompt 6 S1 / S2 / L1: related instruments in ONE engine run. `instruments` = {name: (bars, data)}; each is read
    by run() (the full engine included, its own input settings); every Policy.instrument_groups group (the group input
    `data`'s Policy) with at least two names present gets the side-by-side comparison (ew_live.compare over
    ew_full.group_rows: position, pattern, depth, character, weight, invalidation). A different character is normal and
    never a reject; direction agreement is context only unless Policy.compare_direction_scored. The Comparison section
    is appended to the Marathi tables of every member of the group."""
    from ew_full import comparison_section
    from ew_live import compare
    policy = Policy.from_data(data)
    reports = {name: run(bars, d or {}, cutoff) for name, (bars, d) in instruments.items()}
    comparisons = {}
    for group, names in (policy.instrument_groups or {}).items():
        present = [n for n in names if n in reports and reports[n].get("full")]
        if len(present) < 2:
            continue
        comp = compare([{**reports[n]["full"]["compare_row"], "instrument": n} for n in present], policy=policy)
        comparisons[group] = comp
        text = "\n".join(comparison_section(comp, group))
        for n in present:
            reports[n]["full"]["marathi"] += "\n" + text
            reports[n]["full"].setdefault("comparisons", {})[group] = comp
    return {"reports": reports, "comparisons": comparisons}


def _full(rows: list[dict], data: dict, cutoff: int | None) -> dict:
    """Prompt 6: the readings, the cross-check, the matrix of the latest correction, the verification (ew_full)."""
    from ew_full import analyze, group_rows, marathi_tables
    rep = analyze(rows, data, cutoff=cutoff)
    rd = rep["readings"]
    return {"compare_row": {k: v for k, v in group_rows({None: rep})[0].items() if k != "instrument"},
            "agreement": rd["agreement"], "primaries": rd["primaries"], "passes": rd["passes"], "origin": rd["origin"],
            "pooled": [{"pattern": e["count"]["pattern"], "anchors": [a[1] for a in e["count"]["anchors"]],
                        "weight": e["weight"], "readings": e["readings"], "why": e["count"].get("why_text")}
                       for e in rd["pooled"][:4]],
            "matrix": None if not rep["matrix"] else {
                "position": rep["matrix"]["position"], "levels": rep["matrix"]["levels"],
                "rows": [{"form": r["form"], "parts": r["parts"], "result": r["result"], "weight": r.get("weight"),
                          "character": r["character"], "depth": r["depth"], "failed_ids": r.get("failed_ids", []),
                          "why": r.get("why_text")}
                         for r in rep["matrix"]["rows"]]},
            "matrices": [{"context": m["context"], "position": m["position"], "position_label": m["position_label"],
                          "forming": m["forming"], "span_prices": m["span_prices"], "levels": m["levels"],
                          "top": [{"form": r["form"], "parts": r["parts"], "weight": r.get("weight"),
                                   "character": r["character"]} for r in m["readings"][:3]],
                          "rejected": sum(1 for r in m["rows"] if r["result"] == "FAIL")} for m in rep["matrices"]],
            "scenarios": rep["scenarios"], "scenario_events": rep["scenario_events"], "live": rep["live"],
            "time_live": rep.get("time_live"),
            "target_monitor": rep.get("target_monitor"), "five_position": rep.get("five_position") or {},
            "after_motive": rep.get("after_motive"),
            "relabel": rep["relabel"], "calibration": rep["calibration"], "not_nested": rd.get("not_nested", []),
            "verification": rep["verification"], "status": rep["status"],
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
    # The retired setups keep their anchors, trigger and invalidation as they were (frozen, never re-anchored).
    out["retired_setups"] = [{"id": x.get("id"), "side": x.get("side"), "state": state,
                              "count": (last.get("old") or {}).get("label"),
                              "trigger_level": x.get("trigger_level"), "invalidation_level": x.get("invalidation_level"),
                              "frozen_at": {"t": last.get("t"), "bar_index": last.get("bar_index")},
                              "reason": last["trigger"]["reason"]} for x in found]
    # The new count's setups are its own (built from its anchors, never from the retired ones) and start fresh: each is
    # tagged with the count it belongs to and the relabel bar from which it is armed.
    label = (last.get("new") or {}).get("label")
    for x in out.get("setups", []):
        x["count"] = label
        x["armed_after_relabel"] = {"t": last.get("t"), "bar_index": last.get("bar_index")}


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
        out["_lower_primary"] = _lower_counts(rows, primary, policy)
        found = st.setups(primary, Policy(**{**policy.as_dict(), "cluster_tolerance": band}), bars=bars, lower_count=out["_lower_primary"] or None,
                          alternate=alternate, targets=targets, alternate_targets=alt_targets,
                          alternate_lower_count=_lower_counts(rows, alternate, policy) or None,
                          clusters=out["clusters"])
    except (ValueError, KeyError, IndexError) as error:
        found = []
        out["warnings"] = out["warnings"] + [f"setups not computed: {error}"]
    out["setups"] = found
    # Order 1 M9: each row's tighten triggers come from its own setup (ids can repeat across a dual plan).
    out["management"] = [{"setup": x["id"], "phase": "ARMED", "stop_level": x["invalidation_level"],
                          "tighten_triggers": tighten_triggers(x, out, rows, policy)}
                         for x in found if x.get("invalidation_level") is not None]
    values = cf.rsi(bars, policy.rsi_period)
    for name, count in (("primary", primary), ("alternate", alternate)):
        if not count:
            continue
        probe = dict(count, pattern="impulse" if count["pattern"] in MOTIVE else count["pattern"])
        tag = cf.wave_pair_divergence(probe, values, bars)
        side = st.implied_side(count)
        tag["count"] = name
        tag["rsi_period"], tag["rsi_period_source"] = policy.rsi_period, Policy.rsi_period_source(data)
        if side is not None:
            tag["agreement"] = cf.conflict(side, [tag.get("type")])["tag"]
        out["confirmations"].append(tag)


def tighten_triggers(setup: dict, out: dict, rows: list[dict], policy: Policy) -> list[dict]:
    """Order 1 M9: the tighten triggers (ew_manage.detect_triggers) of a TRIGGERED setup, on the closed bars after its
    trigger bar. Inputs come only from the engine output: the count's M5 multiples in the setup direction, the book's
    minimum target where the book states one (diagonal origin for S2-S4, triangle thrust for S9-S11), the count's wave-4
    form and the last leg's lower-degree count. An ARMED / INVALIDATED setup has none."""
    import ew_manage as mg
    from ew_counts import composition_forms
    if setup.get("state") != "TRIGGERED" or setup.get("triggered_t") is None:
        return []
    side = 1 if setup["side"] == "LONG" else -1
    count = out["alternate"] if setup.get("plan") == "ALTERNATE" else out["primary"]
    if not count:
        return []
    minimum = None
    if setup["id"] in ("S2", "S3", "S4"):
        minimum = count["anchors"][0][1]                                  # book: minimum target = the diagonal origin
    elif setup["id"] in ("S9", "S10", "S11") and out.get("thrust"):
        minimum = out["thrust"]["price"]                                   # book: thrust_min after the triangle
    wave4, leg = None, None
    if count["pattern"] in MOTIVE and count["direction"] == side:
        forms, _ = composition_forms(count)
        wave4 = forms[3] if forms and len(forms) > 3 else None
        leg = next((c for c in out.get("_lower_primary") or [] if c.get("direction") == side), None) \
            if setup.get("plan") != "ALTERNATE" else None
    targets = [lv for lv in out["levels"] if bool(lv.get("alternate")) == (setup.get("plan") == "ALTERNATE")]
    return mg.detect_triggers(side, rows, after_t=setup["triggered_t"], targets=targets, minimum_target=minimum,
                              wave4_form=wave4, target_leg=leg, break_semantics=policy.break_semantics)


def pivot_coverage(rows: list[dict], primary: dict | None, policy: Policy) -> dict:
    """Prompt 4, B6: the pivot set always holds the readable range's highest high and lowest low and every swing after
    the current primary's last anchor (ew_pivots.after_anchor; the newest one provisional until a later bar confirms it).
    `pivots` is that set: the middle degree's swings plus the post-anchor swings."""
    from ew_pivots import HIGH, LOW, after_anchor, multi_degree
    bars = [SimpleNamespace(**r) for r in rows]
    middle = multi_degree(bars, policy)["middle"]
    hi, lo = max(r["high"] for r in rows), min(r["low"] for r in rows)
    after: list = []
    if primary and primary.get("anchors"):
        t, price = primary["anchors"][-1][0], primary["anchors"][-1][1]
        row = next((r for r in rows if r["t"] == t), None)
        kind = None if row is None else HIGH if abs(price - row["high"]) <= abs(price - row["low"]) else LOW
        after = after_anchor(bars, t, policy, anchor_kind=kind)
    view = lambda p, extra: {"t": p.t, "price": p.price, "kind": p.kind, "degree": p.degree, "known": p.known, **extra}  # noqa: E731
    pivots = [view(p, {}) for p in middle]
    have = {(p["t"], p["kind"]) for p in pivots}
    pivots += [view(p, {"post_anchor": True}) for p in after if (p.t, p.kind) not in have]
    pivots.sort(key=lambda p: p["t"])
    return {"range_high": hi, "range_low": lo, "after_last_anchor": [view(p, {}) for p in after],
            "pivots": pivots,
            "holds_range": any(p["price"] == hi and p["kind"] == HIGH for p in pivots)
                           and any(p["price"] == lo and p["kind"] == LOW for p in pivots)}


def forming_sub_count(primary: dict | None, lower: list[dict] | None, last: float) -> dict | None:
    """The forming motive leg's lower-degree impulse (C, 3 or 5) read by the engine (the last leg's lower counts), with
    its sub-count invalidation - wave (iv) must not go beyond the end of (i) (book rule I-R3 one degree lower) - and,
    while (iv) has not formed, the sub-wave 4 watch area of ew_live.sub_count (prompt 6 I3). Analysis only: the watch
    area is never an entry. None when the leg's own impulse is not read."""
    if not primary or primary.get("complete") or len(primary.get("anchors") or []) < 2 or not lower:
        return None
    start_t, start_p = primary["anchors"][-2][0], primary["anchors"][-2][1]
    d = 1 if primary["anchors"][-1][1] > start_p else -1
    for c in lower:
        a = c.get("anchors") or []
        if c.get("pattern") not in MOTIVE or c.get("status") == "FAIL" or len(a) < 4 or a[0][0] != start_t:
            continue
        if (1 if a[1][1] > a[0][1] else -1) != d:
            continue
        from ew_live import sub_count
        names = ["(i)", "(ii)", "(iii)", "(iv)", "(v)"]
        out = {"pattern": c["pattern"], "anchors": [tuple(x[:2]) for x in a],
               "labels": [(x[0], x[1], names[k]) for k, x in enumerate(a[1:])],
               "invalidation": {"price": a[1][1], "text": f"(iv) must stay {'below' if d < 0 else 'above'} (i) end"},
               "watch": None, "source": "prompt 6 I3 (ew_live.sub_count)"}
        if len(a) == 4:
            sub = sub_count(start_p, a[1][1], a[2][1], a[3][1], last)
            out["watch"] = {"low": sub["sub4_zone"]["low"], "high": sub["sub4_zone"]["high"], "from_t": a[3][0],
                            "label": "(iv) WATCH (not an entry)"}
        return out
    return None


def prior_retracements(prior: dict | None, policy: Policy) -> list[dict]:
    """Prompt 4, F2: retracement levels of the prior motive wave the primary corrects (ratios Policy.prior_retracements),
    drawn grey with their ratios. Only from a rule-valid prior motive count (prior_lines, CH9)."""
    if not prior or len(prior.get("anchors") or []) < 2:
        return []
    p0, p1 = prior["anchors"][0], prior["anchors"][-1]
    return [{"ratio": float(r), "price": p1 - (p1 - p0) * float(r), "from": p0, "to": p1} for r in policy.prior_retracements]


def drawable_gaps(primary: dict | None, rows: list[dict]) -> list[dict]:
    """Prompt 4, F2: the gaps the primary's guides tagged (C-leg gaps, impulse gap positions), each with the price range
    of the empty space between the bar before it and the gap bar, its bar times and its book tag."""
    if not primary:
        return []
    out, seen = [], set()
    for name in ("c_gap", "gap_position"):
        for g in ((primary.get("guides") or {}).get(name) or {}).get("gaps") or []:
            i = g.get("idx")
            if not isinstance(i, int) or not 0 < i < len(rows) or i in seen:
                continue
            seen.add(i)
            prev, bar = rows[i - 1], rows[i]
            lo, hi = (prev["high"], bar["low"]) if bar["low"] > prev["high"] else (bar["high"], prev["low"])
            tag = str(g.get("tag") or "gap").lower()
            where = g.get("wave") or ("C" if name == "c_gap" else None)
            out.append({"t0": prev["t"], "t1": bar["t"], "low": min(lo, hi), "high": max(lo, hi),
                        "tag": f"gap: {tag}" + (f" ({where})" if where else "")})
    return out
