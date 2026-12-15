"""M6 count manager: primary + alternate counts, agreement flag, breach demotion, post-mortem warnings.

Ranking (book ch.2-4): rule status first (PASS > PENDING > INSUFFICIENT_DATA; FAIL never ranks), then the
rules missing evidence (fewer first, Q11), then the
guideline score (GUIDE only scores, C4), then recency (newer end anchor first). The alternate is the best
non-FAIL count that differs from the primary in pattern or anchors (book: "the alternate is the contingency
plan"). Closed bars only (C1): every pivot used has known <= cutoff. No clock logic (C2), no orders (C3).
"""
from __future__ import annotations

from types import SimpleNamespace

from ew_compose import candidates as compose_candidates, composition_forms
from ew_patterns import _usable, candidates, subdivision_evidence
from ew_pivots import multi_degree
from ew_rules import validate_count
from ew_types import FAIL, INSUFFICIENT, PASS, PENDING, WARN, Policy

STATUS_RANK = {PASS: 0, PENDING: 1, INSUFFICIENT: 2}
# M3 guide strings that M4 already scores (c_beyond_a, flat_b_min, b_band): counted once, by M4.
M3_ONLY_GUIDES = ("wave_4_overlaps_wave_1",)


def _row(bar) -> dict:
    if isinstance(bar, dict):
        return bar
    return {k: getattr(bar, k) for k in ("t", "open", "high", "low", "close")}


def guide_scores(count: dict, bars, policy: Policy, lower: dict | None = None) -> tuple[dict, float]:
    """M4 book guides (each {"status": ...}). Never rejects a count; the ranking score is score_guides()."""
    from ew_guides import score
    return score(count, bars, policy, lower)


def lower_evidence(count: dict) -> dict:
    """Prompt 6 P2 / P3 / P6: the count's own verified lower-degree legs as guide evidence - subwave anchors of the
    motive legs (extension, truncation, third-of-third, gap position), wave 4 of wave 3 (depth of wave 4) and the form of
    wave B. Only legs whose subdivision was read (a dict entry) are used; an unread leg stays no evidence."""
    out: dict = {}
    subs = count.get("subdivisions")
    if not isinstance(subs, list):
        return out
    motive = {}
    for entry in subs:
        if not isinstance(entry, dict):
            continue
        leg = int(entry.get("leg") or 0)
        anchors = [tuple(a) for a in entry.get("anchors") or []]
        if entry.get("waves") == 5 and leg in (1, 3, 5) and len(anchors) >= 4:
            motive[leg] = anchors
        if leg == 2 and entry.get("pattern"):
            out["b_form"] = entry["pattern"]
    if motive:
        out["subwaves"] = motive
    three = motive.get(3)
    if three and len(three) >= 5:
        out["wave4_of_3"] = (float(three[3][1]), float(three[4][1]))
    return out


MOTIVE_NAMES = ("impulse", "extended_1", "extended_3", "extended_5", "truncated")
CORRECTION_NAMES = ("zigzag", "flat", "double_zigzag", "double_three", "triple_zigzag", "triple_three", "triangle")


def _prior_fourth(pool: list[dict], bar_rows: list, policy: Policy) -> None:
    """Prompt 6 H4 / I2: a correction that retraces a complete motive count ending where it starts gets that count's
    wave 4 (the previous fourth wave of one lesser degree) as its depth evidence; guides and score are re-read."""
    motives = {}
    for m in pool:
        if m.get("status") != FAIL and m.get("pattern") in MOTIVE_NAMES and len(m["anchors"]) == 6:
            motives.setdefault(m["anchors"][-1][0], m)
    for c in pool:
        if c.get("status") == FAIL or c.get("pattern") not in CORRECTION_NAMES:
            continue
        m = motives.get(c["anchors"][0][0])
        if m is None:
            continue
        imap = {r["t"]: k for k, r in enumerate(bar_rows)}
        lower = {**lower_evidence(c), "prev_wave4": (float(m["anchors"][3][1]), float(m["anchors"][4][1])),
                 # prompt 7 T1: the corrected wave (the motive count) in price and bars
                 "prior_motive": ((float(m["anchors"][0][1]), float(m["anchors"][-1][1])),
                                  (imap.get(m["anchors"][0][0]), imap.get(m["anchors"][-1][0]))),
                 # prompt 9 F6: the corrected impulse and its extended wave (depth refinements)
                 "prior_impulse": {"prices": [float(a[1]) for a in m["anchors"]],
                                   "extended": ((m.get("guides") or {}).get("extension") or {}).get("extended")
                                   if isinstance((m.get("guides") or {}).get("extension"), dict) else None}}
        book, _ = guide_scores(c, bar_rows, policy, lower)
        # Prompt 8 CH3: the corrected impulse's 2-4 line broken after its wave 5 = evidence it ended; this raises the
        # correction that treats it as complete (guide only, never a discard).
        brk = (m.get("guides") or {}).get("channel_break") or {}
        if isinstance(brk, dict) and brk.get("status") == PASS:
            book["prior_channel_break"] = {"status": PASS, "bar": brk.get("bar"), "source": "VG 4.4"}
        c["guides"] = {**c["guides"], **book}
        c["score"], c["score_detail"] = score_guides(c["guides"])
        c["prior_motive"] = [a[1] for a in m["anchors"]]


