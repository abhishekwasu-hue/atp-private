"""M5 Fibonacci engine: retracements, multiples, dividers, depth of correction, triangle thrust, clusters, bar counts.

Source: notes_VisualGuideEW_IMPLEMENTATION.md sections 3.3 and 4 (Visual Guide to Elliott Wave Trading, App. A).
Every function is pure and returns plain dicts. A level dict is

    {"name", "role", "ratio", "price", "formula", "anchors", "base", "source"}

- `role`     RETRACEMENT | MULTIPLE | BEYOND_END | DIVIDER | THRUST
- `anchors`  ((label, price), ...): every price the level depends on. Two levels with the same anchor prices are the
             same measurement for the cluster finder (never counted twice).
- `base`     the base length the ratio multiplies (used by the fit tolerance, a fraction of the base).
- optional `condition` (e.g. "wave 3 extended") when a level only applies under an extension hypothesis.

Ratios come only from the per-wave sets in ew_types.RATIOS (no global list). There is deliberately NO wave-5 level built
on wave-3 length (review defect H3): wave 5 is measured from net(w1..w3) or from wave 1 only.
Book page numbers are given where the existing plugin already cites them; otherwise "VG App. A" (no invented pages).
"""
from __future__ import annotations

from typing import Iterable, Sequence

from ew_types import RATIOS, net, project

SRC_IMPULSE = "VG p.262"
SRC_NET = "VG p.272"
SRC_ZIGZAG = "VG p.273"
SRC_FLAT = "VG p.274"
SRC_TRIANGLE = "VG p.270"
SRC_APPX = "VG App. A"

Level = dict


def level(name: str, role: str, ratio: float | None, price: float, formula: str, anchors: Sequence[tuple[str, float]],
          base: float | None, source: str, condition: str | None = None) -> Level:
    """Build one level dict (the shared shape of every M5 output)."""
    out = {"name": name, "role": role, "ratio": ratio, "price": float(price), "formula": formula,
           "anchors": tuple((str(k), float(v)) for k, v in anchors), "base": None if base is None else float(base),
           "source": source}
    if condition:
        out["condition"] = condition
    return out


def _labels(prices: Sequence[float], *idx: int) -> list[tuple[str, float]]:
    return [(f"P{i}", prices[i]) for i in idx]


# ---- retracements (section 4.1) ----------------------------------------------------------------------------

def retracements(prices: Sequence[float], d: int, ext5_wave2: tuple[float, float] | None = None) -> list[Level]:
    """Retracement levels of an impulse P0..Pn (direction d of wave 1).

    wave 2 of wave 1 (from P1, RATIOS["retrace_w2"], focus .618); wave 4 of wave 3 (from P3, RATIOS["retrace_w4"],
    focus .382, .236 acceptable); the whole impulse .382 (from P5, shallow case). `ext5_wave2` = (start, end) of wave 2
    inside an extended wave 5: after that extension the reversal targets this area (returned as two AREA levels).
    """
    out: list[Level] = []
    n = len(prices)
    if n >= 2:
        w1 = net(prices, 0, 1)
        for r in RATIOS["retrace_w2"]:
            out.append(level(f"w2 = {r} x w1", "RETRACEMENT", r, project(prices[1], -d, r, w1), "P1 - d*r*len(w1)",
                             _labels(prices, 0, 1), w1, SRC_APPX))
    if n >= 4:
        w3 = net(prices, 2, 3)
        for r in RATIOS["retrace_w4"]:
            out.append(level(f"w4 = {r} x w3", "RETRACEMENT", r, project(prices[3], -d, r, w3), "P3 - d*r*len(w3)",
                             _labels(prices, 2, 3), w3, SRC_APPX))
    if n >= 6:
        whole = net(prices, 0, 5)
        out.append(level("impulse .382 retrace", "RETRACEMENT", .382, project(prices[5], -d, .382, whole),
                         "P5 - d*.382*net(0..5)", _labels(prices, 0, 5), whole, SRC_APPX))
        if ext5_wave2 is not None:
            for k, p in zip(("start", "end"), ext5_wave2):
                out.append(level(f"wave 2 of extended 5 ({k})", "RETRACEMENT", None, p, "area of wave 2 of the extension",
                                 [(f"ext5_w2_{k}", p)], None, SRC_APPX, condition="wave 5 extended"))
    return out


