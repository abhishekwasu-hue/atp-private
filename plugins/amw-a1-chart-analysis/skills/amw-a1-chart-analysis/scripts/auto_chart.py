"""Any uploaded chart -> the full AMW A1 engine -> annotations on the original image (owner order, 1 Dec).

Config (JSON):
  source        path of the uploaded chart image
  instrument    name shown in the report
  timeframe     the chart's timeframe, e.g. "15m" (read from the chart by Claude)
  plot          [left, top, right, bottom] of the price pane (candles only; no axis, no future space)
  price_axis    >= 2 pairs [price, pixel_y] read off the price axis, ascending price
  scale         "linear" (default) or "log"
  last_candle_closed  true if the last candle is known to be closed (default false: it is dropped)
  colours/bull  optional candle colours [[r,g,b],[r,g,b]] and the index of the rising colour
  file_prefix   output name prefix (default "Chart")
  axis_box      optional [x0, y0, x1, y1] of the price-axis strip: tick labels are snapped to their text and the chart's
                last-price label is read from its pixels (prompt 4, B7) when `last_price_label` is not given
  last_price_label / scroll_to_latest_visible  optional, read by Claude off the chart (B7)
  rsi_pane      true when the screenshot shows an RSI pane (default false: the panel says "RSI pane not on chart")
Everything else is automatic: candles are digitized from the image, the bundled owner zone policy, the
broken-zone states, structure, Elliott counts with the book projections and the A1 discovery run on them,
and every layer is drawn back on the original image. All prices are screenshot estimates; candle times are
not read, so the chart is one continuous sequence. Execution stays disabled.
"""
from dataclasses import asdict
import json
from pathlib import Path

from advance_plans import projections
from digitize import digitize  # noqa: F401  (kept for callers importing it from here)
from market import alternating, closed_bars, pivots
from ohlc_pipeline import MINUTES, ZONE_POLICY, discover
from overlay import concept_style, price_mapping, render

BASE_T = 1_700_000_000
STATE_TEXT = {"FRESH":"fresh","TESTED":"tested","SPRING":"spring (back inside)",
              "ROLE_REVERSAL_CANDIDATE":"broken, awaiting return","BROKEN_DEAD":"dead",
              "ROLE_REVERSAL_CONFIRMED":"flip -> swap level"}


def _rows(candles, step):
    return [{"t":BASE_T+(i+1)*step,"open":c["open"],"high":c["high"],"low":c["low"],"close":c["close"],"volume":None}
            for i,c in enumerate(candles)]


def _name(side):
    return "Demand" if side == 1 else "Supply"


