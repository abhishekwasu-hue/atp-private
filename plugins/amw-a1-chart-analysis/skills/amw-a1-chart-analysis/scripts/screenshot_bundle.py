"""Produce evidence-constrained annotated views and validated screenshot signals.

One recorded anchor set per count feeds the JSON, the Marathi report and the PNGs.
Screenshot plans always stay at WAIT: a screenshot cannot attest closed-candle
breaks, retests, zone freshness or other timeframes. Execution stays disabled.
"""
from dataclasses import asdict
import json
from pathlib import Path

from advance_plans import C_RATIOS, projections, planned_area, marathi_report
from overlay import price_mapping, render
from review import review
from signals import identifier, to_signal, validate_signals
from waves import validate

INTRADAY_DEFAULT = {"context":"1H/30m","setup":"15m","execution":"5m"}
SWING_DEFAULT = {"context":"Daily/4H","setup":None,"execution":"1H"}
ALIASES = {"DAILY":"1D","D":"1D","WEEKLY":"1W","W":"1W"}
ROLES = {"zigzag":("Start","A","B","C"),"flat":("Start","A","B","C")}
SUBDIVISIONS = {"zigzag":"5–3–5","flat":"3–3–5"}
TRIGGER_RULE = {
    "LONG":"Pullback into the watch area, then a closed {tf} candle above the local lower high, "
           "then a LATER bullish {tf} close on the retest of that same level.",
    "SHORT":"Pullback into the watch area, then a closed {tf} candle below the local higher low, "
            "then a LATER bearish {tf} close on the retest of that same level.",
}
CONFIRMATION_MR = {
    "LONG":"पात्र watch area मध्ये pullback, स्थानिक lower high वर बंद {tf} break आणि नंतर त्याच पातळीवर bullish {tf} retest close.",
    "SHORT":"पात्र watch area मध्ये pullback, स्थानिक higher low खाली बंद {tf} break आणि नंतर त्याच पातळीवर bearish {tf} retest close.",
}


def plan_timeframes(config, category):
    """Defaults: Intraday 1H/30m -> 15m -> 5m; Swing Daily/4H -> 1H. Explicit overrides win."""
    default = INTRADAY_DEFAULT if category=="INTRADAY" else SWING_DEFAULT
    override = config.get(category.lower()+"_timeframes") or {}
    if set(override)-set(default):
        raise ValueError(f"Unknown {category.lower()} timeframe role: {sorted(set(override)-set(default))}")
    merged = {**default,**override}
    if not merged.get("execution"):
        raise ValueError(f"{category.title()} plan requires an execution timeframe")
    return merged


def _normal(name):
    name = name.strip()
    return ALIASES.get(name.upper(),name)


def supplied(name, available):
    return bool(name) and any(_normal(part) in available for part in name.split("/"))


def missing_evidence(tfs, available):
    missing = []
    if not supplied(tfs["context"],available):
        missing.append(f'{tfs["context"]} context')
    if tfs.get("setup") and not supplied(tfs["setup"],available):
        missing.append(f'{tfs["setup"]} setup structure')
    if not supplied(tfs["execution"],available):
        missing.append(f'{tfs["execution"]} execution evidence')
    missing.append(f'Closed {tfs["execution"]} OHLC for the break and the later retest')
    return missing


def anchor_record(label, valid, price, displayed):
    x,y = valid[label]
    estimate = price(y)
    if label in displayed:
        shown = float(displayed[label])
        return {"label":label,"pixel":[x,y],"price":shown,"screenshot_estimate":estimate,
                "price_source":"DISPLAYED_LABEL","estimate_difference":shown-estimate}
    return {"label":label,"pixel":[x,y],"price":estimate,"screenshot_estimate":estimate,
            "price_source":"SCREENSHOT_ESTIMATE"}


