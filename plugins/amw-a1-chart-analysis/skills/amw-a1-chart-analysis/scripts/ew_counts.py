"""M6 count manager: primary + alternate counts, agreement flag, breach demotion, post-mortem warnings.

Ranking (book ch.2-4): rule status first (PASS > PENDING > INSUFFICIENT_DATA; FAIL never ranks), then the
rules missing evidence (fewer first, Q11), then the
guideline score (GUIDE only scores, C4), then recency (newer end anchor first). The alternate is the best
non-FAIL count that differs from the primary in pattern or anchors (book: "the alternate is the contingency
plan"). Closed bars only (C1): every pivot used has known <= cutoff. No clock logic (C2), no orders (C3).
"""
from __future__ import annotations

from types import SimpleNamespace

from ew_patterns import candidates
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


def _key(count: dict):
    # Final tie-break (OPEN_QUESTIONS Q10): the count that explains more confirmed pivots (more anchors) first.
    # v0.9.1 (Q11): rules still missing evidence rank a count lower, so a shape without its required evidence
    # (e.g. a diagonal with no position, D-R4: "never shape alone") does not outrank a fully checked count.
    missing = sum(v == INSUFFICIENT for v in count.get("rules", {}).values())
    return (STATUS_RANK.get(count["status"], 9), missing, -count.get("score", 0.0), -count["anchors"][-1][0],
            -len(count["anchors"]))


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
    if count["pattern"].startswith("extended_") and count.get("guides", {}).get("extension_basis") == "FALLBACK":
        warnings.append("extension judged by the length fallback, not by its own subwaves")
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

    def judge(count):
        complete = last_t is not None and count["anchors"][-1][0] < last_t
        judged = validate_count(count, policy, complete=complete)
        judged["complete"] = complete
        book, _ = guide_scores(judged, bar_rows, policy)
        judged["guides"] = {**judged["guides"], **book}
        judged["score"], judged["score_detail"] = score_guides(judged["guides"])
        judged["warnings"] = list(judged.get("warnings", [])) + post_mortem(judged)
        return judged

    pool = candidates(middle, policy, validate=judge, lower_pivots=degrees["lower"], cutoff=cutoff)
    return rank(pool, last_price=last_price)


def rank(pool: list[dict], *, last_price: float | None = None) -> dict:
    """Order counts, demote breached ones, pick primary / alternate, set the agreement flag."""
    live, demoted = [], []
    for c in pool:
        if c["status"] == FAIL:
            continue
        if last_price is not None and breached(c, last_price):
            c = dict(c, status=FAIL, warnings=c.get("warnings", []) + ["invalidation breached: demoted"])
            demoted.append(c)
            continue
        live.append(c)
    live.sort(key=_key)
    primary = live[0] if live else None
    alternate = next((c for c in live[1:] if not _same(c, primary)), None) if primary else None
    agreement = None
    if primary and alternate:
        agreement = "AGREE" if implied_direction(primary) == implied_direction(alternate) else "OPPOSE"
    return {"primary": primary, "alternate": alternate, "agreement": agreement,
            "ranked": live, "demoted": demoted,
            "rejected": sum(c["status"] == FAIL for c in pool),
            "dual_plan": agreement == "OPPOSE"}
