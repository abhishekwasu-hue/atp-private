"""Prompt 8 (Part CH): the book's channel / trendline engine - Gorman & Kennedy, "Visual Guide to Elliott Wave Trading".

Source: notes_VisualGuideEW_IMPLEMENTATION.md 2.1 (I-G2), 2.2 (D-R3, D-G1), 3.1 (Z-G4), 3.3 (T-T1, T-G3), 4.4, 6 / 6.1
(S3, S11, S13). Nothing from other schools.

* CH0 coordinates: x = bar index of the closed bars, y = the pivot's extreme price; arithmetic price scale (the book gives
  no scale rule: OPEN_QUESTIONS Q30). Lines are drawn ONLY through the count's own wave pivots.
* Only the forms the book gives a construction for get lines: impulse (CH1-CH3), diagonal (CH4), zigzag (CH5, CH7),
  triangle (CH6). Every other form (flat, double / triple three, multiple zigzags, X waves) gets none (CH9).
* Every event is GUIDE evidence or an existing book setup trigger (S3, S11, S13 in ew_setups) - never a discard. Closed
  bars only; a line event reads bars after the pivot it needs, so a replay at an earlier cutoff is unchanged.
* The book's unquantified words are Policy parameters (OPEN_QUESTIONS Q30-Q35): steep_wave3_ratio ("very steep"),
  channel_well_beyond ("well beyond"), decisive_close ("decisive"), channel_near ("near" / "touch" / "collapse").
"""
from __future__ import annotations

from typing import Sequence

import ew_channels as ch
from ew_types import Policy, beyond

MOTIVE = ("impulse", "extended_1", "extended_3", "extended_5", "truncated")
DIAGONAL = ("leading", "ending")
NO_LINE_NOTE = "no book channel for this form"
SOURCE = "VG 4.4"
_EPS = 1e-12


def _anchor(name: str, p: tuple) -> dict:
    return {"wave": name, "bar": int(p[0]), "price": float(p[1])}


def _line(name: str, kind: str, ln: dict, anchors: list, last: int, close: float, style: str) -> dict:
    v = ch.value_at(ln, last)
    return {"name": name, "kind": kind, "style": style, "line": ln, "anchors": anchors,
            "value_last": round(v, 2), "distance": round(close - v, 2)}


def _width(a: dict, b: dict, x: float) -> float:
    return abs(ch.value_at(a, x) - ch.value_at(b, x))


def _first_close_beyond(ln: dict, bars: Sequence[dict], start: int, side: int, margin: float = 0.0) -> int | None:
    """First closed bar >= start whose close lies beyond ln on `side` by more than `margin` (price units)."""
    for i in range(max(0, start), len(bars)):
        if side * (bars[i]["close"] - ch.value_at(ln, i)) > margin:
            return i
    return None


def _role_reversal(ln: dict, bars: Sequence[dict], broke: int, side: int, width: float, policy: Policy,
                   line_name: str) -> dict | None:
    """CH8: after a collapse through a channel line (closed break at `broke` on `side`), the line is tagged support /
    resistance; the first later bar whose extreme reaches it back from the broken side is a touch. A collapse needs a
    move away from the line by more than channel_near x the channel's width first."""
    away = policy.channel_near * width
    fell = None
    for i in range(broke, len(bars)):
        ext = bars[i]["low"] if side < 0 else bars[i]["high"]
        if fell is None:
            if side * (ext - ch.value_at(ln, i)) > away:
                fell = i
            continue
        reach = bars[i]["high"] if side < 0 else bars[i]["low"]
        if -side * (reach - ch.value_at(ln, i)) >= 0:
            role = "resistance" if side < 0 else "support"
            return {"event": f"{role} touch", "bar": i, "price": round(ch.value_at(ln, i), 2), "line": line_name,
                    "detail": f"old {line_name} broken at bar {broke}, now {role} (role reversal)", "source": SOURCE}
    return None