def record_count(count_id, hypothesis, pattern, order, valid, price, displayed, invalidation=None):
    """Validate one count from one recorded anchor set. Returns (count, rejection reason)."""
    if pattern not in ROLES:
        raise ValueError("Screenshot counts support zigzag and flat")
    if len(order)!=4 or len(set(order))!=4:
        raise ValueError("A screenshot count needs four distinct ordered anchors")
    unverified = [k for k in order if k not in valid]
    if unverified:
        return None,"Anchor not wick-verified: "+", ".join(unverified)
    xs = [valid[k][0] for k in order]
    if any(a>=b for a,b in zip(xs,xs[1:])):
        raise ValueError("Wave anchors must be in chronological (left-to-right) order")
    anchors = [anchor_record(k,valid,price,displayed) for k in order]
    prices = [a["price"] for a in anchors]
    result = validate(pattern,prices,complete=False,times=xs)
    if invalidation is not None:
        level,basis = float(invalidation),"SUPPLIED"
    elif pattern=="zigzag":
        level,basis = prices[0],"ZIGZAG_ORIGIN (B must not move beyond the origin; rule reference)"
    else:
        level,basis = None,"UNAVAILABLE"
    count = {"count_id":count_id,"hypothesis":hypothesis,"pattern":pattern,
             "status":result.status.value,"rules":{k:v.value for k,v in result.rules.items()},
             "b_retracement":result.b_retracement,"guidelines":dict(result.guidelines),"roles":list(ROLES[pattern]),"anchor_set":anchors,
             "anchors":[(a["pixel"][0],a["price"]) for a in anchors],
             "pixel_anchors":[a["pixel"] for a in anchors],"visual_prices":prices,
             "subdivisions":{"required":SUBDIVISIONS[pattern],"status":"UNVERIFIED"},
             "c_completion":"UNVERIFIED","provisional":True,
             "provisional_reason":(f'{SUBDIVISIONS[pattern]} subdivisions and C completion are not verified on a screenshot'
                                   +("; Running/Expanded Flat subtype needs a completed C" if pattern=="flat" else "")),
             # Only a supplied level freezes the count; the zigzag origin is a rule reference.
             "invalidation":float(invalidation) if invalidation is not None else None,
             "invalidation_price":level,"invalidation_basis":basis,"current_wave":None}
    return count,None


def engine_context(selected, policy=None):
    """Order 1 INT-c: M4-M7 on the recorded screenshot counts (the same anchor sets as the M3 records above).
    M4 guide score (no bars: bar-based guides are INSUFFICIENT_DATA), M6 rank / agreement / post-mortem flags, M5 levels
    of the next leg, M7 setup levels (no bars: states stay ARMED / INSUFFICIENT). Prices are screenshot estimates and
    every count stays provisional; structural context only (no order, size or R:R)."""
    from ew_counts import guide_scores, post_mortem, rank, score_guides
    from ew_engine import count_levels
    from ew_setups import setups
    from ew_types import Policy
    policy = policy or Policy()
    pool = []
    for c in selected:
        a = c["anchors"]
        inv = c.get("invalidation_price")
        count = {"pattern":c["pattern"],"subtype":None,"direction":1 if a[1][1]>a[0][1] else -1,
                 "anchors":[(x,p,x) for x,p in a],"status":c["status"],"rules":dict(c["rules"]),"guides":{},
                 "position":None,"live_limits":[],"warnings":[],"count_id":c["count_id"],"degree":"middle",
                 "invalidation":None if inv is None else
                 {"price":inv,"scope":"USER" if c.get("invalidation") is not None else "WAVE_RULE"}}
        book,_ = guide_scores(count,[],policy)
        m3 = {k:{"MET":"PASS","DEVIATES":"WARN"}.get(v,v) for k,v in (c.get("guidelines") or {}).items()}
        count["guides"] = {**m3,**book}
        count["score"],count["score_detail"] = score_guides(count["guides"])
        count["warnings"] = post_mortem(count)
        pool.append(count)
    ranked = rank(pool,policy=policy)
    primary,alternate = ranked["primary"],ranked["alternate"]
    levels = count_levels(primary)+[dict(lv,alternate=True) for lv in count_levels(alternate)]
    found = setups(primary,policy,alternate=alternate,targets=[l for l in levels if not l.get("alternate")],
                   alternate_targets=[l for l in levels if l.get("alternate")]) if primary else []
    view = lambda c: None if c is None else {k:c.get(k) for k in ("count_id","pattern","status","score",
                                                                   "score_detail","invalidation","warnings")}
    from ew_topdown import reading_view
    return {"primary":view(primary),"alternate":view(alternate),"agreement":ranked["agreement"],
            # AMW-DIAG fix 4: the same reading list shape as the engine report / chart reading (weights, invalidation)
            "reading_list":[reading_view(c,"primary" if c is primary else "alternate" if c is alternate else "listed")
                            for c in ranked["ranked"]],
            "dual_plan":ranked["dual_plan"],"levels":levels,"setups":found,"approximate":True,"provisional":True,
            "execution_eligible":False}