FINER_FORMS = (("impulse", 5), ("zigzag", 3), ("flat", 3), ("double_zigzag", 3), ("double_three", 3))


def finer_swings(bars, policy: Policy, cutoff: int | None) -> list[tuple[int, list]]:
    """(width, pivots) of the pivot sets finer than the middle degree, next smaller first (the lower degree, the ladder
    widths below the middle one, width 2)."""
    from ew_pivots import alternate, pivots, with_extremes
    middle = int(policy.degree_widths.get("middle", 2))
    widths = sorted({int(policy.degree_widths.get("lower", 1)), *(int(w) for w in policy.degree_ladder), 2}, reverse=True)
    out = []
    for w in widths:
        if 2 <= w < middle:
            pts = with_extremes(alternate(pivots(bars, w, "lower", cutoff=cutoff,
                                                 merge_equal=getattr(policy, "merge_equal_extremes", True))),
                                bars, "lower", cutoff=cutoff)
            out.append((w, _usable(pts, cutoff)))
    return out


def finer_counts(middle: list, finer: list, policy: Policy, judge) -> list[dict]:
    """Owner 2 Dec (Q27, "Ho"): counts whose legs subdivide only at a finer reading. One consistent degree per count:
    EVERY leg is read on the SAME finer pivot set (each leg a run of at least 3 of its legs that reads in the form its
    role allows - the composer, M3 rules), and every top-level anchor is a pivot of the chart's own (middle) degree. Ends:
    the newest middle pivot (the last wave may be forming), or the end of wave 3 with the newest one or two middle legs as
    wave 4 forming (forming_tail). Closed pivots only."""
    from ew_compose import Composer, _odd_parts
    depth = int(policy.max_compose_depth)
    out: list[dict] = []
    if depth <= 0 or len(middle) < 4:
        return out
    mid_t = {p.t for p in middle}
    seen: set = set()
    cap = int(policy.finer_max_legs)
    for width, fs in finer:
        f_idx = {p.t: k for k, p in enumerate(fs)}
        comp = Composer(fs, policy)
        for tail_n in (0, 1, 2):
            if len(middle) - 1 - tail_n < 3:
                continue
            end_p = middle[len(middle) - 1 - tail_n]
            if end_p.t not in f_idx:
                continue
            end = f_idx[end_p.t]
            forms = (("impulse", 3),) if tail_n else FINER_FORMS
            for name, k in forms:
                for total in range(3 * k, min(cap, end) + 1, 2):
                    start = end - total
                    if fs[start].t not in mid_t:
                        continue
                    for parts in _odd_parts(total, k, total):
                        if any(x < 3 for x in parts):
                            continue                          # every leg read at this finer degree
                        cuts, acc = [start], start
                        for x in parts:
                            acc += x
                            cuts.append(acc)
                        if any(fs[c].t not in mid_t for c in cuts):
                            continue                          # top-level anchors stay pivots of the chart's degree
                        raw = comp._judge_parts(start, parts, name, depth, run_forming=False, nested=False,
                                                judge=lambda c: c, last_forming=(tail_n == 0 and name == "impulse"))
                        if raw is None:
                            continue
                        tail = None
                        if tail_n:
                            a = raw["anchors"]
                            tail = forming_tail(a[0][1], a[1][1], a[3][1],
                                                [p.price for p in middle[len(middle) - tail_n:]], policy)
                            if tail is None:
                                continue
                        key = (name, tuple(round(a[1], 6) for a in raw["anchors"]), bool(tail))
                        if key in seen:
                            continue
                        seen.add(key)
                        got = judge(raw, False) if tail_n else judge(raw)
                        if got is None or got.get("status") == FAIL:
                            continue
                        got["read_at"] = width
                        if tail:
                            got["forming_tail"] = {**tail, "times": [raw["anchors"][3][0]] +
                                                   [p.t for p in middle[len(middle) - tail_n:]]}
                            got["explained_t"] = middle[-1].t
                        out.append(got)
    return out