def build_items(result, setup_result, tf, *, times, price_lo, price_hi, right_t, wave_levels, bars=(), status=None):
    """All layers as overlay items on candle timestamps; off-pane prices become labelled edge markers."""
    first = times[0]
    items = []

    def inside(p):
        return price_lo <= p <= price_hi

    def line(layer, t0, price, label, style=None, projected=False):
        if inside(price):
            items.append({"layer":layer,"shape":"line","points":[(t0,price),(right_t,price)],"label":label,
                          "projected":projected,**({"style":style} if style else {})})
        else:
            edge = price_hi-(price_hi-price_lo)*.03 if price > price_hi else price_lo+(price_hi-price_lo)*.03
            items.append({"layer":layer,"points":[(right_t,edge)],"provisional":True,
                          "label":label+(" (above chart)" if price > price_hi else " (below chart)"),
                          **({"style":style} if style else {})})

    frame = result["evidence"].get(tf,{})
    # Demand-Supply: every zone with its state; broken zones grey, flips as swap levels, springs marked.
    rows = frame.get("zones",[])
    shown_broken = [r for r in rows if r["state"] in ("BROKEN_DEAD","ROLE_REVERSAL_CANDIDATE")][-6:]
    for row in rows:
        z = row["zone"]
        lo,hi = max(price_lo,z["low"]),min(price_hi,z["high"])
        if lo >= hi:
            continue
        state = row["state"]
        start = max(first,z["formed"])
        if state in ("BROKEN_DEAD","ROLE_REVERSAL_CANDIDATE"):
            if row not in shown_broken:
                continue
            end = row.get("dead_at") or row.get("violated_at") or right_t
            items.append({"layer":"Demand–Supply","shape":"zone","style":"Broken","points":[(start,lo),(end,hi)],
                          "label":f'{_name(z["side"])} {STATE_TEXT[state]}'})
        elif state == "ROLE_REVERSAL_CONFIRMED":
            items.append({"layer":"Demand–Supply","shape":"zone","style":"Swap",
                          "points":[(row["reversal_at"],lo),(right_t,hi)],
                          "label":f'Swap level (was {_name(z["side"])})'})
        else:
            items.append({"layer":"Demand–Supply","shape":"zone","style":_name(z["side"]),
                          "points":[(start,lo),(right_t,hi)],
                          "label":f'{_name(z["side"])} {STATE_TEXT.get(state,state.lower())} {z["pattern"]}'})
            for spring in row.get("springs",[]):
                items.append({"layer":"Demand–Supply","style":"Spring","points":[(spring["spring_at"],z["low"] if z["side"]==1 else z["high"])],
                              "label":"spring"})
    # Market structure across the whole chart: every confirmed swing, the recent breaks and sweeps.
    structure = frame.get("internal",{})
    labelled = set()
    for label,p in structure.get("swings",[]):
        point = asdict(p) if hasattr(p,"__dataclass_fields__") else p
        labelled.add((point["t"],point["price"]))
        if inside(point["price"]):
            items.append({"layer":"Market Structure","style":concept_style(label),
                          "points":[(point["t"],point["price"])],"label":label})
    # The engine labels a swing against the previous one on its side; the first swings have none, so they
    # are marked H / L here, so that the whole chart's structure is visible.
    for p in alternating(list(pivots(list(bars),2))):
        if (p.t,p.price) not in labelled and inside(p.price):
            items.append({"layer":"Market Structure","style":"Swing","points":[(p.t,p.price)],"label":"H" if p.side == 1 else "L"})
    for label,t,p in structure.get("events",[])[-6:]:
        point = asdict(p) if hasattr(p,"__dataclass_fields__") else p
        if inside(point["price"]):
            items.append({"layer":"Market Structure","style":concept_style(label),"shape":"line",
                          "points":[(point["t"],point["price"]),(t,point["price"])],"label":label})
    for sweep in frame.get("liquidity",{}).get("sweeps",[])[-4:]:
        if inside(sweep["extreme"]):
            items.append({"layer":"Market Structure","style":"Sweep","points":[(sweep["at"],sweep["extreme"])],"label":"sweep"})
    # Elliott (prompt 4, Part C): the engine's tracked counts, sub-waves, invalidation / confirmation, stale counts
    # and the status panel; book projections from the same anchors, labelled "conditional".
    engine = result.get("elliott") or {}
    if engine.get("primary") or engine.get("live"):
        # Prompt 6 L2: the live state (target zone, stale targets, forming sub-count) and the panel are drawn even when
        # the chart's own tracked primary is missing; the clusters and the off-chart note below need the primary.
        from ew_overlay import a1_status, off_chart_note, wave_items
        items += wave_items(engine,seen_times=list(times)+[right_t],price_lo=price_lo,price_hi=price_hi,right=right_t,
                            status=status or a1_status(setup_result or result))
    if engine.get("primary"):
        # F2: the engine's Fibonacci clusters as green boxes listing their measurements, and the primary's projections
        # beyond the chart as one boxed "conditional" note at the bottom edge.
        last_t = engine["primary"]["anchors"][-1][0]
        for c in engine.get("clusters",[])[:3]:
            lo,hi = max(price_lo,c["low"]),min(price_hi,c["high"])
            if lo < hi and last_t in times:
                members = " | ".join(str(m) for m in (c.get("members") or [])[:4])
                items.append({"layer":"Fibonacci","shape":"zone","style":"Fib cluster","points":[(last_t,lo),(right_t,hi)],
                              "label":f'CLUSTER {c["low"]:,.0f}-{c["high"]:,.0f}: {members}'})
        note = off_chart_note(engine,price_lo,price_hi)
        if note:
            items.append(note)
    for level in wave_levels:
        keep = (level["ratio"] in (.618,1,1.618) or level["measurement"] in ("PAST_A","EXPANDED_FLAT_B"))
        if keep and level["wave_role"] in ("C","5","B") and level["measurement"] != "RETRACEMENT":
            tag = {"COMPLETION":"C","PAST_A":"C past A","EXPANDED_FLAT_B":"exp-flat B",
                   "EXTENSION_VG_NET_1_3":"W5 VG","EXTENSION_SAN_WAVE_1":"W5 Sanden"}.get(level["measurement"],level["wave_role"])
            style = ("Alternate Wave Count" if level["hypothesis"]!="PRIMARY" else
                     {"COMPLETION":"Projection C","PAST_A":"Projection C past A","EXPANDED_FLAT_B":"Projection B",
                      "EXTENSION_VG_NET_1_3":"Projection W5 VG","EXTENSION_SAN_WAVE_1":"Projection W5 Sanden"}
                     .get(level["measurement"],"Projection C"))
            line("Fibonacci",level["anchors"][-1][0],level["price"],f'conditional {tag} {level["ratio"]:g} ~{level["price"]:,.1f}',
                 style=style,projected=True)
    # Trade setup (A1): zone visit, trigger, structural stop, targets; screenshot estimate only.
    plan = (setup_result or {}).get("trade_plan") or {}
    if setup_result and plan:
        side = plan["side"]
        line("Trade Setup",setup_result["setup_visit"],plan["trigger"],f'Trigger {plan["trigger"]:,.1f}',style="Trigger")
        line("Trade Setup",setup_result["setup_visit"],plan["structural_stop"],f'SL {plan["structural_stop"]:,.1f}',style="Stop")
        targets = plan.get("targets") or (plan.get("conditional") or {}).get("targets",[])
        for i,target in enumerate(targets,1):
            line("Trade Setup",setup_result["setup_visit"],target["price"],f'T{i} {target["reward_risk"]:.1f}R',
                 style="Target",projected=True)
        if setup_result.get("signal_at") and setup_result.get("entry_price") is not None:
            items.append({"layer":"Trade Setup","style":"Entry","points":[(setup_result["signal_at"],setup_result["entry_price"])],
                          "label":"A1 confirmed (estimate)"})
    return items


