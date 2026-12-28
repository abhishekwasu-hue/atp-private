"""TG-GRADE (owner order 14) T1 / T3: pivot identity across timeframes, parent / child state, the plan's fields and
states, the stop never beyond the rule level, the projection formulas, the zone construction check. Synthetic bars."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ew_grade as G  # noqa: E402
import ew_grade_plan as GP  # noqa: E402
from ew_types import Policy  # noqa: E402

H, M15 = 3600, 900


def bar(t, o, h, lo, c):
    return {"t": t, "open": o, "high": h, "low": lo, "close": c}


def series(points, step, t0=1_000_000):
    """Bars along straight legs between `points` (prices), one bar per step, each bar's high / low the leg's path."""
    out, t = [], t0
    for a, b in zip(points, points[1:]):
        n = 6
        for k in range(n):
            p0, p1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
            t += step
            out.append(bar(t, p0, max(p0, p1), min(p0, p1), p1))
    return out


def test_a_pivot_is_the_same_bar_on_every_chart():
    h = [bar(H * (k + 1), 100, 100 + k, 90, 95) for k in range(4)]
    m = []
    for k in range(4):
        for j in range(4):
            hi = 100 + k if j == 2 else 99 + k * .5
            m.append(bar(H * k + M15 * (j + 1), 95, hi, 90, 95))
    piv = G.Pivots({"1H": h, "15m": m})
    pid = piv.add("1H", H * 3, 102.0, "high")
    assert piv.on(pid, "15m") == {"t": H * 2 + M15 * 3, "price": 102.0, "own": False}
    assert piv.on(pid, "1H")["t"] == H * 3
    small = piv.add("15m", H * 2 + M15 * 3, 102.0, "high")
    assert piv.on(small, "1H")["t"] == H * 3                     # the larger bar that holds it


def test_a_pivot_whose_price_another_chart_lacks_takes_that_charts_own_extreme():
    h = [bar(H, 100, 110, 90, 95), bar(2 * H, 95, 100, 90, 95)]
    m = [bar(M15 * (j + 1), 95, 105 + j, 90, 95) for j in range(8)]
    piv = G.Pivots({"1H": h, "15m": m})
    on = piv.on(piv.add("1H", H, 110.0, "high"), "15m")
    assert on == {"t": M15 * 4, "price": 108.0, "own": True}       # the hour's 110 is not on these 15m bars


def _tree(states):
    """A chart -> move -> 4 -> (w) (x) (y) tree with pivots p1.. on one timeframe."""
    piv = G.Pivots({"15m": series([100, 140, 120, 200, 170, 185, 160, 175], M15)})
    prices = [100, 140, 120, 200, 170, 185, 160]
    ids = [piv.add("15m", 1_000_000 + M15 * max(1, 6 * k), p, "high" if k % 2 else "low") for k, p in enumerate(prices)]
    root = G._node(0, "chart", None, None, None, "15m")
    move = G._node(0, "move", "impulse", ids[0], ids[6], "15m")
    for name, end in zip("1234", ids[1:4] + [ids[6]]):
        move["children"].append(G._node(0, name, None, None, end, "15m"))
    G._chain(move)
    four = move["children"][-1]
    four["pattern"] = "zigzag"
    for name, end in zip("abc", ids[4:7]):
        four["children"].append(G._node(1, name, None, None, end, "15m"))
    G._chain(four)
    root["children"].append(move)
    tree = {"root": root, "order": ["15m"], "top_tf": "15m", "parent_tf": "15m", "plan_tf": "15m", "trigger_tf": "5m"}
    G.number(root)
    return tree, piv


def test_a_parent_stays_forming_while_its_last_leg_is_unconfirmed():
    tree, piv = _tree(None)
    rows = piv.rows_of["15m"]
    G.confirm(tree, piv, {"15m": rows[:-6]})                    # price has not gone back beyond b's end
    four = tree["root"]["children"][0]["children"][-1]
    assert four["state"] == "forming" and tree["root"]["children"][0]["state"] == "forming"
    labels = G.labels_on(tree, piv, "15m")
    assert [x["label"] for x in labels if x["degree"] == 0][-1] == "4?"


def test_the_tree_line_names_every_forming_degree():
    tree, piv = _tree(None)
    G.confirm(tree, piv, {"15m": piv.rows_of["15m"][:-6]})
    line = G.tree_line(tree)
    assert line.startswith("15m: 4? of a impulse") or "4? of" in line
    assert "(c)? of 4" in line


def test_the_family_a_leg_must_have_at_its_position():
    assert G.family("impulse", "3") == "motive" and G.family("impulse", "4") == "corrective"
    assert G.family("zigzag", "b") == "corrective" and G.family("zigzag", "c") == "motive"
    assert G.family("flat", "a") == "corrective" and G.family("flat", "c") == "motive"
    assert G.family("double_three", "w") == "simple" and G.family("double_three", "x") == "corrective"
    assert G.family("double_zigzag", "y") == "zigzag" and G.family("triangle", "d") == "corrective"
    assert G.allows("simple")("zigzag") and not G.allows("simple")("double_three")


def test_settings_not_given_are_flagged_provisional():
    s = G.settings_used({"grade_settings": {"typical_move_points": "100-200", "horizon_sessions": 2}}, Policy())
    assert s["typical_move_points"] == {"value": 200.0, "provisional": False, "used_in": s["typical_move_points"]["used_in"],
                                        "given": True}
    assert s["horizon_sessions"]["value"] == 2 and not s["horizon_sessions"]["provisional"]
    assert s["sl_buffer_points"]["provisional"] and s["commitment_timeframe"]["value"] == "15m"
    assert s["spread_width"]["value"] is None and not s["spread_width"]["provisional"]


def test_projections_follow_the_book_and_never_end_wave_5_short_of_3():
    tree, piv = _tree(None)
    got = {x["formula"]: x for x in GP.projections(tree, piv, 160.0, 170.0)}
    assert got["5 = 1"]["price"] == 200.0 and got["5 = 1"]["truncated"]          # 160 + 40 = 200: not beyond 3's end
    assert got["5 = .618 x (1 to 3)"]["price"] == round(160 + .618 * 100, 2)
    assert got["5 = 1.618 x (1 to 3)"]["points_from_entry"] == round(abs(160 + 161.8 - 170), 2)


def test_the_completion_zone_clusters_independent_measurements():
    tree, piv = _tree(None)
    members, info = GP.completion_members(tree, piv, piv.rows_of)
    kinds = {m["kind"] for m in members}
    assert "retracement" in kinds and any(k.startswith("c_vs_a") for k in kinds)
    assert all(m["formula"] and m["anchors"] for m in members)
    zones = GP.zones_of_completion(members, info, Policy())
    assert all(len(set(z["kinds"])) >= 2 for z in zones)


def test_the_option_block_sells_the_first_strike_beyond_the_stop():
    s = G.settings_used({"grade_settings": {"spread_width": 100}}, Policy())
    got = GP.option_block({"side": "long", "sl": {"price": 25133.2}}, s, "NIFTY")
    assert got["structure"] == "bull put spread" and got["sold_strike"] == 25100 and got["bought_strike"] == 25000
    assert got["strike_step_provisional"] and got["credit"] == "chain not given"
    short = GP.option_block({"side": "short", "sl": {"price": 25200.0}}, s, "NIFTY")
    assert short["structure"] == "bear call spread" and short["sold_strike"] == 25250


def test_the_horizon_verdict_names_why_a_plan_is_context():
    s = G.settings_used({"grade_settings": {"typical_move_points": 200, "horizon_sessions": 3}}, Policy())
    daily = [bar(k, 100, 200, 100, 150) for k in range(10)]
    far = GP.horizon_verdict({"t1": {"points_from_entry": 760.0}}, s, daily)
    assert far["verdict"] == "context, not a trade" and "typical move" in far["reason"]
    near = GP.horizon_verdict({"t1": {"points_from_entry": 150.0}}, s, daily)
    assert near["verdict"] == "trade"


def test_zone_rows_keep_one_fresh_zone_a_side_no_taller_than_its_base():
    rows = series([100, 100.5, 100, 130, 125, 126, 95, 96, 94, 110], M15)
    got = GP.zone_rows(rows, Policy(), None, 110.0, None)
    assert len([z for z in got if z["side"] > 0]) <= 1 and len([z for z in got if z["side"] < 0]) <= 1
    assert all(z["height"] <= z["base_height"] + 1e-9 for z in got)


def _plan(rows, invalid=None):
    tree, piv = _tree(None)
    piv.rows_of["15m"] = rows
    ctx = {"policy": Policy(), "rows_of": {"15m": rows}, "live_of": {"15m": rows}}
    read = {"15m": {"invalidation": invalid}}
    return GP.plan_of_record(tree, piv, ctx, read, G.settings_used({}, Policy()), "NIFTY")


def test_every_plan_field_is_there_and_the_trigger_follows_each_closed_bar():
    rows = series([100, 140, 120, 200, 170, 185, 160], M15)          # the area reached, no commitment candle yet
    plan = _plan(rows)
    for k in ("side", "state", "trigger", "entry", "sl", "t1", "horizon_verdict", "option", "missing"):
        assert k in plan
    assert plan["side"] == "long" and plan["state"] == "ARMED"
    assert plan["trigger"]["price"] == round(rows[-1]["high"], 2) and plan["sl"]["price"] == round(rows[-1]["low"], 2)
    if True:
        more = rows + [bar(rows[-1]["t"] + M15, rows[-1]["close"], rows[-1]["high"] - .5, rows[-1]["low"] - .5,
                           rows[-1]["close"] - .2)]
        again = _plan(more)
        assert again["trigger"]["price"] == round(more[-1]["high"], 2)     # updated on the newest closed bar


def test_the_stop_never_lies_beyond_the_rule_level():
    rows = series([100, 140, 120, 200, 170, 185, 160, 175], M15)
    plan = _plan(rows, invalid=165.0)
    assert plan["state"] == "VOID"


def test_a_commitment_candle_makes_the_plan_ready_then_in_trade():
    rows = series([100, 140, 120, 200, 170, 185, 160, 175], M15)
    plan = _plan(rows)
    assert plan["state"] == "IN TRADE" and plan["entry"]["rule"] == "the next bar's open"



def _form_tree(wave_prices, pattern, leg_prices, labels):
    """chart -> move (waves at wave_prices) whose last wave is a forming correction of `pattern` with legs."""
    allp = list(wave_prices) + list(leg_prices)
    rows = series(allp + [allp[-1]], M15)
    piv = G.Pivots({"15m": rows})
    ids = [piv.add("15m", 1_000_000 + M15 * max(1, 6 * k), p, "high" if k % 2 else "low") for k, p in enumerate(allp)]
    root = G._node(0, "chart", None, None, None, "15m")
    move = G._node(0, "move", "impulse", ids[0], ids[-1], "15m")
    names = "12345"
    nw = len(wave_prices) - 1
    for i in range(nw):
        move["children"].append(G._node(0, names[i], None, None, ids[i + 1], "15m"))
    corr = G._node(0, names[nw], pattern, None, ids[-1], "15m")
    move["children"].append(corr)
    G._chain(move)
    for name, pid in zip(labels, ids[nw + 1:]):
        corr["children"].append(G._node(1, name, None, None, pid, "15m"))
    G._chain(corr)
    root["children"].append(move)
    G.number(root)
    tree = {"root": root, "order": ["15m"], "top_tf": "15m", "parent_tf": "15m", "plan_tf": "15m", "trigger_tf": "5m"}
    ctx = {"policy": Policy(), "rows_of": {"15m": rows}, "live_of": {"15m": rows}}
    return GP.plan_of_record(tree, piv, ctx, {"15m": {}}, G.settings_used({}, Policy()), "NIFTY")


def test_t3_each_forming_correction_form_gives_a_complete_plan():
    cases = {
        "flat 4th": ([100, 140, 120, 200], "flat", [175, 199, 165], "abc"),
        "triangle 4th": ([100, 140, 120, 200], "triangle", [170, 192, 176, 188, 180], "abcde"),
        "zigzag 2nd": ([100, 140], "zigzag", [120, 130, 112], "abc"),
        "double three 4th": ([100, 140, 120, 200], "double_three", [178, 190, 168], "wxy"),
    }
    for name, (waves, pattern, legs, labels) in cases.items():
        plan = _form_tree(waves, pattern, legs, labels)
        assert plan["side"] == "long", name
        assert plan["area"], (name, plan["missing"])
        for k in ("trigger", "entry", "sl", "t1", "horizon_verdict", "state", "option"):
            assert plan.get(k), (name, k)


def test_every_forming_wave_of_the_chain_keeps_its_label_at_the_shared_pivot():
    """Owner 27 Dec ("Not satisfactory"): 4? and c? of 4 end at the same latest extreme; both are drawn, and the count
    line's every forming name is on the chart. A confirmed lower wave at a shared pivot still gives way to the higher."""
    tree, piv = _tree(None)
    G.confirm(tree, piv, {"15m": piv.rows_of["15m"][:-6]})
    labels = G.labels_on(tree, piv, "15m")
    last = max(x["t"] for x in labels)
    assert sorted(x["label"] for x in labels if x["t"] == last) == ["(c)?", "4?"]
    drawn = {x["label"] for x in labels}
    for part in G.tree_line(tree).split(" · "):
        assert part.split(": ", 1)[-1].split(" of ", 1)[0] in drawn
    four = tree["root"]["children"][0]["children"][-1]
    for n in [four] + four["children"]:
        n["state"] = "confirmed"
    tree["root"]["children"][0]["state"] = "confirmed"
    labels = G.labels_on(tree, piv, "15m")
    assert [x["label"] for x in labels if x["t"] == last] == ["4"]
