"""M7: the book's setups S1-S14 as structural levels (context for the A1 trigger; never an order).

Source: notes_VisualGuideEW_IMPLEMENTATION.md section 6 (table 6.1, 6.3). Constraints honoured here:
  - C1 closed bars only: setup state is read from the closed bars passed in, after the pattern's last anchor.
  - C2 no clock logic: lines (2-4, B-D, zigzag channel) are evaluated on bar indices, never on timestamps.
  - C3 no orders, sizing, R:R filters or exits: every setup carries execution_eligible False. Targets are only the
    levels supplied by M5 (plus the diagonal origin, which the book states as the minimum target).
  - C6 every threshold is a Policy field (trigger_buffer, break_semantics, entry_style, cluster_tolerance).

Setup dict: {"id", "side" LONG|SHORT, "trigger_level", "invalidation_level", "targets", "style", "state", "reason",
"execution_eligible": False, "pattern", "plan" PRIMARY|ALTERNATE, "oco"}.
State: ARMED | TRIGGERED | INVALIDATED | INSUFFICIENT_DATA. A setup that needs evidence that was not supplied (the lower-
degree count of the last leg, bars for a line, clusters) is returned with state INSUFFICIENT_DATA and no trigger level.
Without bars the structure is known but cannot be read against price: state ARMED.

Style classes (book labels) and the entry_style filter:
  CONSERVATIVE  confirmation by price beyond a prior structural extreme (Kennedy): S1 S2 S5 S6 S7 S8 S9 S13
  MODERATE      a line break / decisive close: S3 S11
  AGGRESSIVE    anticipation (Gorman early cluster entry, entry during the last wave, immediate 3-of-3): S4 S10 S12 S14
  policy.entry_style CONSERVATIVE returns only CONSERVATIVE setups; MODERATE returns CONSERVATIVE + MODERATE;
  AGGRESSIVE returns all.

Trigger semantics: trigger_level = structural level + side * policy.trigger_buffer. CLOSED_BAR: a close beyond the level;
INTRABAR: the bar's high (long) / low (short) beyond it. S3 is always a closed bar ("decisive close", book). The same
semantics, in the opposite direction, decide INVALIDATED (a break of invalidation_level). Order of events is read bar by
bar; a bar that breaks both the trigger and the invalidation is read as INVALIDATED.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

from ew_lines import s3_offset
from ew_types import INSUFFICIENT, Policy

ARMED, TRIGGERED, INVALIDATED = "ARMED", "TRIGGERED", "INVALIDATED"
CONSERVATIVE, MODERATE, AGGRESSIVE = "CONSERVATIVE", "MODERATE", "AGGRESSIVE"
STYLE_RANK = {CONSERVATIVE: 0, MODERATE: 1, AGGRESSIVE: 2}
# Book number (S14): "three Fibonacci relationships at the current price". Stated by the book, not a tolerance.
CLUSTER_MIN_MEMBERS = 3
_EPS = 1e-12


# ---- small helpers ------------------------------------------------------------------------------------------

def family(pattern: str | None) -> str | None:
    """Map a count's pattern name onto the setup family: impulse | ending | leading | zigzag | flat | triangle."""
    p = (pattern or "").lower()
    if "triangle" in p and not p.startswith(("double", "triple")):
        return "triangle"
    if "diagonal" in p or p in ("leading", "ending"):         # the engine's own names are "leading" / "ending"
        return "leading" if "leading" in p else "ending"
    if p.startswith("impulse"):
        return "impulse"
    if p in ("zigzag", "double_zigzag", "triple_zigzag"):
        return "zigzag"
    if p.startswith("flat"):
        return "flat"
    return None


def _prices(count: dict) -> list[float]:
    return [float(a[1]) for a in count.get("anchors") or []]


def _times(count: dict) -> list[int]:
    return [int(a[0]) for a in count.get("anchors") or []]


def _legs(count: dict) -> int:
    return max(len(count.get("anchors") or []) - 1, 0)