def fit_items(items, times, first):
    """Keep items whose points fall on this chart's candles; zones starting earlier start at the first candle."""
    out = []
    for item in items:
        points = item["points"]
        if item.get("shape") == "zone" and points[0][0] < first:
            points = [(first,points[0][1])]+list(points[1:])
        if all(t in times for t,_ in points):
            out.append({**item,"points":points})
    return out


def _count_view(count):
    """The engine count in the report: pattern, reading, anchor prices (APPROXIMATE: screenshot pixels), composed legs."""
    if not count:
        return None
    return {"pattern":count["pattern"],"subtype":count.get("subtype"),"forming_reading":count.get("forming_reading"),
            "anchors":[round(a[1],2) for a in count["anchors"]],"state":(count.get("count_state") or {}).get("state"),
            "invalidation":(count.get("invalidation") or {}).get("price"),
            "confirmation":(count.get("confirmation") or {}).get("price"),
            "composition":[{"leg":c["leg"],"pattern":c["pattern"],"anchors":[round(a[1],2) for a in c["anchors"]]}
                           for c in count.get("composition") or []],"values":"APPROXIMATE"}


def screenshot_integrity(config, digitized, policy=None):
    """Prompt 4, B7: are the latest bars on the screenshot? LATEST_BARS_OFF_SCREEN when the caller saw the chart's
    scroll-to-latest control (`scroll_to_latest_visible`), or when the header / last-price label (`last_price_label`)
    lies outside the last visible candle's range by more than Policy.screenshot_price_tolerance_px pixels."""
    from ew_types import Policy
    policy = policy or Policy()
    reasons = []
    if config.get("scroll_to_latest_visible"):
        reasons.append("the chart's scroll-to-latest control is visible: newer bars exist to the right")
    label = config.get("last_price_label")
    candles = digitized.get("candles") or []
    if label is not None and candles:
        last = candles[-1]
        tol = policy.screenshot_price_tolerance_px*float(digitized.get("price_resolution") or 0)
        lo,hi = min(last["low"],last["high"]),max(last["low"],last["high"])
        if not lo-tol <= float(label) <= hi+tol:
            reasons.append(f"the last-price label {float(label):,.2f} is not on the last visible candle "
                           f"({lo:,.2f}-{hi:,.2f})")
    return {"status":"LATEST_BARS_OFF_SCREEN" if reasons else "OK","reasons":reasons}