def forming_tail(p0: float, p1: float, p3: float, tail: list[float], policy: Policy) -> dict | None:
    """The pivots after the end of wave 3 read as wave 4 still forming (A, or A and B, with the rest to come).
    Book rules only: wave 4 never enters wave-1 territory (I-R3, judged on every tail pivot); the forming correction
    must not FAIL as a zigzag or a flat in progress (a zigzag's B never beyond A's start; a flat's B may pass it - an
    expanded flat). Returns the tail reading, or None when no corrective form keeps it."""
    from ew_rules import evaluate
    d = 1 if p3 > p0 else -1
    if any(d * (x - p1) <= 0 for x in tail):
        return None                                           # I-R3: into wave-1 territory
    if d * (tail[0] - p3) >= 0:
        return None                                           # wave 4 must move against the trend first
    forms = []
    for name in ("zigzag", "flat"):
        got = evaluate(name, [p3, *tail], complete=False, policy=policy, position="4")
        if got["status"] != FAIL:
            forms.append(got.get("forming_reading") or got.get("subtype") or name)
    if not forms:
        return None
    labels = ["A", "B"][:len(tail)]
    return {"position": "4", "labels": labels, "prices": [p3, *tail], "forms": forms,
            "beyond_wave3": d * (max(tail, key=lambda x: d * x) - p3) > 0}


def wave4_forming(swings, policy: Policy, judge) -> list[dict]:
    """Counts that end at the end of wave 3 with the newest one or two legs as wave 4 forming (prompt 6 I3; owner 2 Dec
    NIFTY 1H): waves 1-3 (wave 3 may be composed) judged as an impulse in progress, plus the forming wave-4 tail. Such a
    count explains the chart up to the newest pivot (`explained_t`). Closed pivots only."""
    from ew_compose import Composer, _odd_parts
    depth = int(policy.max_compose_depth)
    n = len(swings)
    out: list[dict] = []
    if depth <= 0 or n < 5:
        return out
    comp = Composer(swings, policy)
    for t in (1, 2):
        end = n - 1 - t
        for total in range(3, min(int(policy.compose_max_legs), end) + 1):
            for parts in _odd_parts(total, 3, total):
                start = end - total
                if start < 0:
                    continue
                raw = comp._judge_parts(start, parts, "impulse", depth, run_forming=False, nested=False,
                                        judge=lambda c: c)
                if raw is None:
                    continue
                a = raw["anchors"]
                tail = forming_tail(a[0][1], a[1][1], a[3][1], [sw.price for sw in swings[end + 1:]], policy)
                if tail is None:
                    continue
                got = judge(raw, False)                       # waves 1-3 done, wave 4 forming: not complete
                if got is None or got.get("status") == FAIL:
                    continue
                got["forming_tail"] = {**tail, "times": [a[3][0]] + [sw.t for sw in swings[end + 1:]]}
                got["explained_t"] = swings[-1].t
                out.append(got)
    return out


def score_guides(guides: dict) -> tuple[float, dict]:
    """v0.9.1 follow-up 2: score = (PASS - WARN) / evaluated guides (evaluated = PASS or WARN; INSUFFICIENT_DATA and
    NOT_YET are not evaluated). No evaluated guide -> 0. M4 guides are dicts with "status"; the M3 guide strings that
    M4 also scores are counted once (M4's copy)."""
    statuses = []
    for name, value in guides.items():
        if isinstance(value, str) and name not in M3_ONLY_GUIDES:
            continue
        statuses.append(value.get("status") if isinstance(value, dict) else value)
    met = sum(v == PASS for v in statuses)
    deviations = sum(v == WARN for v in statuses)
    evaluated = met + deviations
    score = round((met - deviations) / evaluated, 4) if evaluated else 0.0
    return score, {"met": met, "evaluated": evaluated, "deviations": deviations,
                   "text": f"{met}/{evaluated}, {deviations} deviation{'s' if deviations != 1 else ''}"}