def chart_references(anchors, valid, price, displayed, definitions, wave_roles, timeframe):
    """Visible-chart references with an explicit selection rule. Raw labels are shown only when explained."""
    rows = sorted((a for a in anchors if a["label"] in valid),key=lambda a:a["pixel"][0])
    rules = []
    for side,word in (("high","swing high"),("low","swing low")):
        same = [a for a in rows if a["side"]==side]
        if not same:
            continue
        rules.append((same[-1],f"Latest visible {word} (rightmost wick-verified {side} anchor)"))
        extreme = (min if side=="high" else max)(same,key=lambda a:a["pixel"][1])
        rules.append((extreme,f'{"Highest" if side=="high" else "Lowest"} visible {word} (extreme wick-verified {side} anchor)'))
    output,seen = [],{}
    for anchor,rule in rules:
        label = anchor["label"]
        if label in seen:
            seen[label]["rule"] += "; "+rule
            continue
        record = anchor_record(label,valid,price,displayed)
        if label in definitions:
            name = f'{label}: {definitions[label]["formula"]} (evidence: {definitions[label]["evidence"]})'
        elif label in wave_roles:
            name = wave_roles[label]
        else:
            name = "Visible swing "+anchor["side"]
        row = {"id":f"R{len(output)+1}","name":name,"rule":rule,"side":anchor["side"],"pixel":record["pixel"],
               "price":record["price"],"price_source":record["price_source"],"timeframe":timeframe,
               "use":"Chart reference only: not a trigger, an entry or a Swing level"}
        seen[label] = row
        output.append(row)
    return output


def assess_zones(spec, rgb, price, timeframe, last_price):
    """Visible base + departure is required. Broken zones become potential retest areas."""
    x0,y0,x1,y1 = spec["plot"]
    palette = spec.get("candle_colors",[])
    accepted,rejected = [],[]
    if spec.get("clean_source") is not True:
        return accepted,[{"zone":z,"reason":"Source is not a clean chart"} for z in spec.get("visual_zones",[])]

    def ink(x,y):
        return any(sum((a-b)**2 for a,b in zip(rgb.getpixel((x,y)),color))<=28**2 for color in palette)

    for zone in spec.get("visual_zones",[]):
        left,top,right,bottom = zone["base_pixels"]
        dx,dy = zone["departure_pixel"]
        side = zone["side"]
        if side not in ("Demand","Supply") or not (
            x0<=left<right<dx<=x1 and y0<=top<bottom<=y1 and y0<=dy<=y1
            and (dy<top if side=="Demand" else dy>bottom)
        ):
            raise ValueError("Visual zone requires an in-pane base and directional departure")
        columns = sum(any(ink(x,y) for y in range(top,bottom+1)) for x in range(left,right+1))
        if columns<2:
            rejected.append({"zone":zone,"reason":"Base candles not visible inside the base box"})
            continue
        if not ink(dx,dy):
            rejected.append({"zone":zone,"reason":"Departure candle not visible at the departure pixel"})
            continue
        low,high = price(bottom),price(top)
        proximal,distal = (high,low) if side=="Demand" else (low,high)
        broken = last_price is not None and (last_price<low if side=="Demand" else last_price>high)
        accepted.append({
            "side":side,"timeframe":timeframe,"price_range":[low,high],"proximal":proximal,"distal":distal,
            "status":"POTENTIAL_VISUAL_ONLY","verified":False,
            "state":"BROKEN_BY_LAST_PRICE" if broken else "ACTIVE_POTENTIAL",
            "role":"POTENTIAL_RETEST_AREA" if broken else side,
            "role_reversal":"UNVERIFIED" if broken else None,
            "evidence_quality":"VISUAL: base candles + departure candle ink check; no OHLC, ATR or freshness",
            "base_pixels":zone["base_pixels"],"departure_pixel":zone["departure_pixel"],
            "freshness":None,"width_atr":None,"execution_eligible":False})
    return accepted,rejected