def detect_last_price(config, digitized, policy=None):
    """B7: the last-price label read from the axis strip's pixels (digitize.last_price_label) and converted to a price;
    None when no single label box is found. APPROXIMATE (a pixel reading)."""
    from digitize import last_price_label
    from ew_types import Policy
    policy = policy or Policy()
    box = config.get("axis_box")
    if not box:
        return None
    got = last_price_label(config["source"],box,[tuple(c) for c in digitized["colours"]],
                           min_fill=policy.price_label_min_fill,height_px=policy.price_label_height_px)
    if got is None:
        return None
    _,price = price_mapping(config["price_axis"],config.get("scale","linear"))
    return {"price":price(got["y"]),"pixel_y":got["y"],"box":got["box"],"values":"APPROXIMATE"}


def verify_anchors(engine, rows, candles, image_path, colours, plot, *, tolerance=70):
    """Prompt 4, E3: every count anchor drawn on the screenshot must pass the wick-pixel test at the pixel row the
    candle was read at (review.wick_verified); the bar times of anchors that fail are returned (drawn "unverified")."""
    from PIL import Image
    from review import wick_verified
    by_t = {r["t"]:c for r,c in zip(rows,candles)}
    failed = []
    with Image.open(image_path) as img:
        pixels = img.convert("RGB")
        for key in ("primary","alternate"):
            for a in (engine.get(key) or {}).get("anchors",[]):
                c = by_t.get(a[0])
                if c is None:
                    continue
                side = "high" if abs(a[1]-c["high"]) <= abs(a[1]-c["low"]) else "low"
                y = c["pixels"][side]
                xs = range(c["x_range"][0],c["x_range"][1]+1)
                if not any(wick_verified(pixels,x,y,side,[tuple(v) for v in colours],plot,tolerance=tolerance) for x in xs):
                    failed.append(a[0])
    return failed