# ---- multiples (section 4.3) -------------------------------------------------------------------------------

def wave3_levels(prices: Sequence[float], d: int) -> list[Level]:
    """Wave 3 = 1.618 / 2.618 x len(w1) from P2."""
    if len(prices) < 3:
        return []
    w1 = net(prices, 0, 1)
    return [level(f"w3 = {r} x w1", "MULTIPLE", r, project(prices[2], d, r, w1), "P2 + d*r*len(w1)",
                  _labels(prices, 0, 1, 2), w1, SRC_APPX) for r in RATIOS["w3_of_w1"]]


def wave5_levels(prices: Sequence[float], d: int, extended: int | None = None) -> list[Level]:
    """Wave-5 levels from P4. Never based on wave-3 length (defect H3).

    Always: w5 = .382 / .618 x net(w1..w3) from P4. By extension (None = unknown: all hypotheses, each labelled with
    its `condition`): 5 -> 1.618 x net(w1..w3) from P4; 3 -> w5 = 1.0 / .618 x len(w1) from P4;
    1 -> net(w3..w5) = .618 x len(w1) from P2 (P5 = P2 + d*.618*len(w1)).
    """
    if len(prices) < 5:
        return []
    net13, w1, p4 = net(prices, 0, 3), net(prices, 0, 1), prices[4]
    out = [level(f"w5 = {r} x net(1..3)", "MULTIPLE", r, project(p4, d, r, net13), "P4 + d*r*net(w1..w3)",
                 _labels(prices, 0, 3, 4), net13, SRC_NET) for r in RATIOS["w5_of_net13"]]
    if extended in (None, 5):
        out += [level(f"w5 = {r} x net(1..3)", "MULTIPLE", r, project(p4, d, r, net13), "P4 + d*r*net(w1..w3)",
                      _labels(prices, 0, 3, 4), net13, SRC_NET, condition="wave 5 extended")
                for r in RATIOS["w5_of_net13_extended"]]
    if extended in (None, 3):
        out += [level(f"w5 = {r} x w1", "MULTIPLE", r, project(p4, d, r, w1), "P4 + d*r*len(w1)",
                      _labels(prices, 0, 1, 4), w1, SRC_APPX, condition="wave 3 extended")
                for r in RATIOS["w5_of_w1_w3_extended"]]
    if extended in (None, 1):
        out += [level(f"net(3..5) = {r} x w1", "MULTIPLE", r, project(prices[2], d, r, w1), "P2 + d*r*len(w1)",
                      _labels(prices, 0, 1, 2), w1, SRC_APPX, condition="wave 1 extended")
                for r in RATIOS["net35_of_w1_w1_extended"]]
    return out


def impulse_levels(prices: Sequence[float], d: int, extended: int | None = None) -> list[Level]:
    """All impulse levels available from the anchors so far: retracements, wave 3 and wave 5 multiples."""
    return retracements(prices, d) + wave3_levels(prices, d) + wave5_levels(prices, d, extended)


def zigzag_levels(a0: float, a1: float, b: float, d: int) -> list[Level]:
    """Zigzag C = 1.0 / .618 / 1.618 x len(A) from B, and "C ends .618 x A beyond A's end" (d = direction of A)."""
    la = abs(a1 - a0)
    anchors = [("A0", a0), ("A1", a1), ("B", b)]
    out = [level(f"C = {r} x A", "MULTIPLE", r, project(b, d, r, la), "B + d*r*len(A)", anchors, la, SRC_ZIGZAG)
           for r in RATIOS["zigzag_c_of_a"]]
    out += [level(f"C = {r} x A beyond A end", "BEYOND_END", r, project(a1, d, r, la), "A_end + d*r*len(A)",
                  [("A0", a0), ("A1", a1)], la, SRC_ZIGZAG) for r in RATIOS["beyond_end"]]
    return out