def _impulse(pts: list, d: int, bars: Sequence[dict], policy: Policy) -> dict:
    last, close = len(bars) - 1, bars[-1]["close"]
    chan = ch.impulse_channel(pts, d, policy)
    lines, events, targets, checks = [], [], [], {"through": chan["through"]}
    base, par, through = chan["base"], chan["parallel"], chan["through"]
    if len(pts) >= 6:
        x5, p5 = pts[5]
        width = _width(base, par, x5)
        excess = d * (p5 - ch.value_at(par, x5))
        if through == "P1" and excess > policy.channel_well_beyond * width:          # CH1 redraw through P3
            par, through = ch.parallel(base, pts[3]), "P3"
            events.append({"event": "parallel redrawn through P3", "bar": x5, "price": p5, "line": "P1 parallel",
                           "detail": f"wave 5 {excess:.2f} beyond the P1 parallel (> {policy.channel_well_beyond:g} x "
                                     f"width {width:.2f})", "source": SOURCE})
            excess = d * (p5 - ch.value_at(par, x5))
        if excess > 0:                                                               # CH2 throw-over
            events.append({"event": "throw-over", "bar": x5, "price": p5, "line": f"{through} parallel",
                           "size": round(excess, 2), "detail": "wave 5 beyond the parallel: completion evidence",
                           "source": SOURCE})
        brk = _first_close_beyond(base, bars, x5 + 1, -d)                            # CH3 base-line break
        if brk is not None:
            events.append({"event": "base-line break", "bar": brk, "price": bars[brk]["close"], "line": "2-4",
                           "detail": "closed bar back beyond the P2-P4 line after wave 5: the impulse ended",
                           "source": SOURCE})
            rr = _role_reversal(base, bars, brk, -d, width, policy, "2-4")          # CH8
            if rr:
                events.append(rr)
    else:
        targets.append({"name": "wave-5 channel target", "price": round(ch.value_at(par, last), 2), "bar": last,
                        "line": f"{through} parallel", "anchors": (("P2", pts[2][1]), ("P4", pts[4][1]),
                                                                    (through, pts[1 if through == "P1" else 3][1]))})
    checks["through"] = through
    lines.append(_line("2-4", "base", base, [_anchor("P2", pts[2]), _anchor("P4", pts[4])], last, close, "solid"))
    lines.append(_line(f"{through} parallel", "parallel", par, [_anchor(through, pts[1 if through == "P1" else 3])],
                       last, close, "dashed"))
    return {"lines": lines, "events": events, "targets": targets, "checks": checks}


def _diagonal(pts: list, d: int, bars: Sequence[dict], policy: Policy) -> dict:
    last, close = len(bars) - 1, bars[-1]["close"]
    l13, l24 = ch.line(pts[1], pts[3]), ch.line(pts[2], pts[4])
    gap = lambda x: d * (ch.value_at(l13, x) - ch.value_at(l24, x))
    converge = gap(pts[4][0]) < gap(pts[1][0])
    L = [abs(pts[k + 1][1] - pts[k][1]) for k in range(len(pts) - 1)]
    lengths = L[2] < L[0] and L[3] < L[1] and (len(L) < 5 or L[4] < L[2])
    checks = {"lines_converge": converge, "lengths_contract": lengths,
              "contracting": "PASS" if converge and lengths else "FAIL", "rule": "D-R3"}
    events: list = []
    targets: list = []
    if len(pts) >= 6:
        x5, p5 = pts[5]
        over = d * (p5 - ch.value_at(l13, x5))
        if over > 0:                                                                 # CH2 / D-G1
            events.append({"event": "throw-over", "bar": x5, "price": p5, "line": "1-3", "size": round(over, 2),
                           "detail": "P5 beyond the 1-3 line: the bigger the throw-over, the more violent the reversal "
                                     "(D-G1)", "source": "VG D-G1"})
        brk = s3_trigger(l24, bars, x5, d, p5, L[4], policy)
        if brk is not None:                                                          # CH4 / S3
            events.append({"event": "S3 trigger", "bar": brk, "price": bars[brk]["close"], "line": "2-4",
                           "detail": "decisive close beyond the 2-4 line (moderate entry style S3)", "source": "VG S3"})
    else:
        targets.append({"name": "wave-5 1-3 line", "price": round(ch.value_at(l13, last), 2), "bar": last, "line": "1-3",
                        "anchors": (("P1", pts[1][1]), ("P3", pts[3][1]))})
    lines = [_line("1-3", "line", l13, [_anchor("P1", pts[1]), _anchor("P3", pts[3])], last, close, "dashed"),
             _line("2-4", "line", l24, [_anchor("P2", pts[2]), _anchor("P4", pts[4])], last, close, "solid")]
    return {"lines": lines, "events": events, "targets": targets, "checks": checks}


