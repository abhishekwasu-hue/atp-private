"""Prompt 6 K1 / K2 / L1: the full engine's report - readings, matrix, weights, scenarios, verification, in tables.

`analyze(bars, data)` runs the readings and the cross-check (ew_readings), the reading matrix of the leader's latest
correction leg (ew_matrix), the scenarios of that correction (ew_live), then SELF-VERIFICATION before any output:
  * ratios recomputed from the stored pivots (each leg length > 0, B / A where there is a B);
  * anchors against the candles: each anchor price is the high or low of the bar at its time (the wick check);
  * every closed bar after the last anchor scanned for a crossed invalidation or confirmation;
  * every rule re-run on the final labels (the same status as the ranking's);
  * the origin check (N5) and the notation check (one label per anchor, no label reused at two degrees).
A failed check downgrades the count to UNVERIFIED (K2); the verification table is part of the output.
`marathi_tables(report)` renders it as Marathi tables (no long prose), with what the data does not show.
"""
from __future__ import annotations

from types import SimpleNamespace

from ew_live import scenarios
from ew_matrix import span_readings
from ew_pivots import multi_degree
from ew_readings import reading_policies
from ew_readings import run as run_readings
from ew_rules import validate_count
from ew_types import FAIL, Policy

CORRECTIVE_LEGS = {"impulse": (1, 3), "extended_1": (1, 3), "extended_3": (1, 3), "extended_5": (1, 3),
                   "truncated": (1, 3), "leading": (1, 3), "ending": (1, 3), "zigzag": (1,), "flat": (1,),
                   "double_zigzag": (1,), "double_three": (1,), "triple_zigzag": (1, 3), "triple_three": (1, 3)}
POSITION = {("impulse", 1): "2", ("impulse", 3): "4", ("zigzag", 1): "ZZ_B", ("flat", 1): "FLAT_B",
            ("double_zigzag", 1): "X_DZ", ("double_three", 1): "X_DT"}


def _rows(bars) -> list:
    return [b if isinstance(b, SimpleNamespace) else SimpleNamespace(**b) for b in bars]


def verify(count: dict | None, bars, policy: Policy, origin: dict) -> list[dict]:
    """K1: the verification table (check, result, detail)."""
    if not count:
        return [{"check": "count", "result": "NONE", "detail": "no count passes the rules"}]
    rows = _rows(bars)
    by_t = {r.t: r for r in rows}
    anchors = count["anchors"]
    out = []
    legs = [abs(b[1] - a[1]) for a, b in zip(anchors, anchors[1:])]
    out.append({"check": "ratios recomputed", "result": "PASS" if all(x > 0 for x in legs) else "FAIL",
                "detail": ("B/A " + str(round(legs[1] / legs[0], 3))) if len(legs) > 1 and legs[0] else "-"})
    bad = []
    for k, (t, price, _known) in enumerate(anchors):
        bar = by_t.get(t)
        if bar is None or not (abs(float(bar.high) - price) < 1e-6 or abs(float(bar.low) - price) < 1e-6):
            bad.append(k)
    out.append({"check": "anchors on candle wicks", "result": "PASS" if not bad else "FAIL",
                "detail": "all anchors" if not bad else f"anchor(s) {bad} not at a high / low"})
    inv = (count.get("invalidation") or {}).get("price")
    conf = (count.get("confirmation") or {}).get("price")
    after = [r for r in rows if r.t > anchors[-1][0]]
    d = 1 if anchors[-1][1] > anchors[-2][1] else -1                     # the last leg's direction
    crossed = []
    if inv is not None and any((float(r.close) - inv) * -d > 0 for r in after):
        crossed.append("invalidation")
    if conf is not None and any((float(r.close) - conf) * d > 0 for r in after):
        crossed.append("confirmation")
    out.append({"check": "bars after the last anchor", "result": "CROSSED" if "invalidation" in crossed else "PASS",
                "detail": ", ".join(crossed) or f"{len(after)} bars, nothing crossed"})
    again = validate_count(count, policy, complete=bool(count.get("complete")))
    same = (again["status"] == FAIL) == (count.get("status") == FAIL)
    out.append({"check": "rules re-run on the final labels", "result": "PASS" if same else "FAIL",
                "detail": again["status"]})
    out.append({"check": "origin", "result": "PASS" if origin.get("status") == "VERIFIED" else "UNVERIFIED",
                "detail": origin.get("ask") or f"{origin.get('bars_from_edge')} bars from the first visible bar"})
    times = [a[0] for a in anchors]
    out.append({"check": "notation", "result": "PASS" if len(set(times)) == len(times) else "FAIL",
                "detail": "one label per anchor, one degree"})
    return out


