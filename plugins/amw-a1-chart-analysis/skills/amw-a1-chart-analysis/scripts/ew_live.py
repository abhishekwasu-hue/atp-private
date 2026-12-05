"""Prompt 6 I1-I3, J2-J3, R1-R2, S1-S2: live state of a forming correction, its target zone, the sub-count of the
forming leg, plans at two degrees (analysis only), deep / sideways scenarios and the related-instrument comparison.

Prices only (pivot inputs and the last closed price); no clock. Ratios are the book's (App. A); the zone band is
Policy.cluster_tolerance x the motive count's full range (the engine's M5 cluster band).
  I2  A projection the last price has already crossed is STALE; the target zone is the nearest group of independent
      measurements beyond the price that fits in one band: C = 1.618 A, the prior lower-degree fourth wave, .382 of
      the whole prior motive move (and C = A / .618 A / .5 / .618 retracements when they are the nearest).
  I3  Sub-count of the forming motive leg (C, 3 or 5): sub-wave rules (impulse rules one degree lower), sub-wave 4 zone
      .236 / .382 of sub-wave 3, its rule level (the end of sub-wave 1), sub-wave 5 projection .382 x net 0-3 from the
      sub-wave 4 zone; forming_leg() reads i, ii, iii (iv) from the lower-degree swings after the leg's start.
  R2  scenario_events(): a close beyond a scenario's void level voids it and re-ranks the rest (logged with its bar).
  J2  The lower-degree plan (with the forming leg) is armed only inside its own pullback zone; a price already beyond
      that zone is WAIT. J1's higher-degree plan after the correction is armed only inside the target zone.
  J3  Trigger, invalidation, targets and the option structure TYPE only - strikes, stop, lots and exits stay with the
      user's own settings.
"""
from __future__ import annotations

from ew_types import Policy


def _d(a: float, b: float) -> int:
    return 1 if b > a else -1


def _beyond(price: float, level: float, d: int) -> bool:
    """`price` is beyond `level` in direction d (d = -1: below)."""
    return (price - level) * d > 0


def structure_type(direction: int) -> str:
    """J3: the credit-spread direction for a plan (type only)."""
    return "bull put credit spread" if direction > 0 else "bear call credit spread"


def correction_state(motive: list[float], a_end: float, b_end: float, last: float, policy: Policy | None = None, *,
                     prior_lower_fourth: float | None = None, wave2_character: str | None = None,
                     channel_target: float | None = None) -> dict:
    """A zigzag wave 4 (or B) after the motive 0-1-2-3 (`motive`), its A end, B end and the last closed price.
    channel_target (prompt 8 CH-OUT): the zigzag channel's C target at the last bar (end-A parallel, ew_lines CH5). It
    joins the chosen zone as one more independent anchor (a member) when it lies inside the zone; it does not choose
    or widen the zone (both moved the K-G answer key: OPEN_QUESTIONS Q47). It is always listed in `levels`."""
    policy = policy or Policy()
    p0, p1, p2, p3 = motive
    d = _d(p0, p3)                                       # the motive direction; the correction moves -d
    a_len = abs(p3 - a_end)
    full = abs(p3 - p0)
    # (name, independent anchor class, price): one measurement per class goes into the target zone (I2).
    proj = [("C = A", "multiple", b_end - d * a_len), ("C = 1.618 A", "multiple", b_end - d * 1.618 * a_len),
            ("C = .618 A beyond A", "multiple", a_end - d * .618 * a_len),
            (".382 of the motive", "retracement", p3 - d * .382 * full),
            (".5 of the motive", "retracement", p3 - d * .5 * full),
            (".618 of the motive", "retracement", p3 - d * .618 * full)]
    if prior_lower_fourth is not None:
        proj.append(("prior lower-degree fourth wave", "fourth", prior_lower_fourth))

    # ACTIVE: still ahead of the price in the correction's direction (-d); STALE: the price has already crossed it.
    levels = [{"name": n, "class": c, "price": p, "state": "ACTIVE" if _beyond(p, last, -d) else "STALE"}
              for n, c, p in proj]
    band = (policy.cluster_tolerance or 0.0) * (max(motive) - min(motive))
    # The zone is drawn from the correction's own start (B): it stays while the price trades inside it, and only
    # when the price has crossed all of it is it STALE - then the next zone ahead of the price is drawn (I2).
    zone = _zone([lv for lv in levels if _beyond(lv["price"], b_end, -d)], band, last)
    zone_state = "ACTIVE"
    if zone and _beyond(last, min(x["price"] for x in zone) if d > 0 else max(x["price"] for x in zone), -d) and \
            all(_beyond(last, x["price"], -d) for x in zone):
        zone_state = "STALE"
        zone = _zone([lv for lv in levels if lv["state"] == "ACTIVE"], band, last)
    if zone and channel_target is not None:
        ch_lv = {"name": "C channel (end-A parallel)", "class": "channel", "price": channel_target,
                 "state": "ACTIVE" if _beyond(channel_target, last, -d) else "STALE"}
        levels.append(ch_lv)
        prices = [x["price"] for x in zone]
        if min(prices) <= channel_target <= max(prices):
            zone = zone + [ch_lv]
    lo, hi = (min(x["price"] for x in zone), max(x["price"] for x in zone)) if zone else (None, None)
    w1 = abs(p1 - p0)
    net = full
    wave5 = []
    if zone:
        for name, size in ((".382 x net 0-3", .382 * net), (".618 x net 0-3", .618 * net), ("wave 5 = wave 1", w1)):
            a, b = sorted((lo + d * size, hi + d * size))
            row = {"name": name, "low": a, "high": b}
            if name == "wave 5 = wave 1" and not _beyond(max(a, b) if d > 0 else min(a, b), p3, d):
                row["tag"] = "truncation risk"           # it would end short of wave 3's end
            wave5.append(row)
    sharp = "SHARP"                                          # a zigzag
    return {"b_over_a": round(abs(b_end - a_end) / a_len, 2) if a_len else None,
            "alternation": None if wave2_character is None else "MET" if wave2_character != sharp else "NOT MET",
            "levels": levels, "zone": {"low": lo, "high": hi, "members": [x["name"] for x in zone],
                                       "redrawn": zone_state == "STALE"},
            "wave5": wave5, "rule_level": p1, "last": last, "direction": d}