def implied_side(count: dict | None) -> int | None:
    """Direction (+1 / -1) the count implies for the next move, or None when it implies none.

    A count may state it as `next_direction`; otherwise: a completed impulse, ending diagonal, zigzag or flat implies a
    reversal (-d); a triangle implies the thrust opposite to its first leg (-d); a motive leg still running (impulse with
    waves 1-2, zigzag/flat with A-B) implies continuation (+d)."""
    if not count:
        return None
    if count.get("next_direction") in (1, -1):
        return int(count["next_direction"])
    fam, d, legs = family(count.get("pattern")), int(count.get("direction") or 0), _legs(count)
    if d not in (1, -1) or fam in (None, "leading"):
        return None
    if fam == "triangle":
        return -d if legs >= 4 else None
    if fam == "ending":
        return -d if legs >= 4 else None           # complete, or wave 5 forming (S4)
    if fam == "impulse":
        return -d if legs == 5 else (d if legs == 2 else None)
    # zigzag / flat (and multiples): odd number of legs = complete
    if legs >= 3 and legs % 2 == 1:
        return -d
    return d if legs >= 2 else None


def _side_word(s: int) -> str:
    return "LONG" if s > 0 else "SHORT"


def _beyond_bar(bar: Any, level: float, s: int, semantics: str) -> bool:
    """True when the closed bar is beyond `level` in direction s (CLOSED_BAR: close; INTRABAR: high/low)."""
    if semantics == "CLOSED_BAR":
        x = bar.close
    else:
        x = bar.high if s > 0 else bar.low
    return s * (x - level) > _EPS


def _bar_index(bars, t: int) -> int | None:
    for i, b in enumerate(bars):
        if b.t == t:
            return i
    return None


def _line(i1: int, y1: float, i2: int, y2: float) -> Callable[[int], float]:
    """Straight line through two (bar index, price) points, evaluated on bar indices (C2)."""
    k = (y2 - y1) / (i2 - i1)
    return lambda i: y1 + k * (i - i1)


def _scan(bars, after_t: int, level_at: Callable[[int], float | None], s: int, inval: float | None,
          semantics: str, trigger_semantics: str | None = None) -> tuple[str, float | None, int | None]:
    """Walk the closed bars after `after_t` (exclusive). Returns (state, level at trigger bar, trigger bar index)."""
    state, hit_level, hit_idx = ARMED, None, None
    tsem = trigger_semantics or semantics
    for i, bar in enumerate(bars):
        if bar.t <= after_t:
            continue
        broke = inval is not None and _beyond_bar(bar, inval, -s, semantics)
        if broke:
            return INVALIDATED, hit_level, hit_idx
        if state == ARMED:
            lvl = level_at(i)
            if lvl is not None and _beyond_bar(bar, lvl, s, tsem):
                state, hit_level, hit_idx = TRIGGERED, lvl, i
    return state, hit_level, hit_idx


def _target_prices(targets: Iterable | None, s: int, ref: float | None) -> list[float]:
    """Supplied M5 levels (dicts with "price" or plain numbers) lying in the trade direction from `ref`, nearest first."""
    out = []
    for t in targets or []:
        p = t.get("price") if isinstance(t, dict) else t
        if p is None:
            continue
        p = float(p)
        if ref is None or s * (p - ref) > 0:
            out.append(p)
    return sorted(set(out), key=lambda p: s * (p - ref) if ref is not None else s * p)


def _setup(sid: str, s: int, trigger: float | None, inval: float | None, targets: list[float], style: str,
           state: str, reason: str, pattern: str | None) -> dict:
    return {"id": sid, "side": _side_word(s), "trigger_level": trigger, "invalidation_level": inval,
            "targets": list(targets), "style": style, "state": state, "reason": reason,
            "execution_eligible": False, "pattern": pattern, "plan": "PRIMARY", "oco": None}


def _insufficient(sid: str, s: int, inval: float | None, style: str, reason: str, pattern: str | None) -> dict:
    return _setup(sid, s, None, inval, [], style, INSUFFICIENT, reason, pattern)


