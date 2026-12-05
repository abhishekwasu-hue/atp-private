"""Prompt 6 N4: relative likelihood of the counts that pass every RULE.

Rules only discard (ew_rules); guides only rank. Each rule-passing count gets:
  * raw     - its weighted guide balance: sum(w * (+1 PASS, -1 WARN)) / sum(w) over the evaluated guides, mapped to
              (0, 1] as (1 + balance) / 2 (+ a small floor so a count with no evaluated guide still has a share), then
              multiplied by Policy.at_limit_factor for every rule met only within the tolerance band (EQUAL-AT-LIMIT, N2);
  * weight  - its share in % of the raw values of all rule-passing counts over the same span (same first and last
              anchor); a span with one count gives it 100 %;
  * why     - the guides that raised it (PASS) and lowered it (WARN) with their weights, and the at-limit rule IDs.
Guide weights start from Policy.effective_guide_weights() (the owner's guide_weights, else the book's emphasis words). The calibration store records each resolved count
(pattern, position, the guides it met, whether the market confirmed it) and, once Policy.min_calibration_cases are
resolved for a pattern / position, reports the measured hit-rate; it re-weights guides only (a guide whose met cases
confirm more often than the average weighs more, bounded), never a rule.
"""
from __future__ import annotations

import json
from pathlib import Path

from ew_types import PASS, WARN, Policy

FLOOR = 0.05                        # the share floor of a rule-passing count with no evaluated guide
CALIBRATION_BOUNDS = (0.5, 2.0)     # how far calibration may move one guide's weight


def _guide_statuses(count: dict) -> dict[str, str]:
    out = {}
    for name, value in (count.get("guides") or {}).items():
        status = value.get("status") if isinstance(value, dict) else value
        if status in (PASS, WARN):
            out[name] = status
    return out


def _w(weights: dict, name: str) -> float:
    """A guide's weight; a composed leg's guide ("leg2.b_band") weighs as the guide itself."""
    return float(weights.get(name, weights.get(str(name).split(".")[-1], 1.0)))


def raw_weight(count: dict, policy: Policy, weights: dict | None = None) -> tuple[float, dict]:
    weights = weights if weights is not None else policy.effective_guide_weights()
    statuses = _guide_statuses(count)
    total = sum(_w(weights, n) for n in statuses)
    balance = sum(_w(weights, n) * (1 if s == PASS else -1) for n, s in statuses.items()) / total if total else 0.0
    raw = FLOOR + (1 - FLOOR) * (1 + balance) / 2 if total else FLOOR
    at_limit = list(count.get("at_limit") or [])
    raw *= policy.at_limit_factor ** len(at_limit)
    # Prompt 9 E3 (EWP-M4): "wave 3 shortest" SPLIT between points and percent - kept, flagged, weight reduced.
    split = list(count.get("split") or [])
    raw *= policy.split_penalty ** len(split)
    # Prompt 7 T5: an OVERBALANCED correction inside the count (wave 4 beyond wave 2 in bars AND points) argues that the
    # larger trend the count assumes may be changing: its weight is cut (the alternates' shares rise); never a discard.
    overbalanced = bool((count.get("time") or {}).get("overbalanced"))
    if overbalanced:
        raw *= policy.overbalance_factor
    # Owner G0 round 1 (prompt 6 H4): a flat with B < flat_min x A weighs less (the B % goes into the why text).
    short_b = None
    fb = (count.get("guides") or {}).get("flat_b_min")
    if "flat" in str(count.get("pattern")) and isinstance(fb, dict) and fb.get("status") == WARN:
        short_b = round(100.0 * float(fb.get("retracement") or 0), 1)
        raw *= policy.flat_short_b_factor
    why = {"raised": sorted((n, _w(weights, n)) for n, s in statuses.items() if s == PASS),
           "lowered": sorted((n, _w(weights, n)) for n, s in statuses.items() if s == WARN),
           "at_limit": at_limit, "overbalanced": overbalanced, "split": split, "short_b": short_b,
           # OUT-1: the numbers of the prompt-9 guides (F-item + EWP id in the guide name), shown in the why text.
           "nums": {n: v["num"] for n, v in (count.get("guides") or {}).items()
                    if isinstance(v, dict) and v.get("num") and n in statuses}}
    return raw, why


def span(count: dict) -> tuple:
    a = count.get("anchors") or []
    return (a[0][0], a[-1][0]) if a else ()