def sub_count(c_start: float, i_end: float, ii_end: float, iii_end: float, last: float, *, iv_end: float | None = None,
              policy: Policy | None = None) -> dict:
    """I3: the forming motive leg's sub-count so far (i, ii, iii and, once formed, iv), with the sub-wave rules (the
    impulse rules one degree lower: ii never beyond the leg's start, iii beyond i and never the shortest, iv never into
    i's territory - ew_rules, I-R1..I-R3)."""
    from ew_rules import evaluate
    d = _d(c_start, i_end)
    iii = abs(iii_end - ii_end)
    z = sorted((iii_end - d * .236 * iii, iii_end - d * .382 * iii))
    net = abs(iii_end - c_start)
    near, far = (z[1], z[0]) if d < 0 else (z[0], z[1])
    proj = sorted((near + d * .382 * net, far + d * .382 * net))
    prices = [c_start, i_end, ii_end, iii_end] + ([iv_end] if iv_end is not None else [])
    rules = evaluate("impulse", prices, complete=False, policy=policy or Policy())
    return {"sub4_zone": {"low": round(z[0], 1), "high": round(z[1], 1)}, "rule_level": i_end,
            "sub5_projection": {"low": round(proj[0], 1), "high": round(proj[1], 1)}, "direction": d, "last": last,
            "price_beyond_sub4_zone": _beyond(last, near if d > 0 else z[0], d) and not (z[0] <= last <= z[1]),
            "iv_formed": iv_end is not None, "rules": rules["status"], "failed_ids": rules.get("failed_ids", []),
            "at_limit": rules.get("at_limit", [])}


def forming_leg(start_t, start_price: float, direction: int, swings_after: list, last: float,
                policy: Policy | None = None, *, provisional_t=None) -> dict | None:
    """I3 from the engine: the forming motive leg (C, 3 or 5) that started at (start_t, start_price) moving in
    `direction`, sub-counted from the lower-degree swings after its start (ew_pivots.after_anchor: alternating pivots
    plus the newest extreme, provisional). i = the first swing in the leg's direction, then ii, iii (iv once formed).
    None when fewer than three sub-waves exist; a sub-count that breaks a sub-wave rule is returned with its failed
    rule IDs (status FAIL) - it is reported, never drawn as a valid count."""
    sw = [p for p in swings_after if p.t > start_t]
    while sw and (sw[0].price - start_price) * direction <= 0:
        sw.pop(0)                                       # a swing against the leg first is not its wave i
    if len(sw) >= 4 and sw[3].t == provisional_t:
        sw = sw[:3]                                     # the newest extreme is provisional: (iv) is forming, not formed
    if len(sw) < 3:
        return None
    iv = sw[3].price if len(sw) >= 4 else None
    sub = sub_count(start_price, sw[0].price, sw[1].price, sw[2].price, last, iv_end=iv, policy=policy)
    names = ["(i)", "(ii)", "(iii)", "(iv)"]
    sub["labels"] = [(p.t, p.price, names[k]) for k, p in enumerate(sw[:4])]
    sub["start"] = (start_t, start_price)
    sub["provisional"] = [names[k] for k, p in enumerate(sw[:4]) if p.t == provisional_t]   # e.g. (iii) still extending
    return sub