def _level_setup(sid: str, s: int, structural: float, inval: float, style: str, reason: str, count: dict,
                 policy: Policy, bars, after_t: int, targets, extra_targets: list[float] | None = None) -> dict:
    """A setup whose trigger is a fixed structural level (+ buffer)."""
    trig = structural + s * policy.trigger_buffer
    state, idx = ARMED, None
    if bars:
        state, _, idx = _scan(bars, after_t, lambda i: trig, s, inval, policy.break_semantics)
    tg = list(extra_targets or []) + [p for p in _target_prices(targets, s, trig) if p not in (extra_targets or [])]
    out = _setup(sid, s, trig, inval, tg, style, state, reason, count.get("pattern"))
    out["triggered_t"] = bars[idx].t if idx is not None else None          # M9: tighten triggers scan after it
    return out


def _line_setup(sid: str, s: int, p_a: tuple[int, float], p_b: tuple[int, float], inval: float, style: str,
                reason: str, count: dict, policy: Policy, bars, after_t: int, targets,
                extra_targets: list[float] | None = None, closed_only: bool = False,
                offset: float | None = None) -> dict:
    """A setup whose trigger is a line through two anchors (t, price), mapped to bar indices."""
    if not bars:
        return _insufficient(sid, s, inval, style, reason + " Needs bars to place the line.", count.get("pattern"))
    ia, ib = _bar_index(bars, p_a[0]), _bar_index(bars, p_b[0])
    if ia is None or ib is None or ia == ib:
        return _insufficient(sid, s, inval, style, reason + " Line anchors are not on the supplied bars.",
                             count.get("pattern"))
    line = _line(ia, p_a[1], ib, p_b[1])
    off = policy.trigger_buffer if offset is None else offset           # S3: ew_lines.s3_offset (one definition)
    level_at = lambda i: line(i) + s * off
    state, hit, idx = _scan(bars, after_t, level_at, s, inval, policy.break_semantics,
                            "CLOSED_BAR" if closed_only else None)
    trig = hit if hit is not None else level_at(len(bars) - 1)
    tg = list(extra_targets or []) + [p for p in _target_prices(targets, s, trig) if p not in (extra_targets or [])]
    out = _setup(sid, s, trig, inval, tg, style, state, reason, count.get("pattern"))
    out["triggered_t"] = bars[idx].t if idx is not None else None
    return out


def _lowers(lower) -> list[dict]:
    """lower_count may be one count or a list (e.g. the subdivision of C and the new impulse after C)."""
    if not lower:
        return []
    return [x for x in (lower if isinstance(lower, (list, tuple)) else [lower]) if x]


def _find_lower(lower, fams: tuple, d: int, after_t: int, legs_ok: Callable[[int], bool]) -> dict | None:
    """First lower-degree count of a family in `fams`, direction d, starting at or after `after_t`."""
    for x in _lowers(lower):
        if (family(x.get("pattern")) in fams and int(x.get("direction") or 0) == d and x.get("anchors")
                and _times(x)[0] >= after_t and legs_ok(_legs(x))):
            return x
    return None


def _iv_of_last(lower, d: int, leg_start_t: int) -> float | None:
    """Extreme of wave (iv) inside the last leg (wave 5 / C), from its lower-degree count (impulse or ending diagonal)."""
    x = _find_lower(lower, ("impulse", "ending"), d, leg_start_t, lambda n: n >= 4)
    return None if x is None else _prices(x)[4]


# ---- per-family setups ------------------------------------------------------------------------------------------

def _impulse(count, policy, bars, lower, targets) -> list[dict]:
    P, T, d, legs, pat = _prices(count), _times(count), int(count["direction"]), _legs(count), count.get("pattern")
    out: list[dict] = []
    if legs == 5:
        s = -d
        iv = _iv_of_last(lower, d, T[4])
        reason = "Five waves complete: price beyond the wave (iv)-of-5 extreme; invalidation at the end of wave 5."
        if iv is None:
            out.append(_insufficient("S1", s, P[5], CONSERVATIVE, reason + " Needs the lower-degree count of wave 5.",
                                     pat))
        else:
            out.append(_level_setup("S1", s, iv, P[5], CONSERVATIVE, reason, count, policy, bars, T[5], targets))
    elif legs == 2:
        out.append(_third_of_third(count, policy, bars, lower, targets))
    return out