def why_text(why: dict) -> str:
    parts = []
    nums = why.get("nums") or {}
    name = lambda n: f"{n} ({nums[n]})" if n in nums else n
    if why["raised"]:
        parts.append("+ " + ", ".join(name(n) for n, _ in why["raised"]))
    if why["lowered"]:
        parts.append("- " + ", ".join(name(n) for n, _ in why["lowered"]))
    if why.get("split"):
        parts.append("split: " + ", ".join(why["split"]))
    if why["at_limit"]:
        parts.append("at limit: " + ", ".join(why["at_limit"]))
    if why.get("overbalanced"):
        parts.append("overbalanced in time and price")
    if why.get("short_b") is not None:
        parts.append(f"flat B {why['short_b']:g}% of A")
    return "; ".join(parts) or "no guide evaluated"


def assign(counts: list[dict], policy: Policy, weights: dict | None = None, group=None) -> list[dict]:
    """Sets count["weight_raw"], count["weight"] (% within its span, or within `group(count)`), count["why"] (in place)."""
    groups: dict[tuple, list[dict]] = {}
    for c in counts:
        c["weight_raw"], c["why"] = raw_weight(c, policy, weights)
        c["why_text"] = why_text(c["why"])
        groups.setdefault((group or span)(c), []).append(c)
    for members in groups.values():
        total = sum(c["weight_raw"] for c in members)
        for c in members:
            c["weight"] = round(100.0 * c["weight_raw"] / total, 1) if total else 0.0
    return counts


class Calibration:
    """The store of resolved counts (JSON lines). `record` appends; `report` and `weights` read."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.rows: list[dict] = []
        if self.path and self.path.exists():
            self.rows = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def record(self, count: dict, confirmed: bool, *, resolved_t=None) -> dict | None:
        """Append one resolved count. `resolved_t`: the closed bar at which the market resolved it; a count already in
        the store (same pattern, position and anchors) is not recorded twice (a re-run over the same bars adds nothing)."""
        key = [count.get("pattern"), count.get("position"),
               [[a[0], round(float(a[1]), 6)] for a in count.get("anchors") or []]]
        if count.get("anchors") and any(r.get("key") == key for r in self.rows):
            return None
        row = {"pattern": count.get("pattern"), "position": count.get("position"), "confirmed": bool(confirmed),
               "guides_met": sorted(n for n, s in _guide_statuses(count).items() if s == PASS)}
        if count.get("anchors"):
            row["key"] = key
        if resolved_t is not None:
            row["resolved_t"] = resolved_t
        self.rows.append(row)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
        return row

    def _known(self, upto) -> list[dict]:
        """The rows resolved at or before the closed bar `upto` (all rows when None): a replay at an earlier cutoff
        never reads a resolution recorded later (no look-ahead)."""
        if upto is None:
            return self.rows
        return [r for r in self.rows if r.get("resolved_t") is None or r["resolved_t"] <= upto]

    def report(self, policy: Policy, *, upto=None) -> list[dict]:
        """The measured hit-rate per pattern / position once at least Policy.min_calibration_cases are resolved."""
        cells: dict[tuple, list[bool]] = {}
        for r in self._known(upto):
            cells.setdefault((r["pattern"], r["position"]), []).append(r["confirmed"])
        out = []
        for (pattern, position), hits in sorted(cells.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
            row = {"pattern": pattern, "position": position, "cases": len(hits)}
            row["hit_rate"] = round(sum(hits) / len(hits), 3) if len(hits) >= policy.min_calibration_cases else None
            out.append(row)
        return out

    def weights(self, policy: Policy, *, upto=None) -> dict:
        """Guide weights re-weighted by the measured hit-rate of the counts that met each guide (rules untouched)."""
        base = policy.effective_guide_weights()
        rows = self._known(upto)
        if len(rows) < policy.min_calibration_cases:
            return base
        overall = sum(r["confirmed"] for r in rows) / len(rows)
        names = {n for r in rows for n in r["guides_met"]}
        for name in names:
            met = [r["confirmed"] for r in rows if name in r["guides_met"]]
            if len(met) < policy.min_calibration_cases or overall <= 0:
                continue
            factor = min(max((sum(met) / len(met)) / overall, CALIBRATION_BOUNDS[0]), CALIBRATION_BOUNDS[1])
            base[name] = round(float(base.get(name, 1.0)) * factor, 4)
        return base