def double_zigzag_levels(w0: float, w1: float, x: float, d: int) -> list[Level]:
    """Double zigzag Y = 1.0 / .618 / 1.618 x len(W) from X, and ".618 W beyond W's end"."""
    lw = abs(w1 - w0)
    out = [level(f"Y = {r} x W", "MULTIPLE", r, project(x, d, r, lw), "X + d*r*len(W)",
                 [("W0", w0), ("W1", w1), ("X", x)], lw, SRC_APPX) for r in RATIOS["dzz_y_of_w"]]
    out += [level(f"Y = {r} x W beyond W end", "BEYOND_END", r, project(w1, d, r, lw), "W_end + d*r*len(W)",
                  [("W0", w0), ("W1", w1)], lw, SRC_APPX) for r in RATIOS["beyond_end"]]
    return out


def triple_zigzag_levels(w0: float, w1: float, x1: float, y1: float, x2: float, d: int) -> list[Level]:
    """Triple zigzag Z from X2: W = Y = Z (Z = len(W), Z = len(Y)) or Z = .618 x len(Y)."""
    lw, ly = abs(w1 - w0), abs(y1 - x1)
    return [level("Z = W", "MULTIPLE", 1.0, project(x2, d, 1.0, lw), "X2 + d*len(W)",
                  [("W0", w0), ("W1", w1), ("X2", x2)], lw, SRC_APPX),
            level("Z = Y", "MULTIPLE", 1.0, project(x2, d, 1.0, ly), "X2 + d*len(Y)",
                  [("X1", x1), ("Y1", y1), ("X2", x2)], ly, SRC_APPX),
            level("Z = .618 x Y", "MULTIPLE", .618, project(x2, d, .618, ly), "X2 + d*.618*len(Y)",
                  [("X1", x1), ("Y1", y1), ("X2", x2)], ly, SRC_APPX)]


def regular_flat_levels(a0: float, a1: float, b: float | None, d: int) -> list[Level]:
    """Regular flat A ~ B ~ C: B = 1.0 x A from A's end (opposite d); C = 1.0 x A from B."""
    la = abs(a1 - a0)
    out = [level("B = A", "MULTIPLE", 1.0, project(a1, -d, 1.0, la), "A_end - d*len(A)", [("A0", a0), ("A1", a1)],
                 la, SRC_FLAT)]
    if b is not None:
        out.append(level("C = A", "MULTIPLE", 1.0, project(b, d, 1.0, la), "B + d*len(A)",
                         [("A0", a0), ("A1", a1), ("B", b)], la, SRC_FLAT))
    return out


def expanded_flat_levels(a0: float, a1: float, b: float | None, d: int) -> list[Level]:
    """Expanded flat: B = 1.236 / 1.382 x A from A's end (opposite d); C = 1.618 x A from B; C ends .618 A beyond A."""
    la = abs(a1 - a0)
    out = [level(f"B = {r} x A", "MULTIPLE", r, project(a1, -d, r, la), "A_end - d*r*len(A)",
                 [("A0", a0), ("A1", a1)], la, SRC_FLAT) for r in RATIOS["flat_b_of_a"]]
    if b is not None:
        out += [level(f"C = {r} x A", "MULTIPLE", r, project(b, d, r, la), "B + d*r*len(A)",
                      [("A0", a0), ("A1", a1), ("B", b)], la, SRC_FLAT) for r in RATIOS["flat_c_of_a"]]
    out += [level(f"C = {r} x A beyond A end", "BEYOND_END", r, project(a1, d, r, la), "A_end + d*r*len(A)",
                  [("A0", a0), ("A1", a1)], la, SRC_FLAT) for r in RATIOS["beyond_end"]]
    return out


def triangle_leg_levels(points: Sequence[float], kind: str = "contracting") -> list[Level]:
    """Next triangle leg from the last point: len(next) = r x len(previous alternate leg).

    points = [start of A, end of A, end of B, ...] (at least 3). Contracting uses .618, expanding 1.618
    (RATIOS["triangle_leg"]). The next leg runs opposite to the last leg.
    """
    if len(points) < 3:
        return []
    r = RATIOS["triangle_leg"][0 if kind != "expanding" else 1]
    alt = abs(points[-2] - points[-3])
    last_dir = 1 if points[-1] > points[-2] else -1
    k = len(points) - 1
    return [level(f"leg {k + 1} = {r} x leg {k - 1}", "MULTIPLE", r,
                  project(points[-1], -last_dir, r, alt), "last + d_next*r*len(alternate leg)",
                  [(f"T{i}", p) for i, p in enumerate(points[-3:], start=k - 2)], alt, SRC_TRIANGLE,
                  condition=f"{kind} triangle")]