def _third_of_third(count, policy, bars, lower, targets) -> dict:
    """S12: stacked 1-2 / i-ii (waves 1-2 or A-B at this degree, i-ii of the next leg at the lower degree)."""
    P, T, d, pat = _prices(count), _times(count), int(count["direction"]), count.get("pattern")
    s = d
    reason = ("Third of a third: stacked 1-2 and i-ii, no wave iii done; immediate entry (book). Book example manages "
              "the stop at 50% of the run since entry (M9).")
    lower = _find_lower(lower, ("impulse",), d, T[-1], lambda n: n == 2)
    if lower is None:
        return _insufficient("S12", s, None, AGGRESSIVE, reason + " Needs the lower-degree i-ii inside the next leg.",
                             pat)
    lp, lt = _prices(lower), _times(lower)
    inval = lp[0]                      # wave ii may not go beyond the start of wave i
    if not bars:
        return _setup("S12", s, None, inval, _target_prices(targets, s, lp[2]), AGGRESSIVE, ARMED, reason, pat)
    state, _, _ = _scan(bars, lt[2], lambda i: None, s, inval, policy.break_semantics)
    trig = bars[-1].close
    if state != INVALIDATED:
        state = TRIGGERED
    return _setup("S12", s, trig, inval, _target_prices(targets, s, trig), AGGRESSIVE, state, reason, pat)


def _diagonal(count, policy, bars, targets) -> list[dict]:
    P, T, d, legs, pat = _prices(count), _times(count), int(count["direction"]), _legs(count), count.get("pattern")
    s = -d
    out: list[dict] = []
    if legs == 5:
        origin = [P[0]]
        out.append(_level_setup("S2", s, P[4], P[5], CONSERVATIVE,
                                "Ending diagonal: price beyond the wave-4 extreme; invalidation at the diagonal extreme; "
                                "minimum target the diagonal origin.", count, policy, bars, T[5], targets, origin))
        out.append(_line_setup("S3", s, (T[2], P[2]), (T[4], P[4]), P[5], MODERATE,
                               "Ending diagonal: decisive close beyond the 2-4 line; invalidation at the diagonal "
                               "extreme; minimum target the diagonal origin.", count, policy, bars, T[5], targets,
                               origin, closed_only=True, offset=s3_offset(P[5] - P[4], policy)))
    elif legs == 4:
        inval = P[4] + d * abs(P[3] - P[2])          # wave 5 would become as long as wave 3 (K19)
        state = ARMED
        if bars:
            state, _, _ = _scan(bars, T[4], lambda i: None, s, inval, policy.break_semantics)
        out.append(_setup("S4", s, None, inval, [P[0]] + _target_prices(targets, s, P[4]), AGGRESSIVE, state,
                          "Ending diagonal, wave 5 forming: entry or scale-in during wave 5 (no break level in the "
                          "book); invalidation where wave 5 = wave 3.", pat))
    return out