def s3_offset(wave5_points: float, policy: Policy) -> float:
    """CH4 / S3, the ONE definition of the "decisive" close beyond a diagonal's 2-4 line (used by this module's S3 event
    and by ew_setups' S3 setup): beyond the line by Policy.trigger_buffer (price units) + Policy.decisive_close x the
    length of wave 5, on a closed bar."""
    return float(policy.trigger_buffer) + float(policy.decisive_close) * abs(wave5_points)


def s3_trigger(l24: dict, bars: Sequence[dict], x5: int, d: int, p5: float, wave5_points: float,
               policy: Policy) -> int | None:
    """CH4 / S3: the first closed bar after P5 that closes beyond the 2-4 line by s3_offset, unless a bar first went
    beyond the diagonal's extreme P5 (the S3 invalidation, read with Policy.break_semantics) - the same state walk as
    ew_setups._scan."""
    s, off = -d, s3_offset(wave5_points, policy)
    for i in range(x5 + 1, len(bars)):
        b = bars[i]
        ext = b["close"] if policy.break_semantics == "CLOSED_BAR" else (b["high"] if d > 0 else b["low"])
        if d * (ext - p5) > _EPS:
            return None
        if s * (b["close"] - (ch.value_at(l24, i) + s * off)) > _EPS:
            return i
    return None


def _zigzag(pts: list, d: int, bars: Sequence[dict], policy: Policy) -> dict:
    last, close = len(bars) - 1, bars[-1]["close"]
    chan = ch.zigzag_channel(pts[0], pts[1], pts[2], d)
    base, par = chan["base"], chan["parallel"]
    events, targets, checks = [], [], {}
    if len(pts) >= 4:
        xc, pc = pts[3]
        width = _width(base, par, xc)
        miss = d * (pc - ch.value_at(par, xc))
        checks["c_vs_parallel"] = ("near" if abs(miss) <= policy.channel_near * width else
                                   "beyond" if miss > 0 else "short")
        after = xc
    else:
        targets.append({"name": "C channel target", "price": round(ch.value_at(par, last), 2), "bar": last,
                        "line": "end-A parallel", "anchors": (("A0", pts[0][1]), ("B", pts[2][1]), ("A", pts[1][1]))})
        after, width = pts[2][0], _width(base, par, last)
    brk = _first_close_beyond(base, bars, after + 1, -d)                             # CH5 / Z-G4, CH7 / S13
    if brk is not None:
        events.append({"event": "opposite-line break", "bar": brk, "price": bars[brk]["close"], "line": "A-B base",
                       "detail": "close beyond the zigzag's base line: completion evidence (Z-G4); the correction-"
                                 "channel break of S13", "source": "VG Z-G4 / S13"})
        rr = _role_reversal(base, bars, brk, -d, width, policy, "A-B base")          # CH8
        if rr:
            events.append(rr)
    lines = [_line("A-B base", "base", base, [_anchor("A0", pts[0]), _anchor("B", pts[2])], last, close, "solid"),
             _line("end-A parallel", "parallel", par, [_anchor("A", pts[1])], last, close, "dashed")]
    return {"lines": lines, "events": events, "targets": targets, "checks": checks}


def _triangle(pts: list, d: int, bars: Sequence[dict], policy: Policy) -> dict:
    last, close = len(bars) - 1, bars[-1]["close"]
    ac, bd = ch.line(pts[1], pts[3]), ch.line(pts[2], pts[4])
    w_start, w_d = _width(ac, bd, pts[1][0]), _width(ac, bd, pts[4][0])
    flat_bd = abs(pts[4][1] - pts[2][1]) <= policy.equal_tolerance * abs(pts[1][1] - pts[0][1])
    kind = "barrier" if flat_bd and w_d < w_start else "contracting" if w_d < w_start else "expanding"
    checks = {"type": kind, "rule": "T-T1"}
    events: list = []
    if len(pts) >= 6:
        xe, pe = pts[5]
        miss = d * (pe - ch.value_at(ac, xe))
        checks["e_vs_ac"] = ("at" if abs(miss) <= policy.channel_near * _width(ac, bd, xe) else
                             "beyond" if miss > 0 else "short")                       # T-G3, info
        brk = _first_close_beyond(bd, bars, xe + 1, -d)
        if brk is not None:                                                          # CH6 / S11
            events.append({"event": "B-D break", "bar": brk, "price": bars[brk]["close"], "line": "B-D",
                           "detail": "break of the B-D line after E (S11)", "source": "VG S11"})
    lines = [_line("A-C", "line", ac, [_anchor("A", pts[1]), _anchor("C", pts[3])], last, close, "dashed"),
             _line("B-D", "line", bd, [_anchor("B", pts[2]), _anchor("D", pts[4])], last, close, "solid")]
    return {"lines": lines, "events": events, "targets": [], "checks": checks}