def watch_area(direction, zones):
    """An active same-side zone first; otherwise the opposite broken zone as a potential retest area."""
    side,opposite = ("Demand","Supply") if direction=="LONG" else ("Supply","Demand")
    active = [z for z in zones if z["side"]==side and z["state"]=="ACTIVE_POTENTIAL"]
    retest = [z for z in zones if z["side"]==opposite and z["state"]!="ACTIVE_POTENTIAL"]
    pick = max(active or retest,key=lambda z:z["departure_pixel"][0],default=None)
    if pick is None:
        return None,None
    kind = f"POTENTIAL_{side.upper()}_ZONE" if pick in active else "POTENTIAL_RETEST_AREA"
    return {"range":pick["price_range"],"kind":kind,"timeframe":pick["timeframe"],"approximate":True,
            "source":"VISUAL_ZONE","role_reversal":pick["role_reversal"]},pick


def clearance(direction, area, last_price, zones):
    """Trade clearance needs a planned level/range and a verified opposing zone; else visual distance only."""
    opposite = "Supply" if direction=="LONG" else "Demand"
    if area:
        basis,origin = "WATCH_AREA_EDGE",(max if direction=="LONG" else min)(area["range"])
    elif last_price is not None:
        basis,origin = "LAST_PRICE",last_price
    else:
        return None,{"status":"PENDING","value":None,"reason":"No planned range or readable last price"}
    ahead = [z for z in zones if z["side"]==opposite and z["state"]=="ACTIVE_POTENTIAL"
             and (z["proximal"]>origin if direction=="LONG" else z["proximal"]<origin)]
    if not ahead:
        return None,{"status":"PENDING","value":None,"reason":f"No active opposing {opposite} zone visible"}
    nearest = min(ahead,key=lambda z:abs(z["proximal"]-origin))
    distance = abs(nearest["proximal"]-origin)
    if nearest["verified"] and basis!="LAST_PRICE":
        return None,{"status":"MEASURED","value":distance,"basis":basis,"opposing_level":nearest["proximal"]}
    visual = {"label":"visual distance","from":basis,"from_price":origin,
              "to":f'Potential {opposite} proximal ({nearest["timeframe"]}, visual)',
              "to_price":nearest["proximal"],"points":distance}
    reason = ("Opposing zone is visual-only (no OHLC freshness)" if not nearest["verified"] else
              "Only the last price is available; no planned entry range")
    return visual,{"status":"PENDING","value":None,"reason":reason}


def one_chart_view(config, destination, primary, zones, last_price, plot, xs, last, scale):
    """Prompt 12 X4: the one chart of a screenshot bundle, drawn from the recorded primary count (pixel x is the time
    axis), the verified visual zones and the screenshot's last price (one_chart.render_one_chart)."""
    from one_chart import render_one_chart
    spec = config["screenshot"]
    engine = {}
    if primary:
        inv = primary.get("invalidation_price")
        engine["primary"] = {"pattern":primary["pattern"],"complete":True,
                             "anchors":[(a["pixel"][0],a["price"]) for a in primary["anchor_set"]],
                             **({"invalidation":{"price":inv}} if inv is not None else {})}
    extras = {"instrument":config.get("instrument"),"timeframe":config["timeframes"][0],"last_price":last_price,
              "zones":[{"side":z["side"],"low":z["price_range"][0],"high":z["price_range"][1],
                        "state":"FRESH" if z["state"]=="ACTIVE_POTENTIAL" else "BROKEN_DEAD",
                        "formed":z["base_pixels"][0]} for z in zones],
              "status":{"status":"WAIT"}}
    last_x = (spec.get("last_price_pixel") or [last])[0]
    chart = {"plot":plot,"time_axis":[(x,x) for x in xs],"price_axis":spec["price_axis"],"scale":scale,
             "last_t":max(last,last_x) if last_x is not None else last}
    path = Path(destination)/f'{config["file_prefix"]}_Chart.png'
    record = render_one_chart(config["source"],path,engine,chart,extras)
    record["file"] = path.name
    return record