def _correction(count, policy, bars, lower, targets, fam) -> list[dict]:
    P, T, d, legs, pat = _prices(count), _times(count), int(count["direction"]), _legs(count), count.get("pattern")
    out: list[dict] = []
    if legs == 2:
        return [_third_of_third(count, policy, bars, lower, targets)]
    if legs < 3 or legs % 2 == 0:
        return out
    s = -d
    a_end, b_end, c_end = P[-3], P[-2], P[-1]
    iv = _iv_of_last(lower, d, T[-2])
    if fam == "zigzag":
        reason = ("Zigzag: price beyond the (iv)-of-C extreme, used only when that level lies beyond the end of A; "
                  "invalidation at the end of C.")
        if iv is None:
            out.append(_insufficient("S5", s, c_end, CONSERVATIVE, reason + " Needs the lower-degree count of C.", pat))
        elif d * (iv - a_end) > 0:
            out.append(_level_setup("S5", s, iv, c_end, CONSERVATIVE, reason, count, policy, bars, T[-1], targets))
        out.append(_level_setup("S6", s, b_end, c_end, CONSERVATIVE,
                                "Zigzag complete: price beyond the B extreme; invalidation at the end of C.",
                                count, policy, bars, T[-1], targets))
        out.append(_s7(count, policy, bars, lower, targets, s, b_end, c_end))
        out.append(_line_setup("S13", s, (T[-4], P[-4]), (T[-2], P[-2]), c_end, CONSERVATIVE,
                               "Correction channel: closed break of the zigzag's channel line (start of A - end of B) "
                               "by the new impulse; invalidation below the new wave 2 (end of C).",
                               count, policy, bars, T[-1], targets)
                   if _impulse_from(lower, s, T[-1]) is not None else
                   _insufficient("S13", s, c_end, CONSERVATIVE, "Correction channel break: needs the lower-degree "
                                 "impulse (wave i of 3) that leaves the end of C.", pat))
    else:  # flat
        reason = "Flat: price beyond the (iv)-of-C extreme (it lies beyond the end of A); invalidation at the end of C."
        if iv is None:
            out.append(_insufficient("S8", s, c_end, CONSERVATIVE, reason + " Needs the lower-degree count of C.", pat))
        elif d * (iv - a_end) > 0:
            out.append(_level_setup("S8", s, iv, c_end, CONSERVATIVE, reason, count, policy, bars, T[-1], targets))
    return out


def _impulse_from(lower, s: int, after_t: int, legs: int | None = None) -> dict | None:
    """The lower-degree impulse (or leading diagonal) in direction s that leaves the end of the pattern."""
    return _find_lower(lower, ("impulse", "leading"), s, after_t, lambda n: n >= 1 if legs is None else n == legs)


def _s7(count, policy, bars, lower, targets, s, b_end, c_end) -> dict:
    """S7: a five-wave move through B, then entry on the following correction (book gives no break level)."""
    pat, T = count.get("pattern"), _times(count)
    reason = ("Zigzag, most conservative: a five-wave move through the B extreme, then entry on the following "
              "correction; invalidation at the end of C.")
    lower = _impulse_from(lower, s, T[-1], legs=5)
    if lower is None or s * (_prices(lower)[5] - b_end) <= 0:
        return _insufficient("S7", s, c_end, CONSERVATIVE,
                             reason + " Needs the completed lower-degree five-wave move through B.", pat)
    state = ARMED
    if bars:
        state, _, _ = _scan(bars, _times(lower)[5], lambda i: None, s, c_end, policy.break_semantics)
    return _setup("S7", s, None, c_end, _target_prices(targets, s, _prices(lower)[5]), CONSERVATIVE, state, reason,
                  pat)


def _triangle(count, policy, bars, targets) -> list[dict]:
    P, T, d, legs, pat = _prices(count), _times(count), int(count["direction"]), _legs(count), count.get("pattern")
    s = -d
    out: list[dict] = []
    if legs == 5:
        out.append(_level_setup("S9", s, P[4], P[5], CONSERVATIVE,
                                "Triangle complete: price beyond the D extreme (+ buffer); invalidation at the E extreme.",
                                count, policy, bars, T[5], targets))
        out.append(_line_setup("S11", s, (T[2], P[2]), (T[4], P[4]), P[5], MODERATE,
                               "Triangle complete: break of the B-D line; invalidation beyond E (book's conservative "
                               "alternative: beyond the B-D line).", count, policy, bars, T[5], targets))
    elif legs == 4:
        state = ARMED
        if bars:
            state, _, _ = _scan(bars, T[4], lambda i: None, s, P[1], policy.break_semantics)
        out.append(_setup("S10", s, None, P[1], _target_prices(targets, s, P[4]), AGGRESSIVE, state,
                          "Triangle, wave E forming: entry before D breaks (no break level in the book); invalidation "
                          "at the A extreme (not C).", pat))
    return out