# ---- dividers (section 4.5) --------------------------------------------------------------------------------

def dividers(p0: float, p3: float, p4: float, d: int) -> list[Level]:
    """Golden-section dividers: the start (P3) or end (P4) of wave 4 sits at .618 / .382 / .5 of 0->5.

    For each anchor and r in RATIOS["divider"]: P5 = P0 + d*abs(anchor - P0)/r. Both orientations are emitted.
    """
    out = []
    for lab, anchor in (("P3", p3), ("P4", p4)):
        part = abs(anchor - p0)
        for r in RATIOS["divider"]:
            out.append(level(f"{lab} at {r} of 0->5", "DIVIDER", r, p0 + d * part / r, f"P0 + d*|{lab}-P0|/r",
                             [("P0", p0), (lab, anchor)], part / r, SRC_APPX))
    return out


# ---- depth of correction (section 4.6) ---------------------------------------------------------------------

def depth_of_correction(iv_start: float, iv_end: float) -> dict:
    """Target zone of a correction: the span of the previous lower-degree wave 4, focus at its end."""
    return {"low": min(iv_start, iv_end), "high": max(iv_start, iv_end), "focus": float(iv_end),
            "formula": "[lower-degree wave-4 start, end], focus at end", "source": SRC_APPX}


def in_zone(price: float, zone: dict) -> bool:
    """True when price lies inside a depth-of-correction zone (inclusive)."""
    return zone["low"] <= price <= zone["high"]


# ---- triangle thrust (section 3.3) -------------------------------------------------------------------------

def _line_at(p: tuple[float, float], q: tuple[float, float], x: float) -> float:
    (x1, y1), (x2, y2) = p, q
    if x2 == x1:
        raise ValueError("A line needs two different bar indices")
    return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def thrust_from_width(e: float, width: float, d_next: int) -> float:
    """thrust_min = P_E + d_next * width."""
    return e + d_next * width


def triangle_thrust(points: Sequence[tuple[int, float]], d_next: int, kind: str = "contracting") -> Level:
    """Minimum thrust after a triangle.

    points = [(idx, price)] for the start of A, then the ends of A, B, C, D, E (6 points). The A-C line runs through the
    ends of A and C, the B-D line through the ends of B and D. Width = vertical gap between the lines at the start of
    A (contracting / barrier / running) or at the end of E (expanding). If E is itself a triangle, pass the larger
    triangle's points. d_next = direction of the next-higher-degree trend.
    """
    if len(points) != 6:
        raise ValueError("triangle_thrust needs start of A and the ends of A..E")
    s, a, b, c, dd, e = points
    x = e[0] if kind == "expanding" else s[0]
    width = abs(_line_at(b, dd, x) - _line_at(a, c, x))
    price = thrust_from_width(e[1], width, d_next)
    lv = level("triangle thrust", "THRUST", None, price, "E + d_next*width", [("S", s[1]), ("A", a[1]), ("B", b[1]),
               ("C", c[1]), ("D", dd[1]), ("E", e[1])], width, SRC_TRIANGLE, condition=f"{kind} triangle")
    lv["width"] = width
    lv["measured_at"] = "end of E" if kind == "expanding" else "start of A"
    return lv


def contains_as_e(outer: Sequence[tuple[int, float]], inner: Sequence[tuple[int, float]]) -> bool:
    """True when `inner` (a triangle's 6 points) is the E leg of `outer`: it starts at outer's D end and ends at
    outer's E end (same bar and price)."""
    return (len(outer) == 6 and len(inner) == 6 and tuple(inner[0]) == tuple(outer[4])
            and tuple(inner[-1]) == tuple(outer[5]))