def analyze(bars, data: dict | None = None, *, cutoff: int | None = None) -> dict:
    data = data or {}
    policy = Policy.from_data(data)
    rows = _rows(bars)
    rows = [r for r in rows if cutoff is None or r.t <= cutoff]
    last = float(rows[-1].close) if rows else None
    rd = run_readings(rows, policy, cutoff=cutoff, last_price=last)
    leader = rd["primary"]
    matrix, scen = None, None
    if leader:
        legs = CORRECTIVE_LEGS.get(leader["pattern"], ())
        k = max((x for x in legs if x + 1 < len(leader["anchors"])), default=None)
        width = next((int(x.split()[0][1:]) for x in [rd["pooled"][0]["readings"][0]] if x), None) if rd["pooled"] else None
        if k is not None and width:
            pol = next(p for w, m, p in reading_policies(policy) if w == width and m)
            swings = multi_degree(rows, pol, cutoff=cutoff)["middle"]
            t0, t1 = leader["anchors"][k][0], leader["anchors"][k + 1][0]
            idx = {p.t: n for n, p in enumerate(swings)}
            if t0 in idx and t1 in idx and idx[t1] - idx[t0] >= 3:
                prior = (leader["anchors"][k - 1][1], leader["anchors"][k][1])
                position = POSITION.get((leader["pattern"] if leader["pattern"] in ("zigzag", "flat", "double_zigzag",
                                                                                     "double_three") else "impulse", k), "4")
                bar_of = {r.t: n for n, r in enumerate(rows)}
                prior_idx = (bar_of.get(leader["anchors"][k - 1][0]), bar_of.get(t0))
                prior_idx = prior_idx if None not in prior_idx else None
                matrix = span_readings(swings, idx[t0], idx[t1], position, policy, prior=prior, prior_idx=prior_idx)
                matrix["position"], matrix["span_prices"] = position, (swings[idx[t0]].price, swings[idx[t1]].price)
                # The rule level by position: wave 2 never beyond the start of wave 1 (I-R1), wave 4 never into wave-1
                # territory (I-R3), zigzag B never beyond the start of A (Z-R2); a flat's B or an X has none of its own.
                a = leader["anchors"]
                matrix["levels"]["rule_level"] = {"2": a[0][1], "4": a[1][1], "ZZ_B": a[0][1]}.get(position)
                if position in ("2", "4"):                          # R: a correction inside a motive wave
                    live = None
                    if prior_idx:                                    # T10: the correction so far, to the last bar
                        import ew_time as T
                        live = T.forming(prior[0], prior[1], float(rows[-1].close), prior_idx[0], prior_idx[1],
                                         len(rows) - 1, policy)
                    matrix["time_live"] = live
                    scen = scenarios(prior[0], prior[1], {"passing": matrix["readings"]}, time=live, policy=policy)
    table = verify(leader, rows, policy, rd["origin"])
    verified = all(r["result"] in ("PASS",) for r in table if r["check"] != "bars after the last anchor") and \
        not any(r["result"] == "CROSSED" for r in table)
    return {"readings": rd, "matrix": matrix, "scenarios": scen, "verification": table,
            "status": "VERIFIED" if verified else "UNVERIFIED", "primary": leader, "alternate": rd["alternate"],
            "last": last}


def _px(x) -> str:
    return "-" if x is None else f"{float(x):,.0f}"


def marathi_tables(rep: dict) -> str:
    """L1: Marathi tables only."""
    rd = rep["readings"]
    out = ["## Readings (वाचने)", "| वाचन | Primary | दिशा |", "|---|---|---|"]
    for r in rd["readings"]:
        p = r["primary"]
        out.append(f"| w{r['width']}{'' if r['merge_equal'] else ' (unmerged)'} | {p['pattern'] if p else '-'} | "
                   f"{'वर' if p and p.get('direction', 0) > 0 else 'खाली' if p else '-'} |")
    out.append(f"\nएकमत: **{ {'AGREED': 'सर्व वाचने सहमत', 'AMBIGUOUS': 'वाचने वेगळी (AMBIGUOUS)'}.get(rd['agreement'], rd['agreement']) }**")
    out += ["", "## Primary / alternates (वजन %)", "| क्रम | Pattern | वजन % | वाचने | कारण |", "|---|---|---|---|---|"]
    for n, e in enumerate(rd["pooled"][:4], 1):
        c = e["count"]
        out.append(f"| {n} | {c['pattern']} {' · '.join(_px(a[1]) for a in c['anchors'])} | {e['weight']} | "
                   f"{len(e['readings'])} | {c.get('why_text', '-')} |")
    m = rep.get("matrix")
    if m:
        out += ["", f"## Reading matrix (correction, position {m['position']})",
                "| Form | Legs | निकाल | वजन % | Character | PR | TR | वेळ-स्वभाव |", "|---|---|---|---|---|---|---|---|"]
        for r in m["readings"][:6]:
            t = r.get("time") or {}
            out.append(f"| {r['form']} | {r['parts']} | {r['result']} | {r['weight']} | {r['character']} | "
                       f"{t.get('pr', r['depth'])} | {t.get('tr', '-')} | {t.get('character', '-')} |")
        rejected = [r for r in m["rows"] if r["result"] == "FAIL"]
        ids = sorted({i.split(' ')[0] for r in rejected for i in r["failed_ids"]})
        out.append(f"\nनाकारलेली रूपे: {len(rejected)} (नियम: {', '.join(ids) or '-'})")
        lv = m.get("levels") or {}
        out.append(f"\nनियम पातळी {_px(lv.get('rule_level'))} · पूर्ण-correction रद्द {_px(lv.get('void_beyond'))} पलीकडे · "
                   f"पुष्टी {', '.join(_px(x) for x in lv.get('confirm_beyond', []))} पलीकडे")
    if rep.get("scenarios"):
        out += ["", "## Scenarios (दोन्ही स्वभाव)", "| स्वभाव | वजन % | पुष्टी | रद्द |", "|---|---|---|---|"]
        for s in rep["scenarios"]:
            out.append(f"| {s['character']} | {s['weight']} | {s['confirms']} | {s['void']} |")
    out += ["", "## Verification (स्व-तपासणी)", "| तपासणी | निकाल | तपशील |", "|---|---|---|"]
    for r in rep["verification"]:
        out.append(f"| {r['check']} | {r['result']} | {r['detail']} |")
    out += ["", f"स्थिती: **{rep['status']}** · शेवटचा भाव {_px(rep.get('last'))}",
            "", "**डेटा काय दाखवत नाही:** लहान degree चे आतील swings न दिसल्यास ते UNVERIFIED; उद्याची दिशा नाही; "
            "SL / lots / exits तुमच्या settings मधून."]
    return "\n".join(out)