def run(config, destination):
    from PIL import Image
    from analyze import analyze

    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    tf = config["timeframe"]
    if tf not in MINUTES:
        raise ValueError(f"Unknown timeframe {tf}; use one of {sorted(MINUTES)}")
    step = MINUTES[tf]*60
    scale = config.get("scale","linear")
    plot = config["plot"]
    if config.get("axis_box"):
        # Prompt 4, E1: the read tick values are snapped to their label text in the axis strip (exact pixel rows).
        from digitize import refine_axis
        refined = refine_axis(config["source"],config["axis_box"],config["price_axis"])
        try:
            price_mapping(refined,scale)
            config = {**config,"price_axis":refined}
        except ValueError:
            pass                        # a snap that breaks the axis scale (a label row missed) keeps the read anchors
    # Prompt 12 X1: candles with the bar pitch, non-candle objects rejected and the sanity checks (extract_candles);
    # a FAILED extraction gives no wave count (X1.3) - the report says why.
    from digitize import extract_candles, extraction_proof
    prefix = config.get("file_prefix","Chart")
    digitized = extract_candles(config["source"],plot,config["price_axis"],scale=scale,colours=config.get("colours"),
                                bull=config.get("bull"),axis_box=config.get("axis_box"),
                                last_price=config.get("last_price_label"),latest_shown=config.get("latest_shown"),
                                tags=config.get("tags"),ocr=bool(config.get("ocr",True)))
    if config.get("extraction_proof") or config.get("debug_layers"):
        extraction_proof(config["source"],digitized,destination/f"{prefix}_Extract.png")
    if digitized.get("status") == "FAILED":
        return _extraction_failed(config,digitized,destination,prefix,tf)
    detected = None
    if config.get("last_price_label") is None:
        detected = detect_last_price(config,digitized)                     # B7: read from the axis pixels
        if detected is not None:
            config = {**config,"last_price_label":detected["price"]}
    integrity = screenshot_integrity(config,digitized)
    integrity["last_price_label_source"] = "PIXELS" if detected else ("CALLER" if config.get("last_price_label")
                                                                       is not None else None)
    candles = digitized["candles"]
    dropped = None
    if not config.get("last_candle_closed",False):
        dropped = candles[-1]
        candles = candles[:-1]
    rows = _rows(candles,step)
    cutoff = rows[-1]["t"]
    from ew_types import Policy as _P
    # Prompt 6 N2 / I1: the engine reads the pixel tolerance in price as its rule tolerance band, and the header /
    # last-price label as the last price (off-screen -> the live state says so and every plan stays WAIT).
    shot = {"price_tolerance":_P().screenshot_price_tolerance_px*float(digitized.get("price_resolution") or 0),
            "last_price":config.get("last_price_label"),"off_screen":integrity["status"]!="OK",
            # Prompt 7 T0: a duration over a candle whose column had to be estimated (touching candles) is APPROXIMATE.
            "approximate_bars":[r["t"] for r,c in zip(rows,candles) if c.get("split")]}
    data = {"instrument":config.get("instrument","Chart"),"as_of":cutoff,"timeframes":[tf],
            "ohlc":{tf:rows},"zone_policy":{tf:dict(ZONE_POLICY)},"ew_screenshot":shot,
            # Prompt 12 X2.1: screenshot mode - candidates over the whole visible series (Policy.whole_series).
            "source":"screenshot"}
    result = analyze(data)
    setup = discover(result,closed_bars(rows,cutoff),lookback=48,minimum_clearance=config.get("minimum_clearance"),
                     indicator_gate=config.get("indicator_gate",{}))
    setup_result = analyze({**data,"setup":setup}) if setup else None
    if integrity["status"]!="OK":
        # Every plan stays WAIT: a count or setup read without the latest bars is not current (B7).
        setup,setup_result = None,None
        result["status"] = "WAIT"
    # Prompt 4, E3: every count anchor drawn on the screenshot passes the wick-pixel test, or is drawn unverified.
    engine = result.get("elliott") or {}
    if engine.get("primary"):
        engine["unverified_anchors"] = verify_anchors(engine,rows,candles,config["source"],digitized["colours"],plot)
    wave_levels = [dict(level,hypothesis=h) for h,key in (("PRIMARY","primary"),("ALTERNATE","alternate"))
                   for level in projections(result.get(key),tf,observed=closed_bars(rows,cutoff))]
    pixel,price = price_mapping(config["price_axis"],scale)
    price_lo,price_hi = price(plot[3]),price(plot[1])
    times = [r["t"] for r in rows]
    right_t = cutoff+step
    with Image.open(config["source"]) as image:
        width,height = image.size
    right_x = min(width-2,max(plot[2],candles[-1]["x"]+2*digitized["median_width"]+4))
    time_axis = [(t,c["x"]) for t,c in zip(times,candles)]+[(right_t,right_x)]
    from ew_overlay import a1_status
    from ew_types import Policy
    policy = Policy()
    status = a1_status(setup_result or result,off_screen=integrity["status"]!="OK")
    # F3: screenshot prices are pixel readings; the RSI pane is read only when the chart shows one.
    status.update(pixel_tolerance=policy.screenshot_price_tolerance_px*float(digitized["price_resolution"]),
                  rsi_pane=bool(config.get("rsi_pane",False)))
    items = build_items(result,setup_result,tf,times=times,price_lo=price_lo,price_hi=price_hi,
                        right_t=right_t,wave_levels=wave_levels,bars=closed_bars(rows,cutoff),status=status)
    on_pane = [a for a in config["price_axis"] if plot[1] <= a[1] <= plot[3]]
    spec = {"plot":[plot[0],plot[1],max(plot[2],right_x),plot[3]],"time_axis":time_axis,
            "price_axis":on_pane if len(on_pane) >= 3 else config["price_axis"],"scale":scale,"omit_crowded_labels":True,"legend":"concepts",
            "reserve_last_bars":3,"right_t":right_t}
    files,drawn = {},{}
    debug = bool(config.get("debug_layers",False))
    # Prompt 12 X4.0: ONE chart for the user (one_chart); the old layer PNGs only behind config "debug_layers".
    one = _one_chart(config,destination/f"{prefix}_Chart.png",engine,result,tf,
                     plot=[plot[0],plot[1],max(plot[2],right_x),plot[3]],time_axis=time_axis[:-1],
                     price_axis=spec["price_axis"],scale=scale,rows=rows,status=status,policy=policy)
    for name,layer in () if not debug else (("Waves","Elliott Wave"),("Fibonacci","Fibonacci"),("Structure","Market Structure"),
                       ("Zones","Demand–Supply"),("Setup","Trade Setup"),("Combined","Combined Analysis")):
        path = destination/f"{prefix}_{name}.png"
        drawn[name] = render(config["source"],path,{**spec,"layer":layer,"items":items})
        with Image.open(path) as out:
            out.load()
            if out.size != (width,height):
                raise ValueError("Export dimensions changed")
        files[name] = path.name
    # F1: the original image scaled up for readability (whole factor, at least Policy.annotation_min_width wide) with
    # the Elliott and Fibonacci layers and the status panel under the plot.
    from math import ceil
    factor = max(1,ceil(policy.annotation_min_width/width))
    if debug:
        path = destination/f"{prefix}_Annotated.png"
        annotated_labels = render(config["source"],path,{**spec,"items":items,"layer":"Elliott Wave",
                                                          "layers":["Elliott Wave","Fibonacci"],
                                                          "zoom":factor,"panel_below":True,"reserve_last_bars":3})
    else:
        path,factor = destination/one["file"],1
        annotated_labels = [lab["text"] for lab in one["labels"]]+list(one["panel"]["lines"])
        files = {"Chart":one["file"]}
    rows_z = result["evidence"].get(tf,{}).get("zones",[])
    report = {"instrument":data["instrument"],"timeframe":tf,"source_kind":"SCREENSHOT_DIGITIZED",
              "candles_read":len(digitized["candles"]),"last_candle_dropped":dropped is not None,
              "price_resolution":digitized["price_resolution"],"note":digitized["note"],
              "bias":result["bias"],"status":(setup_result or result)["status"],"integrity":integrity,
              "annotation":{"file":path.name,"scale":factor,"panel":"below the plot","drawn_labels":annotated_labels},
              "one_chart":{"file":one["file"],"violations":one["violations"],"labels":[lab["text"] for lab in one["labels"]],
                           "panel":one["panel"]["lines"],"theme":one["theme"]},
              "status_reason":"latest bars off-screen" if integrity["status"]!="OK" else None,
              "relabels":[{k:e[k] for k in ("old","new","trigger")} for e in (result.get("elliott") or {}).get("relabels",[])],
              "unverified_anchors":(result.get("elliott") or {}).get("unverified_anchors",[]),
              "engine_primary":_count_view((result.get("elliott") or {}).get("primary")),
              "engine_alternate":_count_view((result.get("elliott") or {}).get("alternate")),
              "zones":[{"side":_name(r["zone"]["side"]),"low":r["zone"]["low"],"high":r["zone"]["high"],
                        "state":r["state"],"springs":r.get("springs",[]),"pattern":r["zone"]["pattern"]} for r in rows_z],
              "primary":(result.get("primary") or {}).get("pattern"),"alternate":(result.get("alternate") or {}).get("pattern"),
              "wave_projections":wave_levels,"setup":setup,"trade_plan":(setup_result or {}).get("trade_plan"),
              "settings":{"zone_policy":ZONE_POLICY},"views":files,"drawn_labels":drawn,"execution_enabled":False,
              # prompt 8 CH-OUT and prompt 7 L1: the book-line table and the time table of the engine (Marathi)
              "lines_table":_lines_table(result.get("elliott") or {}),
              "time_table":_time_table(result.get("elliott") or {})}
    (destination/f"{prefix}_Report.json").write_text(json.dumps(report,default=str,indent=1,ensure_ascii=False),encoding="utf-8")
    if debug:
        (destination/f"{prefix}_MR.md").write_text(marathi_summary(report),encoding="utf-8")
    else:
        from one_chart import marathi_report
        (destination/f"{prefix}_MR.md").write_text(marathi_report(engine,one["extras"]),encoding="utf-8")
    return report


