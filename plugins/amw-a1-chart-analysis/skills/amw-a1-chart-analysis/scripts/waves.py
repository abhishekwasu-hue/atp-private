"""Validate explicit, chronological wave hypotheses. Prices are directionalized."""
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite


# VG p.272 Figure A.21: typical net retracement of A by B in zigzags, by the form of B.
B_BANDS = {"zigzag":(.50,.79),"triangle":(.38,.50),"running_triangle":(.10,.40),
           "flat":(.38,.79),"combination":(.38,.50)}


def b_form(name):
    name = str(name)
    if name.startswith("running") and name.endswith("triangle"):
        return "running_triangle"
    if name.endswith("triangle"):
        return "triangle"
    if "flat" in name:
        return "flat"
    if name in ("double_three","triple_three"):
        return "combination"
    return "zigzag" if name.endswith("zigzag") else None


class Result(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


@dataclass(frozen=True)
class Count:
    pattern: str
    rules: dict[str, Result]
    b_retracement: float | None = None
    # Book guidelines ("usually", "almost always"): MET / DEVIATES / NOT_YET / UNKNOWN.
    # They never fail a count; mandatory rules live in `rules` (VG Appendix A).
    guidelines: dict[str, str] = field(default_factory=dict)

    @property
    def status(self):
        for value in (Result.FAIL, Result.PENDING, Result.INSUFFICIENT_DATA):
            if value in self.rules.values():
                return value
        return Result.PASS


def validate(pattern, prices, *, subdivisions=None, complete=False, position=None,
             times=None, flat_min=.90, equal_tolerance=.02, extension_ratio=1.618,
             children=None, forms=None):
    """Compatibility wrapper over the M3 rule validator (ew_rules.evaluate).

    Subdivisions and subwave forms are verified lower-degree evidence, supplied by the caller.
    forms: optional subwave pattern names in order (e.g. ["zigzag","flat","impulse"] for A,B,C)."""
    from ew_rules import evaluate
    from ew_types import Policy
    if not 0<flat_min<=1 or not 0<=equal_tolerance<1 or extension_ratio<=1:
        raise ValueError("Invalid wave policy")
    policy = Policy(flat_min=flat_min, equal_tolerance=equal_tolerance,
                    extension_ratio_fallback=extension_ratio)
    out = evaluate(pattern, prices, times=times, complete=complete, subdivisions=subdivisions,
                   position=position, forms=forms, children=children, policy=policy)
    rules = {LEGACY_NAMES.get(k, k): (Result(v) if v in Result._value2member_map_ else Result.PASS) for k, v in out["rules"].items()}
    guidelines = {k: GUIDE_WORDS.get(v, v) for k, v in out["guides"].items()
                  if v in GUIDE_WORDS or v == "NOT_YET"}
    return Count(out["subtype"] or pattern, rules, out["b_retracement"], guidelines)


# M3 rule names -> names the A1 report and tests already use.
LEGACY_NAMES = {"diagonal_geometry": "wedge_geometry", "triangle_boundaries": "boundary_geometry"}
GUIDE_WORDS = {"PASS": "MET", "WARN": "DEVIATES", "INSUFFICIENT_DATA": "UNKNOWN"}