def _cluster_setup(count, policy, bars, targets, clusters) -> dict | None:
    """S14 (Gorman): entry at a cluster of >= 3 Fibonacci relationships where the pattern ended; invalidation one
    trigger_buffer beyond the start of wave (1) of the expected move."""
    s, pat = implied_side(count), count.get("pattern")
    if s is None or _legs(count) < 3:
        return None
    start, t_end = _prices(count)[-1], _times(count)[-1]
    inval = start - s * policy.trigger_buffer
    reason = "Fibonacci cluster early entry: three relationships at the current price; invalidation one tick beyond " \
             "the start of wave (1)."
    if clusters is None or policy.cluster_tolerance is None:
        return _insufficient("S14", s, inval, AGGRESSIVE, reason + " Needs M5 clusters and policy.cluster_tolerance.",
                             pat)
    best = None
    for c in clusters:
        members = c.get("members")
        n = len(members) if isinstance(members, (list, tuple)) else int(c.get("n") or 0)
        if c.get("price") is None or n < CLUSTER_MIN_MEMBERS:
            continue
        gap = abs(float(c["price"]) - start)
        if gap <= policy.cluster_tolerance and (best is None or gap < best[0]):
            best = (gap, float(c["price"]))
    if best is None:
        return None
    trig = best[1]
    state = TRIGGERED
    if bars:
        state, _, _ = _scan(bars, t_end, lambda i: None, s, inval, policy.break_semantics)
        state = INVALIDATED if state == INVALIDATED else TRIGGERED
    return _setup("S14", s, trig, inval, _target_prices(targets, s, trig), AGGRESSIVE, state, reason, pat)


def _count_setups(count: dict, policy: Policy, bars, lower, targets, clusters) -> list[dict]:
    if not count or count.get("status") == "FAIL" or int(count.get("direction") or 0) not in (1, -1):
        return []
    fam = family(count.get("pattern"))
    if fam == "impulse":
        out = _impulse(count, policy, bars, lower, targets)
    elif fam == "ending":
        out = _diagonal(count, policy, bars, targets)
    elif fam in ("zigzag", "flat"):
        out = _correction(count, policy, bars, lower, targets, fam)
    elif fam == "triangle":
        out = _triangle(count, policy, bars, targets)
    else:
        out = []
    if fam in ("impulse", "ending", "zigzag", "flat", "triangle") and _legs(count) >= 3 and _legs(count) % 2 == 1:
        s14 = _cluster_setup(count, policy, bars, targets, clusters)
        if s14 is not None:
            out.append(s14)
    return out


def allowed_styles(entry_style: str) -> set[str]:
    """CONSERVATIVE -> {CONSERVATIVE}; MODERATE -> + MODERATE; AGGRESSIVE -> all three."""
    rank = STYLE_RANK[entry_style]
    return {k for k, v in STYLE_RANK.items() if v <= rank}


def setups(count: dict, policy: Policy, *, bars=None, lower_count: dict | None = None, alternate: dict | None = None,
           targets: list | None = None, alternate_targets: list | None = None,
           alternate_lower_count: dict | None = None, clusters: list | None = None) -> list[dict]:
    """Book setups for the primary count (and, when the alternate implies the opposite direction, the alternate).

    count / alternate: count dicts from ew_types.new_count (P0 first). lower_count: one lower-degree count or a
    list (the subdivision of the last leg, wave 5 / wave C; the i-ii or the new impulse after it). targets: M5 levels for the primary (dicts with "price").
    clusters: M5 clusters ({"price", "members"}), used by S14 only. Dual plan (book 6.3): when primary and alternate
    imply opposite directions, both sides are returned, each with its own invalidation, linked by oco = "OCO".
    Only setups whose style is allowed by policy.entry_style are returned."""
    out = _count_setups(count, policy, bars, lower_count, targets, clusters)
    if alternate:
        ps, alt_s = implied_side(count), implied_side(alternate)
        if ps is not None and alt_s is not None and ps != alt_s:
            alt = _count_setups(alternate, policy, bars, alternate_lower_count, alternate_targets, clusters)
            for x in alt:
                x["plan"] = "ALTERNATE"
            out.extend(alt)
            for x in out:
                x["oco"] = "OCO"
    keep = allowed_styles(policy.entry_style)
    return [x for x in out if x["style"] in keep]