def plans(state: dict | None, sub: dict | None, *, wait_reason: str | None = None) -> list[dict]:
    """J1 / J2 / J3 (analysis only). `wait_reason` (I1: e.g. the latest bars are off-screen) keeps every plan at WAIT.
    A sub-count that breaks a sub-wave rule gives no lower-degree plan."""
    out = []
    zone = (state or {}).get("zone") or {}
    last = (state or {}).get("last")
    if state and zone.get("low") is not None:
        inside = zone["low"] <= last <= zone["high"]
        d_next = state["direction"]                       # the motive resumes after the correction
        out.append({"degree": "higher", "plan": "after the correction ends: with the next motive wave",
                    "state": "ARMED" if inside else "WAIT (armed only in the target zone)",
                    "zone": zone, "invalidation": state["rule_level"], "targets": state["wave5"],
                    "structure": structure_type(d_next)})
    if sub and sub.get("rules") != "FAIL":
        z = sub["sub4_zone"]
        inside = z["low"] <= sub["last"] <= z["high"]
        out.append({"degree": "lower", "plan": "inside the forming leg: at its sub-wave 4 pullback",
                    "state": "ARMED" if inside else "WAIT (price beyond the sub-wave 4 zone)" if sub["price_beyond_sub4_zone"]
                    else "WAIT (not yet at the sub-wave 4 zone)",
                    "zone": z, "invalidation": sub["rule_level"], "targets": [sub["sub5_projection"]],
                    "structure": structure_type(sub["direction"])})
    if wait_reason:
        for p in out:
            p["state"] = f"WAIT ({wait_reason})"
    return out


def scenarios(motive_start: float, motive_end: float, matrix: dict | None = None,
              prior_lower_fourth: float | None = None, time: dict | None = None,
              policy: Policy | None = None) -> list[dict]:
    """R1 / R2: both characters of a forming correction with their weights, confirmation and void levels."""
    d = _d(motive_start, motive_end)
    full = abs(motive_end - motive_start)
    lvl = lambda r: round(motive_end - d * r * full, 1)          # noqa: E731
    w_sharp = w_side = 50.0
    if matrix and matrix.get("passing"):
        s = sum(r["weight"] for r in matrix["passing"] if r["character"] == "SHARP")
        t = sum(r["weight"] for r in matrix["passing"] if r["character"] == "SIDEWAYS")
        if s + t:
            w_sharp, w_side = round(100 * s / (s + t), 1), round(100 * t / (s + t), 1)
    deep = {"character": "deep / sharp (zigzag family)", "weight": w_sharp,
            "retracements": {".5": lvl(.5), ".618": lvl(.618), ".786": lvl(.786)},
            "prior_lower_fourth": prior_lower_fourth,
            "confirms": f"a close beyond the .382 retracement ({lvl(.382)}) in three legs with a five-wave C",
            "void": f"beyond the motive's start ({motive_start}) - the rule level",
            "confirm_level": lvl(.382), "void_level": float(motive_start)}
    side = {"character": "shallow / sideways (flat, triangle, combination)", "weight": w_side,
            "retracements": {".236": lvl(.236), ".382": lvl(.382)},
            "confirms": "overlapping legs that hold above the .382 retracement and take more bars",
            "void": f"a close beyond the .5 retracement ({lvl(.5)})",
            "confirm_level": None, "void_level": lvl(.5)}
    # Prompt 7 R / T10: each scenario carries its expected time window; a forming correction's time evidence shifts the
    # weights (shallow price after few bars keeps the sideways scenario open; deep price reached quickly favours sharp).
    if time:
        policy = policy or Policy()
        ws = time.get("windows") or []
        deep["time_windows"] = [w for w in ws if w["ratio"] <= .618]
        side["time_windows"] = [w for w in ws if 1.0 <= w["ratio"] <= 1.618]
        f = float(policy.time_scenario_factor)
        ch = time.get("character")
        if ch == "INCOMPLETE?":
            side["weight"] *= f
        elif ch == "PRICE":
            deep["weight"] *= f
        total = deep["weight"] + side["weight"]
        if total:
            deep["weight"], side["weight"] = round(100 * deep["weight"] / total, 1), round(100 * side["weight"] / total, 1)
        deep["time_note"] = side["time_note"] = time.get("scenario_note")
    return sorted([deep, side], key=lambda x: -x["weight"])