def book_lines(pattern: str, d: int, pts: Sequence[tuple], bars: Sequence[dict], policy: Policy) -> dict:
    """The book's lines of one count: pts = [(bar index, price)] of its anchors (P0 first), d = direction of its first
    leg, bars = the closed bars (dicts with high / low / close) the indices refer to. Returns {"form", "lines",
    "events", "targets", "checks", "note"}; "note" = NO_LINE_NOTE for a form without a book construction (CH9) or
    the reason no line could be drawn yet."""
    out = {"form": pattern, "lines": [], "events": [], "targets": [], "checks": {}, "note": None}
    pts = [(int(x), float(p)) for x, p in pts]
    base = str(pattern)
    if base in MOTIVE:
        need, build = 5, _impulse
    elif base in DIAGONAL:
        need, build = 5, _diagonal
    elif base == "zigzag":
        need, build = 3, _zigzag
    elif base.startswith("triangle") or base.endswith("triangle"):
        need, build = 5, _triangle
    else:
        out["note"] = NO_LINE_NOTE
        return out
    if len(pts) < need or not bars or any(x < 0 or x >= len(bars) for x, _ in pts):
        out["note"] = f"lines need {need} pivots of the {base}"
        return out
    out.update(build(pts, int(d), bars, policy))
    return out


def relabel_change(old: dict | None, new: dict | None) -> dict:
    """CH10: the line change a relabel causes - every line of the old count removed, the new count's lines built."""
    names = lambda r: [ln["name"] for ln in (r or {}).get("lines", [])]
    return {"removed": names(old), "removed_form": (old or {}).get("form"), "built": names(new),
            "built_form": (new or {}).get("form")}


def channel_levels(report: dict, pattern: str) -> list[dict]:
    """CH-OUT: channel targets as levels for the M5 target clusters (one more independent anchor set each)."""
    return [{"name": t["name"], "price": t["price"], "anchors": tuple(t["anchors"]), "base": None, "count": pattern,
             "source": "channel"} for t in report.get("targets", [])]


def marathi_table(report: dict) -> list[str]:
    """CH-OUT: the line table in Marathi (numbers first, tables only)."""
    if report.get("note"):
        return [f"| रेषा | — | {report['form']}: पुस्तकात या रचनेसाठी channel नाही ({report['note']}) |"]
    rows = ["| रेषा | anchors (wave, bar, किंमत) | शेवटच्या bar ला किंमत | close पासून अंतर |", "|---|---|---|---|"]
    for ln in report["lines"]:
        a = ", ".join(f"{x['wave']} ({x['bar']}, {x['price']:,.2f})" for x in ln["anchors"])
        rows.append(f"| {ln['name']} | {a} | {ln['value_last']:,.2f} | {ln['distance']:+,.2f} |")
    if report["events"]:
        rows += ["", "| घटना | bar | किंमत | रेषा |", "|---|---|---|---|"]
        rows += [f"| {e['event']} | {e['bar']} | {e['price']:,.2f} | {e['line']} |" for e in report["events"]]
    for t in report["targets"]:
        rows.append(f"| लक्ष्य: {t['name']} | {t['bar']} | {t['price']:,.2f} | {t['line']} |")
    return rows


def marathi_section(lines: dict | None) -> list[str]:
    """CH-OUT: the line tables of the engine's counts (primary, alternate, the prior motive of the reference check) as
    one Marathi report section; nothing when no count has lines or a note."""
    out: list[str] = []
    names = (("primary", "Primary"), ("alternate", "Alternate"), ("prior", "मागील motive"))
    for key, title in names:
        rep = (lines or {}).get(key)
        if key == "prior":
            rep = (rep or {}).get("report")
        if not rep:
            continue
        out += ["", f"### {title}: {rep.get('form')}"] + marathi_table(rep)
    return (["", "## Channels / trendlines (पुस्तक, फक्त wave pivots)"] + out) if out else []
