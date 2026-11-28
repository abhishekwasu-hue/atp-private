"""Produce evidence-constrained annotated views and validated screenshot signals."""
from dataclasses import asdict
import json
from pathlib import Path

from market import fibonacci
from advance_plans import projections, planned_area, marathi_report
from overlay import price_mapping, render, screenshot_counts
from review import review
from signals import to_signal, validate_signals


def visual_trade_levels(inspected, valid, price, spec, zones):
    """Return screenshot references. Swing references never imply HTF evidence."""
    anchors = sorted((a for a in inspected["anchors"] if a["label"] in valid),
                     key=lambda a:a["pixel"][0])
    output = {}
    for category in ("INTRADAY","SWING"):
        for direction,kind in (("LONG","high"),("SHORT","low")):
            matches = [a for a in anchors if a["side"]==kind]
            explicit = spec.get(category.lower()+"_watch",{}).get(direction)
            selected = next((a for a in matches if a["label"]==explicit),None) if explicit else None
            if selected is None and matches and explicit is None:
                selected = (matches[-1] if category=="INTRADAY" else
                            (min if kind=="high" else max)(matches,key=lambda a:a["pixel"][1]))
            x,y = selected["pixel"] if selected else (None,None)
            expected = "Demand" if direction=="LONG" else "Supply"
            # Visual zones are used for intraday context on this source chart.
            # A 15m base cannot substantiate a swing zone.
            candidates = [z for z in zones if z["side"]==expected] if category=="INTRADAY" else []
            zone = max(candidates,key=lambda z:z["departure_pixel"][0],default=None)
            output[(category,direction)] = {
                "anchor_x":x,"reference_level":price(y) if y is not None else None,
                "zone":zone["price_range"] if zone else None,"status":"WAIT",
                "scope":"VISIBLE_CHART_ONLY" if category=="SWING" else "INTRADAY_WATCH",
                "entry":None,"stop":None,"targets":[],"execution_eligible":False,
            }
    return output


