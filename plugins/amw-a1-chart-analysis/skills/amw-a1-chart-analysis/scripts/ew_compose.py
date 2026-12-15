"""M2b (prompt 4, A2): composed candidates - a leg of a count may be a run of 3 or 5 consecutive legs.

Root cause this fixes (owner reading, NIFTY 30m): M2 built counts only from windows of consecutive middle-degree pivots,
so a B wave made of three legs that ends beyond the start of A (an expanded or running flat) was never proposed.

Here any leg of a candidate may span a run of 3 or 5 consecutive legs (recursively, up to Policy.max_compose_depth)
when that run validates at the next lower degree in the form its position allows (A1, book rules):
  wave 2: zigzag, flat, double / triple zigzag, double / triple three; never a stand-alone triangle
  wave 4: any corrective form, a triangle included
  B of a zigzag: any corrective form;  B of a flat (and A of a flat): never a triangle (a flat only with a WARN guide)
  X of a double / triple zigzag: any corrective form;  X of a double / triple three: never a triangle
  W / Y / Z of a double / triple zigzag: zigzags;  of a combination: never a triangle except the last component
  legs 1 / 3 / 5 / A / C: motive (impulse; a leading diagonal as 1 / A, an ending diagonal as 5 / C)
The composed leg's end points are the run's first and last pivots; the run is that leg's subdivision evidence and its
inner pivots carry lower-degree labels (a-b-c, w-x-y, a-b-c-d-e, i-v). Only M3 judges a run (RULE = FAIL); the best
non-FAIL reading per span and position is kept. Closed bars only: every pivot used is confirmed by the cutoff.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Callable, Sequence

from ew_types import FAIL, INSUFFICIENT, PASS, PENDING, Pivot, Policy, direction, new_count
from ew_rules import validate_count

CORR, MOT = "CORRECTIVE", "MOTIVE"
_RANK = {PASS: 3, PENDING: 2, INSUFFICIENT: 1}

# Per top-level pattern: (role, position) of each leg, in order.
LEG_ROLES: dict[str, list[tuple[str, str]]] = {
    "zigzag": [(MOT, "A"), (CORR, "ZZ_B"), (MOT, "C")],
    "flat": [(CORR, "FLAT_A"), (CORR, "FLAT_B"), (MOT, "C")],
    "double_zigzag": [(CORR, "W_ZZ"), (CORR, "X_DZ"), (CORR, "W_ZZ")],
    "double_three": [(CORR, "W_DT"), (CORR, "X_DT"), (CORR, "Y_DT")],
    "triple_zigzag": [(CORR, "W_ZZ"), (CORR, "X_DZ"), (CORR, "W_ZZ"), (CORR, "X_DZ"), (CORR, "W_ZZ")],
    "triple_three": [(CORR, "W_DT"), (CORR, "X_DT"), (CORR, "W_DT"), (CORR, "X_DT"), (CORR, "Z_DT")],
    "impulse": [(MOT, "1"), (CORR, "2"), (MOT, "3"), (CORR, "4"), (MOT, "5")],
    "triangle": [(CORR, "TRI"), (CORR, "TRI"), (CORR, "TRI"), (CORR, "TRI"), (CORR, "TRI_E")],
    # diagonal subwaves: zigzags / threes (D-R5); the motive-direction legs 1 / 3 / 5 may also be fives (leading, D-R6)
    "leading": [(CORR, "TRI")] * 5,
    "ending": [(CORR, "TRI")] * 5,
}
DIAGONALS = ("leading", "ending")
# Top-level patterns composed per number of legs (4 legs = the newest window only, last wave forming).
# AMW-DIAG fix 1 (owner order: a failed impulse always adds the diagonal reading, method G-10; book D-R1..D-R5): the
# diagonals are composed like the impulse - their legs are threes (ending 3-3-3-3-3, leading 3-3-3-3-3 or 5-3-5-3-5),
# so wherever a leg's own swings show, a diagonal exists only as a composed count.
COMPOSED_BY_LEGS = {3: ("zigzag", "flat", "double_zigzag", "double_three"),
                    5: ("impulse", "leading", "ending", "triangle", "triple_zigzag", "triple_three"),
                    4: ("impulse", "leading", "ending", "triangle")}

_ALL3 = ("zigzag", "flat", "double_zigzag", "double_three")
_ALL5 = ("triangle", "triple_zigzag", "triple_three")
# Forms a run may take at each position, by the run's number of legs (3 or 5).
FORMS: dict[str, dict[int, tuple[str, ...]]] = {
    "2": {3: _ALL3, 5: ("triple_zigzag", "triple_three")},
    "4": {3: _ALL3, 5: _ALL5},
    "ZZ_B": {3: _ALL3, 5: _ALL5},
    "FLAT_A": {3: _ALL3, 5: ("triple_zigzag", "triple_three")},
    "FLAT_B": {3: _ALL3, 5: ("triple_zigzag", "triple_three")},
    "X_DZ": {3: _ALL3, 5: _ALL5},
    "X_DT": {3: _ALL3, 5: ("triple_zigzag", "triple_three")},
    "W_ZZ": {3: ("zigzag",), 5: ()},
    "W_DT": {3: ("zigzag", "flat", "double_zigzag"), 5: ("triple_zigzag",)},
    "Y_DT": {3: ("zigzag", "flat", "double_zigzag"), 5: ("triangle", "triple_zigzag")},
    "Z_DT": {3: ("zigzag", "flat", "double_zigzag"), 5: ("triangle", "triple_zigzag")},
    "TRI": {3: ("zigzag", "flat", "double_zigzag", "double_three"), 5: ("triple_zigzag", "triple_three")},
    "TRI_E": {3: _ALL3, 5: _ALL5},
    "1": {5: ("impulse", "leading")}, "A": {5: ("impulse", "leading")},
    "3": {5: ("impulse",)},
    "5": {5: ("impulse", "ending")}, "C": {5: ("impulse", "ending")},
}
SUB_LABELS = {"zigzag": "abc", "flat": "abc", "double_zigzag": "wxy", "double_three": "wxy",
              "triple_zigzag": "wxyxz", "triple_three": "wxyxz", "triangle": "abcde",
              "impulse": ("i", "ii", "iii", "iv", "v"), "leading": ("i", "ii", "iii", "iv", "v"),
              "ending": ("i", "ii", "iii", "iv", "v")}

Judge = Callable[[dict], dict]


def _odd_parts(total: int, k: int, maximum: int) -> list[tuple[int, ...]]:
    """Every split of `total` legs into k odd parts, each part 1, 3 or 5 (<= maximum)."""
    sizes = [s for s in (1, 3, 5) if s <= maximum]
    out: list[tuple[int, ...]] = []

    def rec(left: int, slots: int, acc: tuple[int, ...]):
        if slots == 0:
            if left == 0:
                out.append(acc)
            return
        for s in sizes:
            if s <= left - (slots - 1):
                rec(left - s, slots - 1, acc + (s,))
    rec(total, k, ())
    return out


def forming_parts(total: int, k: int, maximum: int) -> list[tuple[int, ...]]:
    """AMW-DIAG fix 1: splits of `total` legs into k parts whose LAST part is an even run of 4+ legs - a forming motive
    leg (waves 1-4 done, wave 5 running; Composer.reading) - and the other parts odd (1, 3 or 5)."""
    out: list[tuple[int, ...]] = []
    for last in range(4, min(total, maximum) + 1, 2):
        out += [head + (last,) for head in _odd_parts(total - last, k - 1, maximum)] if k > 1 else []
    return out


def _key(reading: dict) -> tuple:
    """Best reading of a run: rule status, fewer rules missing evidence, then the simpler form (one correction before a
    double before a triple - OPEN_QUESTIONS Q16), then the reading with more of its own legs verified (composed)."""
    missing = sum(v == INSUFFICIENT for v in reading.get("rules", {}).values())
    name = str(reading.get("pattern"))
    complexity = 2 if name.startswith("triple_") else 1 if name.startswith("double_") else 0
    return (_RANK.get(reading["status"], 0), -missing, -complexity, reading.get("composed_parts", 0))


class Composer:
    """Memoised run readings over one alternating pivot sequence (one cutoff)."""

    def __init__(self, swings: Sequence[Pivot], policy: Policy):
        self.swings = list(swings)
        self.policy = policy
        self._memo: dict = {}

    def anchor(self, i: int) -> tuple:
        p = self.swings[i]
        return (p.t, p.price, p.known)

    def reading(self, i: int, j: int, role: str, position: str, depth: int, forming: bool = False,
                only: str | None = None) -> dict | None:
        """Best non-FAIL reading of swings[i..j] (j - i legs, 3 or 5 or more when nested) as ONE leg in `position`.
        only: restrict to one form (None when that form is not allowed at the position or every reading FAILs)."""
        key = (i, j, role, position, depth, forming, only)
        if key in self._memo:
            return self._memo[key]
        self._memo[key] = None                                   # guards re-entry
        best = None
        legs = j - i
        if depth > 0 and legs >= 3 and legs % 2 == 1:
            for k in (3, 5):
                names = FORMS.get(position, {}).get(k, ())
                if forming and role == MOT and k == 3:
                    names = ("impulse",)                         # a forming motive leg: waves 1-3 so far
                if only is not None:
                    names = tuple(x for x in names if x == only)
                if not names:
                    continue
                for parts in _odd_parts(legs, k, legs):
                    if any(p > 1 for p in parts) and depth - 1 <= 0:
                        continue
                    for name in names:
                        got = self._judge_parts(i, parts, name, depth - 1, run_forming=forming, nested=True)
                        if got is not None and (best is None or _key(got) > _key(best)):
                            best = got
        if depth > 0 and forming and role == MOT and legs >= 4 and legs % 2 == 0:
            # AMW-DIAG fix 1: a forming motive leg whose waves 1-4 are done and whose wave 5 runs now (its inner swings
            # after the wave-4 end are the forming wave's own) - the in-progress form of the main engine (IN_PROGRESS),
            # one degree down: impulse or the diagonal its position allows (leading as 1 / A, ending as 5 / C).
            allowed = FORMS.get(position, {}).get(5, ())
            names = tuple(x for x in ("impulse",) + DIAGONALS if x in allowed)
            if only is not None:
                names = tuple(x for x in names if x == only)
            for parts in _odd_parts(legs, 4, legs):
                if any(p > 1 for p in parts) and depth - 1 <= 0:
                    continue
                for name in names:
                    got = self._judge_parts(i, parts, name, depth - 1, run_forming=True, nested=True)
                    if got is not None and (best is None or _key(got) > _key(best)):
                        best = got
        self._memo[key] = best
        return best

    def _judge_parts(self, i: int, parts: tuple[int, ...], name: str, depth: int, *, run_forming: bool,
                     nested: bool, judge: Judge | None = None, last_forming: bool = False) -> dict | None:
        """Validate `name` over consecutive parts starting at swings[i]; parts > 1 need a nested reading."""
        idx = [i]
        for p in parts:
            idx.append(idx[-1] + p)
        anchors = [self.anchor(x) for x in idx]
        try:
            d = direction(anchors[0][1], anchors[1][1])
        except ValueError:
            return None
        roles = LEG_ROLES.get(name)                              # diagonals: threes (D-R5), LEG_ROLES above
        if roles is None:
            return None
        subs: list[dict | None] = []
        for k, p in enumerate(parts):
            if p == 1:
                subs.append(None)
                continue
            role, pos = roles[k]
            leg_forming = last_forming and k == len(parts) - 1
            sub = self.reading(idx[k], idx[k + 1], role, pos, depth, forming=leg_forming)
            if sub is None:
                return None
            subs.append(sub)
        count = new_count(name, d, anchors, degree="lower" if nested else self.swings[idx[-1]].degree)
        count["position"] = None
        count["composition"] = [self._leg_entry(k, idx, s) for k, s in enumerate(subs) if s is not None]
        count["subdivisions"] = [({"leg": k + 1, "family": s["family"], "waves": 5 if s["family"] == MOT else 3,
                                   "pattern": s["pattern"], "status": s["status"], "anchors": s["anchors"],
                                   "composed": True} if s else "UNVERIFIED") for k, s in enumerate(subs)]
        if judge is not None:
            return judge(count)
        forms = [s["pattern"] if s else None for s in subs]
        count["evidence_read"] = True                       # owner G0 round 7 F1: a single leg is no W / Y here
        children = subs if all(subs) and name.startswith(("double_", "triple_")) else None
        judged = validate_count(count, self.policy, complete=not run_forming, forms=forms, children=children)
        if judged["status"] == FAIL or judged["status"] not in _RANK:
            return None
        family = MOT if name in ("impulse", "leading", "ending") else CORR
        return {"pattern": name, "subtype": judged.get("subtype"), "status": judged["status"],
                "rules": judged["rules"], "guides": judged.get("guides", {}), "family": family, "anchors": anchors,
                "composition": count["composition"], "composed_parts": sum(p > 1 for p in parts)}

    def _leg_entry(self, k: int, idx: list[int], sub: dict) -> dict:
        labels = SUB_LABELS.get(sub["pattern"], "")
        inner = sub["anchors"][1:-1]
        return {"leg": k + 1, "pattern": sub["pattern"], "subtype": sub.get("subtype"), "status": sub["status"],
                "family": sub["family"], "anchors": list(sub["anchors"]),
                "labels": [(a[0], a[1], str(labels[n])) for n, a in enumerate(inner) if n < len(labels)],
                "warns": sorted(g for g, v in (sub.get("guides") or {}).items()
                                if (v.get("status") if isinstance(v, dict) else v) == "WARN"),
                "composition": sub.get("composition", [])}


def candidates(swings: Sequence[Pivot], policy: Policy, *, judge: Judge, newest_only_forming: bool = True) -> list[dict]:
    """Composed top-level counts (at least one leg composed) for the last `policy.candidate_windows` window ends.
    The newest window may end with a forming last wave (4 legs: impulse 1-4, triangle A-D; or a forming last leg that
    is itself a run of 3 legs, waves i-iii of a motive C / 5). `judge` is M6's judge (M3 + guides + score)."""
    depth = int(policy.max_compose_depth)
    if depth <= 0 or len(swings) < 4:
        return []
    comp = Composer(swings, policy)
    out: list[dict] = []
    seen: set = set()
    n = len(swings)
    for back in range(max(0, int(policy.candidate_windows))):
        end = n - 1 - back
        for k, names in COMPOSED_BY_LEGS.items():
            if k == 4 and back != 0:
                continue
            for total in range(k, min(int(policy.compose_max_legs), end) + 1):
                for parts in _odd_parts(total, k, total):
                    if not any(p > 1 for p in parts):
                        continue
                    start = end - total
                    if start < 0:
                        continue
                    for name in names:
                        last_forming = back == 0 and (LEG_ROLES[name][len(parts) - 1][0] == MOT or name in DIAGONALS)
                        got = comp._judge_parts(start, parts, name, depth, run_forming=False, nested=False,
                                                judge=judge, last_forming=last_forming)
                        if got is None or got.get("status") == FAIL:
                            continue
                        key = (got["pattern"], tuple(got["anchors"]))
                        if key not in seen:
                            seen.add(key)
                            out.append(got)
    return out


def composition_forms(count: dict) -> tuple[list | None, list | None]:
    """(forms, children) for M3 from a composed count: the composed legs' patterns (None for single legs), and the
    component readings of a double / triple structure when every component is composed."""
    comp = count.get("composition")
    if not comp:
        return None, None
    legs = len(count["anchors"]) - 1
    by_leg = {c["leg"]: c for c in comp}
    forms = [by_leg[k]["pattern"] if k in by_leg else None for k in range(1, legs + 1)]
    children = [by_leg[k] for k in range(1, legs + 1)] if len(by_leg) == legs else None
    return forms, children