def composed_leg_guides(count: dict) -> dict:
    """Prompt 4, A2: a composed leg's run is that leg's subdivision evidence, so its own book guides count for the
    parent: PASS when the run's guides show no deviation, WARN when one deviates (e.g. a zigzag run whose c stops short
    of its a). Guides only (never a reject)."""
    out = {}
    for leg in count.get("composition") or []:
        warns = leg.get("warns") or []
        out[f"leg_{leg['leg']}_subdivision"] = {"status": WARN if warns else PASS, "form": leg["pattern"],
                                                "deviations": warns, "source": "prompt 4 A2"}
    return out


def _key(count: dict):
    # Final tie-break (OPEN_QUESTIONS Q10): the count that explains more confirmed pivots (more anchors) first.
    # v0.9.1 (Q11): rules still missing evidence rank a count lower, so a shape without its required evidence
    # (e.g. a diagonal with no position, D-R4: "never shape alone") does not outrank a fully checked count.
    # Prompt 4: equal score -> the simpler form first (one correction before a double, a double before a triple;
    # OPEN_QUESTIONS Q16), then the count with more evaluated guides (more evidence), then recency and anchors.
    missing = sum(v == INSUFFICIENT for v in count.get("rules", {}).values())
    evaluated = (count.get("score_detail") or {}).get("evaluated", 0)
    # K-E (owner 2 Dec, real NIFTY 15m): then the count that explains more of the chart (it starts earlier) - the chart
    # is read as one continuous unit, so a larger structure ending at the same pivot comes before a part of it.
    # Prompt 6 N4: the likelihood (weighted guides, EQUAL-AT-LIMIT reduced) when ranked; the plain score otherwise.
    likelihood = count.get("weight_raw", count.get("score", 0.0))
    explained = count.get("explained_t", count["anchors"][-1][0])          # a forming wave-4 tail explains to its end
    return (STATUS_RANK.get(count["status"], 9), missing, -likelihood, -count.get("score", 0.0), complexity(count["pattern"]),
            -explained, count["anchors"][0][0], -evaluated, -len(count["anchors"]))


def complexity(pattern: str) -> int:
    return 2 if str(pattern).startswith("triple_") else 1 if str(pattern).startswith("double_") else 0


def implied_direction(count: dict) -> int:
    """Direction of the next leg: the last anchor is a confirmed pivot, so the next leg runs against the
    last leg. For a full 5- or 3-wave structure that is -d (the correction after a motive wave, or the
    resumption after a correction), which is the same formula."""
    stated = count.get("next_direction") or {"BULLISH": 1, "BEARISH": -1}.get(count.get("next_bias"))
    if stated in (1, -1):
        return stated                                     # the analyst's stated next bias wins
    legs = len(count["anchors"]) - 1
    last_leg = count["direction"] if legs % 2 == 1 else -count["direction"]
    return -last_leg


def _same(a: dict, b: dict) -> bool:
    return a["pattern"] == b["pattern"] and a["anchors"] == b["anchors"]


def breached(count: dict, price: float) -> bool:
    """True when a closed price is beyond the count's invalidation level. Rule levels sit against the count
    direction (wave-2 origin, wave-1 territory, start of W / A), except a triangle: beyond A's end (in d)."""
    inv = count.get("invalidation")
    if not inv:
        return False
    side = 1 if count["pattern"].startswith("triangle") and inv.get("scope") == "WAVE_RULE" else -1
    return side * count["direction"] * (price - inv["price"]) > 0


def extension_degree_check(count: dict) -> dict | None:
    """Order 1 M6 post-mortem basis (spec 5: "an 'extension' whose subwaves are not larger than the next-higher-degree
    waves"): for an extended_k count read by its own subwaves (BOOK method), the largest motive subwave of wave k
    against the longest other motive wave of the impulse (next-higher degree relative to the subwaves).
    None when the extension was not read from subwaves (FALLBACK or no extension guide)."""
    if not str(count.get("pattern", "")).startswith("extended_"):
        return None
    k = int(count["pattern"][-1])
    ext = (count.get("guides") or {}).get("extension")
    ext = ext if isinstance(ext, dict) else {}
    row = (ext.get("degree_basis") or {}).get(k)
    if (ext.get("method") or {}).get(k) != "BOOK" or not row:
        return None
    return {"wave": k, "subwave_max": row["subwave_max"], "next_higher_degree_max": row["next_higher_degree_max"],
            "larger": row["subwave_max"] >= row["next_higher_degree_max"]}


