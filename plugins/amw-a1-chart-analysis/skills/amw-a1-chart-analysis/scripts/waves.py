"""Validate explicit, chronological wave hypotheses. Prices are directionalized."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite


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

    @property
    def status(self):
        for value in (Result.FAIL, Result.PENDING, Result.INSUFFICIENT_DATA):
            if value in self.rules.values():
                return value
        return Result.PASS


def validate(pattern, prices, *, subdivisions=None, complete=False, position=None,
             times=None, flat_min=.90, equal_tolerance=.02, extension_ratio=1.618,
             children=None):
    """Subdivisions are verified lower-degree evidence, supplied by the caller."""
    if not 0<flat_min<=1 or not 0<=equal_tolerance<1 or extension_ratio<=1:
        raise ValueError("Invalid wave policy")
    rules = {"completion": Result.PASS if complete else Result.PENDING}

    def check(name, condition):
        rules[name] = (Result.INSUFFICIENT_DATA if condition is None else
                       Result.PASS if condition else Result.FAIL)

    n = len(prices)
    diagonal = pattern in {"leading", "ending"}
    triangle = pattern.startswith("triangle")
    composite = pattern in {"double_zigzag", "triple_zigzag", "double_three", "triple_three"}
    allowed = {"impulse", "extended_1", "extended_3", "extended_5", "truncated",
               "leading", "ending", "zigzag", "flat", "triangle", "triangle_running",
               "double_zigzag", "triple_zigzag", "double_three", "triple_three"}
    if pattern not in allowed:
        raise ValueError(f"Unknown pattern: {pattern}")
    expected = 4 if pattern in {"zigzag", "flat"} else 6
    if composite:
        expected = 6 if pattern.startswith("triple") else 4
    if not all(isfinite(v) for v in prices) or n > expected:
        raise ValueError("Invalid wave anchors")
    if n < expected:
        check("anchor_count", False if complete else None)
    if times is not None:
        check("chronology", len(times) == n and all(a < b for a, b in zip(times, times[1:])))
    if n < 2:
        return Count(pattern, rules)
    side = 1 if prices[1] > prices[0] else -1
    p = [side * (v - prices[0]) for v in prices]
    check("alternating_legs", all((-1)**i * (b-a) > 0 for i, (a,b) in enumerate(zip(p,p[1:]))))
    if composite:
        if children is None:
            check("component_evidence", None)
        else:
            components = children[::2]
            connectors = children[1::2]
            families = {"zigzag", "regular_flat", "expanded_flat", "running_flat",
                        "contracting_triangle", "expanding_triangle", "barrier_triangle",
                        "running_triangle"}
            check("component_count", len(children) == expected - 1)
            check("connector_families", all(c.pattern in families for c in connectors))
            if pattern.endswith("zigzag"):
                check("all_components_zigzags", all(c.pattern == "zigzag" for c in components))
                check("directional_progress", all(y > x for x,y in zip(p[1::2],p[3::2])))
            else:
                check("component_families", all(c.pattern in families for c in components))
                check("triangle_placement", all(not c.pattern.endswith("triangle") for c in components[:-1]))
                check("zigzag_limit", sum(c.pattern == "zigzag" for c in components) <= 1)
            for i, child in enumerate(children):
                rules[f"component_{i+1}"] = child.status
        return Count(pattern, rules)
    if expected == 4:
        wanted = {(5,3,5)} if pattern == "zigzag" else {(3,3,5)}
        check("subdivisions", None if subdivisions is None else tuple(subdivisions) in wanted)
        b = (p[1]-p[2])/p[1] if n > 2 and p[1] else None
        if b is not None:
            check("B_retracement", b <= 1 if pattern == "zigzag" else b >= flat_min)
        if pattern == "flat":
            name = "flat_family_subtype_provisional"
            if (n == 4 and b is not None and rules.get("B_retracement") == Result.PASS
                and rules["subdivisions"] == Result.PASS and complete):
                if b > 1:
                    name = "expanded_flat" if p[3] > p[1] else "running_flat" if p[3] < p[1] else name
                elif p[3] >= p[1] * (1-equal_tolerance):
                    name = "regular_flat"
                check("subtype_geometry", name != "flat_family_subtype_provisional")
            pattern = name
        return Count(pattern, rules, b)

    if diagonal:
        positions = {"1","ZIGZAG_A"} if pattern == "leading" else {"5","C"}
        wanted = {(3,3,3,3,3),(5,3,5,3,5)} if pattern == "leading" else {(3,3,3,3,3)}
    elif triangle:
        positions = {"4","B","X","FINAL_Y","FINAL_Z"}
        wanted = {(3,3,3,3,3)}
    else:
        positions = None
        wanted = {(5,3,5,3,5)}
    if positions:
        check("wave_position", None if position is None else position.upper() in positions)
    check("subdivisions", None if subdivisions is None else tuple(subdivisions) in wanted)

    if triangle:
        if n == 6:
            tolerance = p[1] * equal_tolerance
            near, far = (p[3]-p[1],p[5]-p[3]), (p[4]-p[2])
            running = p[2] < 0
            if all(v > tolerance for v in near) and far < -tolerance:
                pattern = "expanding_triangle"
            elif ((all(v < -tolerance for v in near) and abs(far)<=tolerance) or
                  (all(abs(v)<=tolerance for v in near) and far>tolerance)):
                pattern = "barrier_triangle"
            elif all(v < 0 for v in near) and far > 0:
                pattern = "running_triangle" if running else "contracting_triangle"
            check("boundary_geometry", pattern.endswith("_triangle"))
            check("running_B", running if pattern == "running_triangle" else True)
            check("overlap", max(p[2],p[4]) < min(p[1],p[3],p[5]))
        return Count(pattern, rules)

    if n >= 3:
        check("wave_2_origin", p[2] >= 0)
    if n >= 4:
        check("wave_3_progress", p[3] > p[1])
    if n >= 5:
        check("wave_4_territory", p[4] > p[1] if not diagonal else p[2] < p[4] <= p[1])
    if n == 6:
        lengths = (p[1],p[3]-p[2],p[5]-p[4])
        if complete:
            check("wave_3_not_shortest", lengths[1] >= min(lengths[0],lengths[2]))
        if diagonal:
            check("wave_5_progress", p[5] > p[3])
            if times is None or rules["chronology"] == Result.FAIL:
                check("wedge_geometry", None)
            else:
                upper = (p[3]-p[1])/(times[3]-times[1])
                lower = (p[4]-p[2])/(times[4]-times[2])
                gap = p[3] + upper*(times[5]-times[3]) - p[4] - lower*(times[5]-times[4])
                contracting = lower > upper > 0 and lengths[0] > lengths[1] > lengths[2]
                expanding = upper > lower > 0 and lengths[0] < lengths[1] < lengths[2]
                check("wedge_geometry", gap > 0 and (contracting or expanding))
                if rules["wedge_geometry"] == Result.PASS:
                    pattern += "_contracting" if contracting else "_expanding"
        else:
            check("wave_5_progress", p[5] <= p[3] if pattern == "truncated" else p[5] > p[3])
            if pattern.startswith("extended_"):
                index = int(pattern[-1]) // 2
                check("extension_threshold", lengths[index] >= extension_ratio *
                      max(v for i,v in enumerate(lengths) if i != index))
    return Count(pattern, rules)