def scenario_events(scen: list[dict], motive_start: float, motive_end: float, closes: list[tuple]) -> dict:
    """R2: when price chooses. `closes` = (t, close) of the closed bars after the corrected wave's end, in order. A close
    beyond a scenario's void level voids it: its weight goes to 0 and the others are re-ranked to 100 %; a close beyond
    the deep scenario's .382 confirmation level is logged (its price part; the three legs with a five-wave C are the
    structure's own evidence) without changing a weight. Every event is logged with its bar."""
    d = _d(motive_start, motive_end)                     # the corrected wave's direction; the correction moves -d
    out = [dict(x) for x in scen]
    log, voided, confirmed = [], set(), set()
    for t, close in closes:
        for k, x in enumerate(out):
            if k in voided:
                continue
            v = x.get("void_level")
            if v is not None and _beyond(close, v, -d):
                voided.add(k)
                x["weight"] = 0.0
                rest = sum(y["weight"] for j, y in enumerate(out) if j not in voided)
                for j, y in enumerate(out):
                    if j not in voided:
                        y["weight"] = round(100.0 * y["weight"] / rest, 1) if rest else 0.0
                log.append({"t": t, "close": close, "scenario": x["character"], "event": "VOID", "level": v,
                            "weights": {y["character"]: y["weight"] for y in out}})
            c = x.get("confirm_level")
            if c is not None and k not in confirmed and k not in voided and _beyond(close, c, -d):
                confirmed.add(k)
                log.append({"t": t, "close": close, "scenario": x["character"], "event": "CONFIRM LEVEL CROSSED",
                            "level": c, "weights": {y["character"]: y["weight"] for y in out}})
    for k, x in enumerate(out):
        x["state"] = "VOID" if k in voided else "PRICE CONFIRM LEVEL CROSSED" if k in confirmed else "OPEN"
    return {"scenarios": sorted(out, key=lambda x: -x["weight"]), "events": log}


def compare(rows: list[dict], *, direction_score: bool | None = None, policy: Policy | None = None) -> dict:
    """S1 / S2: one row per instrument (instrument, position, pattern, depth, character, weight, invalidation).
    A different character between them is normal, never a reject; direction agreement is context only, unless the
    Policy switch `compare_direction_scored` (or `direction_score`) is on: then a row whose direction disagrees with the
    group's majority direction has its weight multiplied by Policy.direction_disagree_factor (no majority: no change)."""
    policy = policy or Policy()
    scored = policy.compare_direction_scored if direction_score is None else bool(direction_score)
    table = [{k: r.get(k) for k in ("instrument", "position", "pattern", "depth", "character", "weight", "invalidation",
                                    "direction")} for r in rows]
    chars = {r["character"] for r in table}
    dirs = [r["direction"] for r in table if r.get("direction") is not None]
    if scored and dirs:
        ups, downs = dirs.count(1), dirs.count(-1)
        major = 1 if ups > downs else -1 if downs > ups else None
        for r in table:
            if major is not None and r.get("direction") not in (None, major) and r.get("weight") is not None:
                r["weight"] = round(float(r["weight"]) * policy.direction_disagree_factor, 1)
                r["direction_effect"] = f"x{policy.direction_disagree_factor} (against the group's direction)"
    return {"table": table, "characters": "DIFFERENT (normal)" if len(chars) > 1 else "SAME",
            "direction": "AGREE" if len(set(dirs)) == 1 else "DISAGREE" if dirs else None,
            "direction_scored": bool(scored), "rejected": []}


def _zone(active: list[dict], band: float, last: float) -> list[dict]:
    """The target zone: one ACTIVE measurement per independent anchor class (wave multiple, prior lower-degree fourth
    wave, retracement of the whole motive), the combination with the smallest span that fits in the band (ties: the
    one nearest the price); at least two classes."""
    from itertools import product
    classes: dict[str, list[dict]] = {}
    for lv in active:
        classes.setdefault(lv["class"], []).append(lv)
    best = None
    names = sorted(classes)
    for k in range(len(names), 1, -1):                    # as many independent classes as possible first
        from itertools import combinations
        for subset in combinations(names, k):
            for combo in product(*(classes[c] for c in subset)):
                prices = [x["price"] for x in combo]
                span = max(prices) - min(prices)
                if span > band:
                    continue
                key = (span, min(abs(x - last) for x in prices))
                if best is None or key < best[0]:
                    best = (key, list(combo))
        if best is not None:
            return best[1]
    return []