def post_mortem(count: dict, forms=None) -> list[str]:
    """Book post-mortem flags (section 5), as warnings only."""
    warnings = []
    a = count["anchors"]
    if count["pattern"] in ("impulse", "extended_1", "extended_3", "extended_5", "truncated") and len(a) >= 3:
        s1 = abs(a[1][1] - a[0][1]) / max(1, a[1][0] - a[0][0])
        s2 = abs(a[2][1] - a[1][1]) / max(1, a[2][0] - a[1][0])
        if s2 > s1:
            warnings.append("wave 2 steeper than wave 1: wave 2 may be unfinished")
    if count["pattern"] == "flat":
        if forms and "flat" in str(forms[0]):
            warnings.append("flat whose A wave is itself a flat")
        if len(a) == 4:
            sa = abs(a[1][1] - a[0][1]) / max(1, a[1][0] - a[0][0])
            sc = abs(a[3][1] - a[2][1]) / max(1, a[3][0] - a[2][0])
            if sc < sa:
                warnings.append("C slope shallower than A: argues against a flat")
    if count["pattern"].startswith("extended_"):
        k = int(count["pattern"][-1])
        ext = (count.get("guides") or {}).get("extension")
        ext = ext if isinstance(ext, dict) else {}
        method = (ext.get("method") or {}).get(k)
        if method == "FALLBACK" or method is None:
            warnings.append("extension judged by the length fallback, not by its own subwaves")
        elif k not in (ext.get("candidates") or []):                    # P7: its subwaves are not the larger ones
            warnings.append("extended wave whose own subwaves are not larger than the other motive waves")
    return warnings


def build(bars, policy: Policy | None = None, *, cutoff: int | None = None, last_price: float | None = None) -> dict:
    """Pivots -> candidates -> M3 rules -> guide score -> ranked primary / alternate.

    bars: closed bars with t/open/high/low/close (dicts); cutoff: the close time up to which data is known.
    last_price: the latest closed price, used for invalidation breach demotion.
    """
    policy = policy or Policy()
    bars = [SimpleNamespace(**b) if isinstance(b, dict) else b for b in bars]   # M1 reads attributes
    degrees = multi_degree(bars, policy, cutoff=cutoff)
    middle = degrees["middle"]
    bar_rows = [_row(b) for b in bars if cutoff is None or _row(b)["t"] <= cutoff]
    last_t = max((p.t for p in middle if cutoff is None or p.known <= cutoff), default=None)

    def judge(count, complete=None):
        if complete is None:
            complete = last_t is not None and count["anchors"][-1][0] < last_t
        forms, children = composition_forms(count)
        judged = validate_count(count, policy, complete=complete, forms=forms, children=children)
        if forms and len(forms) > 1 and forms[1] and judged["pattern"] == "zigzag":
            judged["b_form"] = forms[1]                       # zigzag B band by B's own composed form (A3)
        judged["complete"] = complete
        book, _ = guide_scores(judged, bar_rows, policy, lower_evidence(judged))
        judged["guides"] = {**judged["guides"], **book, **composed_leg_guides(judged)}
        judged["score"], judged["score_detail"] = score_guides(judged["guides"])
        judged["warnings"] = list(judged.get("warnings", [])) + post_mortem(judged)
        return judged

    pool = candidates(middle, policy, validate=judge, lower_pivots=degrees["lower"], cutoff=cutoff)

    leg_memo: dict = {}

    def m3_only(count):
        return validate_count(count, policy, complete=True)

    def judge_composed(count, complete=None):
        # A rule FAIL is known from M3 alone: such a composed count is dropped before evidence and guide scoring.
        if complete is None:
            complete = last_t is not None and count["anchors"][-1][0] < last_t
        forms, children = composition_forms(count)
        quick = validate_count(count, policy, complete=complete, forms=forms, children=children)
        if quick["status"] == FAIL:
            return quick
        # Single legs keep their lower-degree evidence (M3-judged, memoised per leg); a composed leg's run IS its
        # evidence (prompt 4, A2).
        own = count["subdivisions"]
        merged = []
        for k in range(len(own)):
            if isinstance(own[k], dict):
                merged.append(own[k])
                continue
            leg = (count["anchors"][k], count["anchors"][k + 1])
            if leg not in leg_memo:
                probe = {**count, "anchors": list(leg), "subdivisions": "UNVERIFIED"}
                got = subdivision_evidence(probe, degrees["lower"], m3_only, cutoff=cutoff)["subdivisions"]
                leg_memo[leg] = got[0] if isinstance(got, list) else "UNVERIFIED"
            merged.append(leg_memo[leg] if isinstance(leg_memo[leg], dict) else "UNVERIFIED")
        count["subdivisions"] = merged
        count["evidence_read"] = True                      # owner G0 round 7 F1: the legs were read
        return judge(count, complete)

    swings = _usable(middle, cutoff)
    pool += compose_candidates(swings, policy, judge=judge_composed)
    pool += wave4_forming(swings, policy, judge_composed)
    pool += finer_counts(swings, finer_swings(bars, policy, cutoff), policy, judge_composed)
    # Prompt 9 F1 (EWP-M9): an impulse that fails only on wave 4 overlapping wave 1 / wave 3 shortest gets the alternate
    # "1-2, i-ii" (extended 3 in the making) in the candidate set.
    from ew_ewp import relabel_candidates
    held = {(c["pattern"], tuple(a[0] for a in c["anchors"])) for c in pool}
    for c in relabel_candidates(pool, judge):
        key = (c["pattern"], tuple(a[0] for a in c["anchors"]))
        same = next((x for x in pool if (x["pattern"], tuple(a[0] for a in x["anchors"])) == key), None)
        if same is not None:
            same.setdefault("ewp_relabel", c["ewp_relabel"])
        elif key not in held:
            held.add(key)
            pool.append(c)
    _prior_fourth(pool, bar_rows, policy)
    out = rank(pool, last_price=last_price, policy=policy)
    out["last_pivot_t"] = last_t
    return out