def bundle(config, destination):
    from PIL import Image

    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    spec = config["screenshot"]
    source = config["source"]
    inspected = review(source,spec)
    valid = {a["label"]:a["pixel"] for a in inspected["anchors"] if a["status"]=="WICK_PIXEL_MATCH"}
    pixel,price = price_mapping(spec["price_axis"],spec.get("scale","linear"))
    candidates = [{"pattern":p,"pixels":[valid[k] for k in spec["wave_order"]]}
                  for p in ("zigzag","flat") if all(k in valid for k in spec["wave_order"])]
    results = screenshot_counts(spec["plot"],spec["price_axis"],candidates,spec.get("scale","linear"))
    preferred = spec.get("preferred_pattern")
    usable = [c for c in results if c["status"]!="FAIL"]
    primary = next((c for c in usable if c["pattern"]==preferred),None) or next(iter(usable),None)
    alternate_order = spec.get("alternate_wave_order",[])
    alternatives = []
    if alternate_order and all(k in valid for k in alternate_order):
        alternate_pixels = [valid[k] for k in alternate_order]
        if alternate_pixels!=[valid[k] for k in spec["wave_order"] if k in valid]:
            alternatives = screenshot_counts(spec["plot"],spec["price_axis"],
                [{"pattern":spec.get("alternate_pattern","zigzag"),"pixels":alternate_pixels}],
                spec.get("scale","linear"))
    wave_projections = [dict(level, hypothesis=kind)
                        for kind,counts in (("PRIMARY",[primary]),("ALTERNATE",alternatives))
                        for count in counts for level in projections(count,config["timeframes"][0],approximate=True)]
    points = [(x,price(y)) for x,y in valid.values()]
    x0,y0,x1,y1 = spec["plot"]
    last = max((x for x,_ in points),default=x0)
    x_right = spec["view_right"]
    layers = {}
    wave_marks = []
    for label,(x,y) in valid.items():
        wave_marks.append({"layer":"Elliott Wave","points":[(x,price(y))],"label":label,
                           "provisional":True})
    if primary:
        path = [(x,price(y)) for x,y in primary["pixel_anchors"]]
        wave_marks.append({"layer":"Elliott Wave","points":path,"shape":"line"})
    layers["Wave"] = ("Elliott Wave",wave_marks,"Wave anchors and provisional structure")
    fib_marks = []
    levels = []
    if primary and len(primary["pixel_anchors"])>=3:
        first = [(x,price(y)) for x,y in primary["pixel_anchors"][:3]]
        _,a,b = first
        levels = [m for m in fibonacci("C projection",*first,timeframe=config["timeframes"][0])
                  if m["ratio"] in (.618,1,1.618)]
        for m in levels:
            if y0<=pixel(m["price"])<=y1:
                end = last+max(1,(x_right-last)//2) if m["ratio"]==1 else x_right
                fib_marks.append({"layer":"Fibonacci","shape":"line","projected":True,
                                  "points":[(b[0],m["price"]),(end,m["price"])],
                                  "label":f'C {m["ratio"]:g} ~{m["price"]:.1f}'})
        for mark in fib_marks:
            if mark.get("label"):
                # Repeat the projection in the original wave view, in the
                # available space after the last observed candle.
                wave_marks.append({**mark,"layer":"Elliott Wave",
                                   "points":[(last,mark["points"][1][1]),mark["points"][1]]})
        fib_marks.append({"layer":"Fibonacci","points":[b],"label":f'B retrace ~{primary["b_retracement"]:.0%}'})
        equality = next(m for m in levels if m["ratio"]==1)
        if y0<=pixel(equality["price"])<=y1:
            endpoint = last+max(1,(x_right-last)//2)
            fib_marks.append({"layer":"Fibonacci","shape":"line","projected":True,
                              "points":[(b[0],b[1]),(endpoint,equality["price"])]})
    for level in wave_projections:
        if (level["hypothesis"]=="ALTERNATE" and level["wave_role"]=="C" and
            level["ratio"]==1 and y0<=pixel(level["price"])<=y1):
            fib_marks.append({"layer":"Fibonacci","shape":"line","projected":True,
                              "points":[(last,level["price"]),(x_right,level["price"])],
                              "label":f'Alt C 1 ~{level["price"]:.1f}'})
    layers["Fibonacci"] = ("Fibonacci",fib_marks,"Conditional price projections | no verified PRZ")
    structure = [{"layer":"Market Structure","points":[(x,price(y))],"label":label}
                 for label,(x,y) in valid.items() if label in spec.get("structure_labels",[])]
    layers["Structure"] = ("Market Structure",structure,"Visible swings | closed BOS/MSS unverified")
    visual_zones = []
    marks = []
    with Image.open(source) as original:
        rgb = original.convert("RGB")
        palette = spec.get("candle_colors",[])
        if spec.get("clean_source") is True:
            for zone in spec.get("visual_zones",[]):
                left,top,right,bottom = zone["base_pixels"]
                dx,dy = zone["departure_pixel"]
                side = zone["side"]
                if side not in ("Demand","Supply") or not (
                    x0<=left<right<dx<=x1 and y0<=top<bottom<=y1 and y0<=dy<=y1
                    and (dy<top if side=="Demand" else dy>bottom)
                ):
                    raise ValueError("Visual zone requires an in-pane base and directional departure")
                def candle_ink(x,y):
                    return any(sum((a-b)**2 for a,b in zip(rgb.getpixel((x,y)),ink))<=28**2
                               for ink in palette)
                columns = sum(any(candle_ink(x,y) for y in range(top,bottom+1))
                              for x in range(left,right+1))
                if columns<2 or not candle_ink(dx,dy):
                    continue
                visual_zones.append({"side":side,"price_range":[price(bottom),price(top)],
                                     "status":"POTENTIAL_VISUAL_ONLY","base_pixels":zone["base_pixels"],
                                     "departure_pixel":zone["departure_pixel"],
                                     "freshness":None,"width_atr":None,"execution_eligible":False})
                marks.append({"layer":"Demand–Supply","shape":"zone","style":side,
                              "points":[(left,price(bottom)),(x_right,price(top))],
                              "label":f"Potential {side} | visual"})
    caption = "Visual areas only | zone confirmation needs OHLC" if marks else "Zone precision blocked: base OHLC and ATR missing"
    layers["Demand_Supply"] = ("Demand–Supply",marks,caption)
    trade_levels = visual_trade_levels(inspected,valid,price,spec,visual_zones)
    advance = []
    for (category,direction), ref in trade_levels.items():
        side = "Demand" if direction=="LONG" else "Supply"
        intraday = category=="INTRADAY"
        zones = [dict(z,timeframe=config["timeframes"][0]) for z in visual_zones
                 if intraday and z["side"]==side and z["price_range"]==ref["zone"]]
        missing = ["1H/30m context","5m closed candles"] if intraday else ["Daily/4H context","1H closed candles"]
        if not zones:
            missing.append("Verified "+side+" base")
        missing.extend(("Frozen execution trigger","Opposing clearance"))
        plan = {**ref,"category":category,"direction":direction,
                "lifecycle":"WATCH","wave_scenario":primary["pattern"] if primary and intraday else None,
                "wave_timeframe":config["timeframes"][0] if primary and intraday else None,
                "planned_area":planned_area(next(iter(zones),None),
                    [p for p in wave_projections if intraday and p["wave_role"]=="C" and
                     ((p["anchors"][1][1]<p["anchors"][0][1])==(direction=="LONG"))],direction),
                "trigger":None,"wave_invalidation":None,
                "zone_invalidation":(zones[0]["price_range"][0 if direction=="LONG" else 1] if zones else None),
                "opposing_zone":None,"clearance":None,"reward_risk":None,
                "missing":missing,"confirmation_rule":("पात्र zone मध्ये pullback झाल्यावर स्थानिक lower high वर बंद break आणि त्याच पातळीवर नंतरची bullish retest close."
                    if direction=="LONG" else "पात्र zone मध्ये pullback झाल्यावर स्थानिक higher low खाली बंद break आणि त्याच पातळीवर नंतरची bearish retest close.")}
        advance.append(plan)
    for category,caption in (("INTRADAY","ID WAIT | 5m retest required"),
                             ("SWING","SW WAIT | visible references, HTF unverified")):
        items = list(marks) if category=="INTRADAY" else []
        items = [{**item,"layer":"Trade Setup"} for item in items]
        for direction,short in (("LONG","L"),("SHORT","S")):
            level = trade_levels[(category,direction)]
            ref = level["reference_level"]
            if ref is not None:
                items.append({"layer":"Trade Setup","shape":"line","projected":True,
                              "points":[(level["anchor_x"],ref),(x_right,ref)],
                              "label":f"{short} ref ~{ref:,.1f}"})
        layers[category.title()] = ("Trade Setup",items,caption)
    xs = sorted({x0,x1,x_right,last,*(x for x,_ in points),
                 *(t for _,items,_ in layers.values() for item in items for t,_ in item["points"])})
    plot = [x0,y0,max(x1,x_right),y1]
    files = {}
    for name,(layer,items,description) in layers.items():
        # Put the evidence-state caption in a clear strip above the plotted swings.
        heading = {"layer":layer,"points":[(x0,price(y0+14))],"label":description}
        path = destination / f'{config["file_prefix"]}_{name}.png'
        render(source,path,{"plot":plot,"time_axis":[(x,x) for x in xs],
                            "price_axis":spec["price_axis"],"scale":spec.get("scale","linear"),
                            "layer":layer,"items":[heading,*items],"omit_crowded_labels":True})
        with Image.open(source) as a,Image.open(path) as b:
            b.load()
            if a.size!=b.size:
                raise ValueError("Export dimensions changed")
        files[name] = path.name
    signals = []
    for category, profile in (("INTRADAY",("1H","15m","5m")),("SWING",("1W","1D","4H","1H"))):
        result = {"instrument":config["instrument"],"exchange":config.get("exchange"),
                  "profile":profile,"as_of":None,"screenshot":True,"primary":primary,"bias":"NEUTRAL"}
        for direction,side in (("LONG",1),("SHORT",-1)):
            level = trade_levels[(category,direction)]
            reference = level["reference_level"]
            if reference is not None:
                signal = to_signal({},result,category,("VISUAL_STRUCTURE_WATCH",side,None,reference))
            else:
                signal = to_signal({},result,category)
                from signals import identifier
                signal["signal_id"] = identifier(signal["signal_id"],direction)
                signal["direction"] = direction
            signal["assessment"] = (
                "BLOCKED_HTF_CONTEXT" if category=="SWING" else
                "CONDITIONAL_WATCH" if level["zone"] is not None and reference is not None else
                "BLOCKED_NO_SETUP_EVIDENCE")
            signal["reference_quality"] = "APPROXIMATE_SCREENSHOT" if reference is not None else None
            signal["conditional_plan"] = next(p for p in advance if p["category"]==category and p["direction"]==direction)
            signal["blocking_reasons"].append("Closed OHLC, tested zones and execution levels unavailable")
            signals.append(signal)
    output = {"instrument":config["instrument"],"timeframe":config["timeframes"][0],
              "coverage":spec["sections"],"anchors":inspected["anchors"],"counts":results,
              "wave_limitations":spec.get("wave_limitations",{}),
              "visual_zones":visual_zones,"conditional_projections":levels,
              "primary_hypothesis":primary["pattern"] if primary else None,
              "alternate_counts":alternatives,"wave_projections":wave_projections,"advance_plans":advance,
              "trade_levels":[{"category":category,"direction":direction,**level}
                              for (category,direction),level in trade_levels.items()],"views":files,"signals":validate_signals(signals)}
    (destination / f'{config["file_prefix"]}_Report.json').write_text(
        json.dumps(output,default=asdict,indent=2,allow_nan=False),encoding="utf-8")
    (destination / f'{config["file_prefix"]}_Plans_MR.md').write_text(
        marathi_report(config["instrument"],wave_projections,advance),encoding="utf-8")
    return output