def _extraction_failed(config, digitized, destination, prefix, tf):
    """X1.3: no wave count from a failed extraction; the report and the Marathi note list the failed checks."""
    failed = [c for c in digitized.get("checks", []) if c.get("status") == "FAIL"]
    report = {"instrument": config.get("instrument", "Chart"), "timeframe": tf, "source_kind": "SCREENSHOT_DIGITIZED",
              "status": "EXTRACTION_FAILED", "reasons": digitized.get("reasons", []),
              "checks": digitized.get("checks", []), "pitch": digitized.get("pitch"), "bars": digitized.get("bars"),
              "candles_read": len(digitized.get("candles") or []), "views": {}, "execution_enabled": False}
    (destination/f"{prefix}_Report.json").write_text(json.dumps(report, default=str, indent=1, ensure_ascii=False),
                                                     encoding="utf-8")
    lines = [f"# {report['instrument']} {tf}: चार्टमधून कॅन्डल नीट वाचता आल्या नाहीत", "",
             "म्हणून या चित्रावर वेव्ह काउंट केलेला नाही. कारणे:", "", "| तपासणी | तपशील |", "|---|---|"]
    lines += [f"| {c['id']} | {c['detail']} |" for c in failed] or ["| - | " + "; ".join(report["reasons"]) + " |"]
    lines += ["", "पूर्ण (latest bar सह) आणि स्पष्ट स्क्रीनशॉट पाठवा."]
    (destination/f"{prefix}_MR.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def _one_chart(config, path, engine, result, tf, *, plot, time_axis, price_axis, scale, rows, status, policy):
    """Prompt 12 X4: the one chart from the original screenshot and the engine report (one_chart.render_one_chart),
    with the nearest zones, the last BOS / CHoCH, the A1 status and the pixel tolerance as extras."""
    from one_chart import render_one_chart
    frame = result["evidence"].get(tf,{})
    zones = [{"side":r["zone"]["side"],"low":r["zone"]["low"],"high":r["zone"]["high"],"state":r["state"],
              "formed":r["zone"].get("formed")} for r in frame.get("zones",[])]
    events = [e for e in (frame.get("internal") or {}).get("events") or [] if str(e[0]) in ("BOS","CHoCH")]
    event = None
    if events:
        label,t,p = events[-1]
        point = asdict(p) if hasattr(p,"__dataclass_fields__") else p
        event = {"label":str(label),"price":point["price"],"t0":point["t"],"t1":t}
    last = config.get("last_price_label")
    extras = {"instrument":config.get("instrument","Chart"),"timeframe":tf,
              "last_price":float(last) if last is not None else rows[-1]["close"],
              "last_price_source":"chart label" if last is not None else None,
              "zones":zones,"structure_event":event,"status":status,
              "pixel_tolerance":status.get("pixel_tolerance"),"rsi_pane":status.get("rsi_pane")}
    times = {r["t"] for r in rows}
    chart = {"plot":plot,"time_axis":[(t,x) for t,x in time_axis if t in times],"price_axis":price_axis,"scale":scale,
             "bars":[{"t":r["t"],"high":r["high"],"low":r["low"]} for r in rows],"last_t":rows[-1]["t"]}
    record = render_one_chart(config["source"],path,engine,chart,extras,policy)
    record["file"] = Path(path).name
    record["extras"] = extras
    return record


def _lines_table(engine):
    from ew_lines import marathi_section
    return marathi_section(engine.get("lines"))


def _time_table(engine):
    from ew_full import time_table
    return time_table({"primary":engine.get("primary"),"time_live":(engine.get("full") or {}).get("time_live")})


def marathi_summary(r):
    states = {}
    for z in r["zones"]:
        states.setdefault(z["state"],0)
        states[z["state"]] += 1
    lines = [f'# {r["instrument"]} · {r["timeframe"]} · AMW A1 chart विश्लेषण (screenshot वरून)',"",
             f'- Candles वाचल्या: {r["candles_read"]}' + (" (शेवटची अपूर्ण असू शकते म्हणून वगळली)" if r["last_candle_dropped"] else ""),
             f'- भाव अंदाजे आहेत (एक pixel ≈ {r["price_resolution"]:.2f}); candle च्या वेळा वाचलेल्या नाहीत.',
             f'- Bias: {r["bias"]} · स्थिती: {r["status"]} · Broker execution बंद.',
             *([f'- ⚠️ नवीनतम candles screenshot बाहेर आहेत (latest bars off-screen): {"; ".join(r["integrity"]["reasons"])}. '
                "म्हणून प्रत्येक plan WAIT."] if r.get("integrity",{}).get("status")=="LATEST_BARS_OFF_SCREEN" else []),
             *[f'- Wave count बदलला: {e["old"]["label"]} → {(e["new"] or {}).get("label","—")} '
               f'(कारण: {e["trigger"]["reason"]}' + (f', पातळी {e["trigger"]["level"]:,.2f}' if e["trigger"].get("level") is not None else "")
               + (f', भाव {e["trigger"]["price"]:,.2f}' if e["trigger"].get("price") is not None else "") + ')'
               for e in r.get("relabels",[])[-2:]],
             f'- Elliott: primary {r["primary"] or "—"}, alternate {r["alternate"] or "—"} (provisional; subdivisions तपासलेल्या नाहीत).',
             "", "| Zone स्थिती | संख्या |","|---|---:|"]
    lines += [f"| {STATE_TEXT.get(k,k)} | {v} |" for k,v in sorted(states.items())]
    plan = r.get("trade_plan")
    if plan:
        lines += ["",f'- A1 setup ({"Buy" if plan["side"]==1 else "Sell"}): trigger ≈ {plan["trigger"]:,.1f}, SL ≈ {plan["structural_stop"]:,.1f}. '
                  "हा screenshot अंदाज आहे; खऱ्या OHLC वर पुष्टी करा."]
    else:
        lines += ["","- A1 setup: सध्या नाही (WAIT)."]
    lines += list(r.get("time_table") or [])+list(r.get("lines_table") or [])
    return "\n".join(lines)+"\n"