def _running_flat(count: dict) -> bool:
    """EWP-F3 / method G-2: the count is or holds a running flat (its own subtype, or AMW-DIAG fix 3: any position -
    X, B, 2, 4 - incl. a provisional flat of running shape, ew_topdown.running_flats)."""
    if "running" in str(count.get("subtype") or "") and "flat" in str(count.get("subtype") or count.get("pattern")):
        return True
    from ew_topdown import running_flats
    return bool(running_flats(count))


def rank(pool: list[dict], *, last_price: float | None = None, policy: Policy | None = None,
         guide_weights: dict | None = None) -> dict:
    """Order counts, demote breached ones, pick primary / alternate, set the agreement flag. Every rule-passing count
    gets its likelihood weight % and why (prompt 6 N4, ew_likelihood)."""
    from ew_likelihood import assign
    from ew_rules import rule_id
    live, demoted = [], []
    for c in pool:
        if c["status"] == FAIL:
            continue
        if last_price is not None and breached(c, last_price):
            c = dict(c, status=FAIL, warnings=c.get("warnings", []) + ["invalidation breached: demoted"])
            demoted.append(c)
            continue
        live.append(c)
    assign(live, policy or Policy(), guide_weights)
    live.sort(key=_key)
    # Prompt 9 F3 (EWP-F3): a running flat is never the primary while another count passes (a weight matter, never a
    # discard: it stays ranked as an alternate).
    if live and _running_flat(live[0]):
        other = next((c for c in live[1:] if not _running_flat(c) and c["status"] == PASS), None)
        if other is not None:
            live.remove(other)
            live.insert(0, other)
    from ew_ewp import orthodox_pivots
    for c in live:
        c["pivots"] = orthodox_pivots(c)                     # E6: price extreme + orthodox role per anchor
    primary = live[0] if live else None
    alternate = next((c for c in live[1:] if not _same(c, primary)), None) if primary else None
    agreement = None
    if primary and alternate:
        agreement = "AGREE" if implied_direction(primary) == implied_direction(alternate) else "OPPOSE"
    rejected = sorted((c for c in pool if c["status"] == FAIL), key=lambda c: -c["anchors"][-1][0])
    return {"primary": primary, "alternate": alternate, "agreement": agreement,
            "ranked": live, "demoted": demoted,
            "rejected_counts": [{"pattern": c["pattern"], "anchors": [a[1] for a in c["anchors"]],
                                 "direction": c["direction"],
                                 "failed": sorted(k for k, v in c.get("rules", {}).items() if v == FAIL),
                                 "failed_ids": [rule_id(c["pattern"], k) for k in
                                                sorted(k for k, v in c.get("rules", {}).items() if v == FAIL)]}
                                for c in rejected[:12]],
            "rejected": sum(c["status"] == FAIL for c in pool),
            "dual_plan": agreement == "OPPOSE"}