def bundle(config, destination):
    from PIL import Image

    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    spec = config["screenshot"]
    source = config["source"]
    timeframe = config["timeframes"][0]
    available = {_normal(t) for t in config["timeframes"]}
    inspected = review(source,spec)
    valid = {a["label"]:a["pixel"] for a in inspected["anchors"] if a["status"]=="WICK_PIXEL_MATCH"}
    scale = spec.get("scale","linear")
    x0,y0,x1,y1 = spec["plot"]
    if not all(y0<=y<=y1 for _,y in spec["price_axis"]):
        raise ValueError("Axis outside price pane")
    # price_mapping enforces ascending prices with descending pixel Y.
    pixel,price = price_mapping(spec["price_axis"],scale)
    displayed = spec.get("displayed_prices",{})

    # --- Elliott Wave: one recorded anchor set per count --------------------
    counts = []
    for pattern in ("zigzag","flat"):
        count,_ = record_count(f"P-{pattern}","PRIMARY",pattern,spec["wave_order"],valid,price,displayed,
                               spec.get("invalidation"))
        if count:
            counts.append(count)
    usable = [c for c in counts if c["status"]!="FAIL"]
    primary = (next((c for c in usable if c["pattern"]==spec.get("preferred_pattern")),None)
               or next(iter(usable),None))
    alternates,rejected_alternates = [],[]
    order = spec.get("alternate_wave_order",[])
    if order:
        pattern = spec.get("alternate_pattern","zigzag")
        alt,reason = record_count(f"ALT-{pattern}","ALTERNATE",pattern,order,valid,price,displayed,
                                  spec.get("alternate_invalidation"))
        if alt and primary and alt["pixel_anchors"]==primary["pixel_anchors"]:
            reason = "Shares the primary anchor set; an independent alternate needs its own anchors"
        elif alt and alt["status"]=="FAIL":
            reason = "Mandatory rule FAIL: "+", ".join(k for k,v in alt["rules"].items() if v=="FAIL")
        elif alt and alt["invalidation_price"] is None:
            reason = "No invalidation level supplied for this alternate"
        if reason:
            rejected_alternates.append({"pattern":pattern,"anchors":order,"reason":reason})
        else:
            alternates.append(alt)
    parent = spec.get("parent_context")
    parent_context = ({"label":parent if isinstance(parent,str) else parent["label"],"status":"CONTEXT_ONLY",
                       "note":"Parent-degree context. Not an independent count: no anchors, validation or projections."}
                      if parent else None)
    selected = [c for c in (primary,*alternates) if c]
    wave_projections = []
    for count in selected:
        for level in projections(count,timeframe,approximate=True):
            y = pixel(level["price"])
            wave_projections.append({**level,"hypothesis":count["hypothesis"],"count_id":count["count_id"],
                                     "anchor_labels":[a["label"] for a in count["anchor_set"]],
                                     "price_basis":sorted({a["price_source"] for a in count["anchor_set"]}),
                                     "chart_position":"ON_CHART" if y0<=y<=y1 else "ABOVE_CHART" if y<y0 else "BELOW_CHART"})
    conditional = [l for l in wave_projections if l["count_id"]==(primary or {}).get("count_id")
                   and l["wave_role"]=="C" and l["measurement"]=="COMPLETION" and l["ratio"] in C_RATIOS]

    # --- zones, references, plans --------------------------------------------
    last_price,last_source = None,None
    if spec.get("last_price") is not None:
        last_price,last_source = float(spec["last_price"]),"DISPLAYED_LABEL"
    elif spec.get("last_price_pixel"):
        last_price,last_source = price(spec["last_price_pixel"][1]),"SCREENSHOT_ESTIMATE"
    with Image.open(source) as original:
        rgb = original.convert("RGB")
        size = original.size
    zones,rejected_zones = assess_zones(spec,rgb,price,timeframe,last_price)
    wave_roles = {}
    for count in selected:
        for a,role in zip(count["anchor_set"],count["roles"]):
            wave_roles.setdefault(a["label"],f'{count["hypothesis"].title()} {count["pattern"]} {role}')
    references = chart_references(inspected["anchors"],valid,price,displayed,
                                  spec.get("reference_definitions",{}),wave_roles,timeframe)
    advance = []
    for category in ("INTRADAY","SWING"):
        tfs = plan_timeframes(config,category)
        for direction in ("LONG","SHORT"):
            missing = missing_evidence(tfs,available)
            area,zone = watch_area(direction,zones) if category=="INTRADAY" else (None,None)
            exec_tf = tfs["execution"]
            if category=="INTRADAY":
                if area is None:
                    missing.append(f'Visible {"Demand" if direction=="LONG" else "Supply"} base and departure')
                elif area["kind"]=="POTENTIAL_RETEST_AREA":
                    missing.append("Role reversal of the broken zone (retest + reaction)")
            visual,trade = clearance(direction,area,last_price,zones) if category=="INTRADAY" else (
                None,{"status":"PENDING","value":None,"reason":"Swing evidence unavailable on this chart"})
            missing.append("Trade clearance (planned entry to verified opposing zone)")
            pivot = "local lower high" if direction=="LONG" else "local higher low"
            plan = {"category":category,"direction":direction,"status":"WAIT","lifecycle":"WATCH",
                    "timeframes":tfs,"execution_timeframe":exec_tf,"screenshot_timeframe":timeframe,
                    "watch_area":area,
                    "planned_area":planned_area(
                        {"price_range":area["range"],"timeframe":area["timeframe"]} if area else None,
                        [p for p in wave_projections if category=="INTRADAY" and p["hypothesis"]=="PRIMARY"
                         and p["wave_role"]=="C" and (p["anchors"][1][1]<p["anchors"][0][1])==(direction=="LONG")],
                        direction),
                    "trigger":None,"trigger_rule":TRIGGER_RULE[direction].format(tf=exec_tf),
                    "trigger_status":f"Pending: the {exec_tf} {pivot} is not identifiable from a {timeframe} screenshot",
                    "entry":None,"stop":None,"targets":[],"reward_risk":None,
                    "reference_level":None,"wave_scenario":primary["pattern"] if primary and category=="INTRADAY" else None,
                    "wave_timeframe":timeframe if primary and category=="INTRADAY" else None,
                    "wave_invalidation":None,"zone_invalidation":None,
                    "visual_distance":visual,"trade_clearance":trade,"clearance":None,"opposing_zone":None,
                    "missing":missing,"execution_eligible":False,
                    "confirmation_rule":CONFIRMATION_MR[direction].format(tf=exec_tf)}
            if category=="SWING":
                plan["note"] = f"{timeframe} chart references are not Swing levels; see chart_references."
            advance.append(plan)

    # --- annotated views (drawn only from the records above) ------------------
    points = [(x,price(y)) for x,y in valid.values()]
    last = max((x for x,_ in points),default=x0)
    x_right = spec["view_right"]
    layers = {}
    wave_marks = []
    for count in selected:
        style = "Elliott Wave" if count["hypothesis"]=="PRIMARY" else "Alternate Wave Count"
        path = [(a["pixel"][0],a["price"]) for a in count["anchor_set"]]
        wave_marks.append({"layer":"Elliott Wave","style":style,"points":path,"shape":"line"})
        for a,role in zip(count["anchor_set"],count["roles"]):
            tag = role if count["hypothesis"]=="PRIMARY" else "alt "+role
            wave_marks.append({"layer":"Elliott Wave","style":style,"points":[(a["pixel"][0],a["price"])],
                               "label":tag if role=="Start" else tag+"?","provisional":True})
    chart_projection_items = []
    off_chart = []
    for level in wave_projections:
        if level["wave_role"]!="C" or level["measurement"]!="COMPLETION" or level["ratio"] not in C_RATIOS:
            continue
        if level["hypothesis"]=="ALTERNATE" and level["ratio"]!=1:
            continue
        prefix = "C" if level["hypothesis"]=="PRIMARY" else "Alt C"
        text = f'{prefix} {level["ratio"]:g} ~{level["price"]:,.1f}'
        if level["chart_position"]=="ON_CHART":
            chart_projection_items.append({"layer":"Fibonacci","shape":"line","projected":True,
                "style":"Elliott Wave" if level["hypothesis"]=="PRIMARY" else "Alternate Wave Count",
                "points":[(level["anchors"][2][0],level["price"]),(x_right,level["price"])],"label":text,
                "_key":(level["count_id"],level["ratio"])})
        else:
            off_chart.append((level,text+(" (off-chart, above)" if level["chart_position"]=="ABOVE_CHART" else " (off-chart, below)")))
    fib_marks = list(chart_projection_items)
    for i,(level,text) in enumerate(off_chart):
        edge = y0+40+22*i if level["chart_position"]=="ABOVE_CHART" else y1-12-22*i
        fib_marks.append({"layer":"Fibonacci","points":[(x_right,price(edge))],"label":text,"projected":True,
                          "provisional":True,"_key":(level["count_id"],level["ratio"])})
    if primary:
        b = primary["anchor_set"][2]
        equality = next((l for l in wave_projections if l["count_id"]==primary["count_id"]
                         and l["wave_role"]=="C" and l["ratio"]==1 and l["chart_position"]=="ON_CHART"),None)
        if equality:
            # Conditional C=A path from the recorded B anchor (projection styling).
            fib_marks.append({"layer":"Fibonacci","shape":"line","projected":True,
                              "points":[(b["pixel"][0],b["price"]),(last+max(1,(x_right-last)//2),equality["price"])]})
        fib_marks.append({"layer":"Fibonacci","points":[(b["pixel"][0],b["price"])],
                          "label":f'B retrace ~{primary["b_retracement"]:.0%}'})
    wave_marks.extend({**m,"layer":"Elliott Wave"} for m in chart_projection_items)
    layers["Wave"] = ("Elliott Wave",wave_marks,"Provisional counts | subdivisions unverified")
    layers["Fibonacci"] = ("Fibonacci",fib_marks,"C projections from the recorded anchors | conditional")
    structure = []
    for label in spec.get("structure_labels",[]):
        if label not in valid:
            continue
        side = next(a["side"] for a in inspected["anchors"] if a["label"]==label)
        known = label in spec.get("reference_definitions",{}) or label in wave_roles
        text = (wave_roles.get(label) or label) if known else f"swing {side}"
        structure.append({"layer":"Market Structure","points":[(valid[label][0],price(valid[label][1]))],"label":text})
    for ref in references:
        structure.append({"layer":"Market Structure","shape":"line","projected":True,
                          "points":[(ref["pixel"][0],ref["price"]),(x_right,ref["price"])],
                          "label":f'{ref["id"]} {timeframe} ref ~{ref["price"]:,.1f}'})
    layers["Structure"] = ("Market Structure",structure,f"{timeframe} references only | closed BOS/MSS unverified")
    zone_marks = []
    for z in zones:
        broken = z["state"]!="ACTIVE_POTENTIAL"
        zone_marks.append({"layer":"Demand–Supply","shape":"zone","style":z["side"],
                           "points":[(z["base_pixels"][0],z["price_range"][0]),(x_right,z["price_range"][1])],
                           "label":(f'Potential retest area (broken {z["side"]})' if broken else f'Potential {z["side"]} | visual')})
    layers["Demand_Supply"] = ("Demand–Supply",zone_marks,
                               "Visual areas only | zone confirmation needs OHLC" if zone_marks else
                               "No visible base + departure: zones unavailable")
    for category,caption in (("INTRADAY","Intraday WAIT | {tf} closed break + later retest required"),
                             ("SWING","Swing WAIT | {ctx} context + {tf} execution missing")):
        items = []
        for plan in advance:
            if plan["category"]!=category or not plan["watch_area"]:
                continue
            lo,hi = plan["watch_area"]["range"]
            tag = "Buy" if plan["direction"]=="LONG" else "Sell"
            kind = "retest area" if plan["watch_area"]["kind"]=="POTENTIAL_RETEST_AREA" else "watch area"
            items.append({"layer":"Trade Setup","shape":"zone","style":"Demand" if plan["direction"]=="LONG" else "Supply",
                          "points":[(last,lo),(x_right,hi)],"label":f"{tag} {kind} ~{lo:,.0f}-{hi:,.0f}"})
        tfs = plan_timeframes(config,category)
        layers[category.title()] = ("Trade Setup",items,caption.format(tf=tfs["execution"],ctx=tfs["context"]))
    xs = sorted({x0,x1,x_right,last,*(x for x,_ in points),
                 *(t for _,items,_ in layers.values() for item in items for t,_ in item["points"])})
    plot = [x0,y0,max(x1,x_right),y1]
    files,drawn = {},{}
    debug = bool(config.get("debug_layers",False))
    # Prompt 12 X4.0: ONE chart for the user; the old layer PNGs only behind config "debug_layers".
    one = one_chart_view(config,destination,primary,zones,last_price,plot,xs,last,scale)
    for name,(layer,items,description) in (layers.items() if debug else ()):
        heading = {"layer":layer,"points":[(x0,price(y0+14))],"label":description}
        path = destination / f'{config["file_prefix"]}_{name}.png'
        labels = render(source,path,{"plot":plot,"time_axis":[(x,x) for x in xs],
                                     "price_axis":spec["price_axis"],"scale":scale,"layer":layer,
                                     "items":[heading,*({k:v for k,v in i.items() if k!="_key"} for i in items)],
                                     "omit_crowded_labels":True})
        with Image.open(source) as a,Image.open(path) as b:
            b.load()
            if a.size!=b.size:
                raise ValueError("Export dimensions changed")
        files[name] = path.name
        drawn[name] = labels
    # Cross-check: every C level that the chart shows came from the same recorded anchor set.
    chart_levels = []
    for item in fib_marks:
        if "_key" in item:
            count_id,ratio = item["_key"]
            level = next(l for l in wave_projections if l["count_id"]==count_id and l["ratio"]==ratio
                         and l["wave_role"]=="C" and l["measurement"]=="COMPLETION")
            chart_levels.append({"count_id":count_id,"ratio":ratio,"price":level["price"],
                                 "chart_position":level["chart_position"],"label":item["label"],
                                 "drawn":item["label"] in drawn.get("Fibonacci",[])})

    # --- validated signals ----------------------------------------------------
    signals = []
    for category in ("INTRADAY","SWING"):
        tfs = plan_timeframes(config,category)
        profile = tuple(t for t in (tfs["context"],tfs.get("setup"),tfs["execution"]) if t)
        result = {"instrument":config["instrument"],"exchange":config.get("exchange"),
                  "profile":profile,"as_of":None,"screenshot":True,"primary":primary,
                  "alternate":alternates[0] if alternates else None,"bias":"NEUTRAL"}
        for direction in ("LONG","SHORT"):
            plan = next(p for p in advance if p["category"]==category and p["direction"]==direction)
            signal = to_signal({},result,category)
            signal["signal_id"] = identifier(signal["signal_id"],direction)
            signal["direction"] = direction
            signal["timeframes"] = {"context":[tfs["context"]],"setup":tfs.get("setup"),"execution":tfs["execution"]}
            signal["assessment"] = ("BLOCKED_HTF_CONTEXT" if category=="SWING" else
                                    "CONDITIONAL_WATCH" if plan["watch_area"] else "BLOCKED_NO_SETUP_EVIDENCE")
            signal["reference_quality"] = None
            signal["conditional_plan"] = plan
            signal["blocking_reasons"].append("Closed OHLC, tested zones and execution levels unavailable")
            signals.append(signal)
    output = {"instrument":config["instrument"],"timeframe":timeframe,"image_size":list(size),
              "price_calibration":{"scale":scale,"price_axis":spec["price_axis"],
                                   "rule":"ascending price with descending pixel Y"},
              "coverage":spec["sections"],"anchors":inspected["anchors"],"counts":counts,
              "wave_limitations":spec.get("wave_limitations",{}),"parent_context":parent_context,
              "visual_zones":zones,"rejected_zones":rejected_zones,
              "last_price":{"price":last_price,"source":last_source},
              "conditional_projections":conditional,
              "primary_hypothesis":primary["pattern"] if primary else None,
              "primary_count":primary,"alternate_counts":alternates,"rejected_alternates":rejected_alternates,
              "wave_projections":wave_projections,"chart_levels":chart_levels,"advance_plans":advance,
              "elliott_engine":engine_context(selected),
              "chart_references":references,"views":files if debug else {"Chart":one["file"]},"drawn_labels":drawn,
              "one_chart":{"file":one["file"],"violations":one["violations"],
                           "labels":[lab["text"] for lab in one["labels"]],"panel":one["panel"]["lines"]},
              "execution_enabled":False,
              "signals":validate_signals(signals)}
    (destination / f'{config["file_prefix"]}_Report.json').write_text(
        json.dumps(output,default=asdict,indent=2,allow_nan=False,ensure_ascii=False),encoding="utf-8")
    (destination / f'{config["file_prefix"]}_Plans_MR.md').write_text(
        marathi_report(config["instrument"],wave_projections,advance,approximate=True,counts=selected,
                       parent_context=parent_context,rejected_alternates=rejected_alternates,
                       references=references,zones=zones,screenshot_timeframe=timeframe,
                       definitions=spec.get("reference_definitions",{})),encoding="utf-8")
    return output