def triangle_thrust_for(points: Sequence[tuple[int, float]], d_next: int, kind: str = "contracting",
                        larger: Sequence[tuple[int, float]] | None = None, larger_kind: str | None = None) -> Level:
    """Book (spec 3.3): "if wave E is itself a triangle, still measure the larger triangle". When `points` is the E leg
    of `larger` (contains_as_e), the thrust is measured on the larger triangle (its own kind); otherwise on `points`."""
    if larger is not None and contains_as_e(larger, points):
        lv = triangle_thrust(larger, d_next, larger_kind or kind)
        lv["nested_e"] = True
        lv["measured_on"] = "larger triangle (E is itself a triangle)"
        return lv
    lv = triangle_thrust(points, d_next, kind)
    lv["nested_e"] = False
    lv["measured_on"] = "this triangle"
    return lv


def zone_midpoint(a: float, b: float) -> float:
    """Midpoint of a two-level target zone (book K2: see the private key file K2)."""
    return (a + b) / 2.0


# ---- clusters (section 4.7) --------------------------------------------------------------------------------

def _measurement(lv: Level) -> frozenset:
    return frozenset(round(p, 10) for _, p in lv.get("anchors", ()))


def clusters(levels: Iterable[Level], tolerance: float | None) -> list[dict]:
    """Price clusters: 2+ levels from INDEPENDENT anchor sets whose prices lie within `tolerance` (price units).

    Two levels with the same anchor prices are one measurement (e.g. .382 and .618 of the same net, or the same
    formula reached by a primary and an alternate count): only the one nearest the cluster centre counts. Levels
    from primary and alternate counts may cluster when their anchors differ. tolerance None -> [] (policy unset).
    Output: [{"low", "high", "mid", "members": [level names], "levels": [...], "count"}], strongest first.
    """
    if tolerance is None:
        return []
    items = sorted((lv for lv in levels if lv.get("price") is not None), key=lambda lv: lv["price"])
    found: list[dict] = []
    for i, first in enumerate(items):
        window = [lv for lv in items[i:] if lv["price"] - first["price"] <= tolerance]
        centre = sum(lv["price"] for lv in window) / len(window)
        chosen: dict[frozenset, Level] = {}
        for lv in window:
            key = _measurement(lv)
            if key not in chosen or abs(lv["price"] - centre) < abs(chosen[key]["price"] - centre):
                chosen[key] = lv
        if len(chosen) < 2:
            continue
        members = sorted(chosen.values(), key=lambda lv: lv["price"])
        ids = {id(lv) for lv in members}
        if any(ids <= c["_ids"] for c in found):
            continue
        found = [c for c in found if not c["_ids"] <= ids]
        found.append({"low": members[0]["price"], "high": members[-1]["price"],
                      "mid": (members[0]["price"] + members[-1]["price"]) / 2.0,
                      "members": [lv["name"] for lv in members], "levels": members, "count": len(members),
                      "_ids": ids})
    for c in found:
        c.pop("_ids")
    return sorted(found, key=lambda c: (-c["count"], c["high"] - c["low"]))


# ---- bar counts (section 4.8, informational only) ----------------------------------------------------------

def bar_count(bars_w1_w3: int | None, p4_idx: int | None = None, diagonal_bars: int | None = None) -> list[dict]:
    """Informational bar-count projections (never a trigger): wave-5 bars = .382 / .5 / .618 x bars(w1..w3) counted
    from P4, and an ending-diagonal reversal lasting 1/3 to 1/2 of the diagonal's bars."""
    out = []
    if bars_w1_w3 is not None and bars_w1_w3 > 0:
        for r in RATIOS["bars_w5_of_w13"]:
            bars = r * bars_w1_w3
            out.append({"name": f"w5 bars = {r} x bars(1..3)", "role": "BAR_COUNT", "ratio": r, "bars": bars,
                        "idx": None if p4_idx is None else p4_idx + bars, "informational": True, "source": SRC_APPX})
    if diagonal_bars is not None and diagonal_bars > 0:
        for r, lab in ((1 / 3, "1/3"), (.5, "1/2")):
            out.append({"name": f"diagonal reversal = {lab} x diagonal bars", "role": "BAR_COUNT", "ratio": r,
                        "bars": r * diagonal_bars, "idx": None, "informational": True, "source": SRC_APPX})
    return out
