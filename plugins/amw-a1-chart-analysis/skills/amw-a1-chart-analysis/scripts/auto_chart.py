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
Everything else is automatic: candles are digitized from the image, the bundled owner zone policy, the
broken-zone states, structure, Elliott counts with the book projections and the A1 discovery run on them,
and every layer is drawn back on the original image. All prices are screenshot estimates; candle times are
not read, so the chart is one continuous sequence. Execution stays disabled.
"""
from dataclasses import asdict
import json
from pathlib import Path

from advance_plans import projections
from digitize import digitize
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
    if engine.get("primary"):
        from ew_overlay import a1_status, wave_items
        items += wave_items(engine,seen_times=list(times)+[right_t],price_lo=price_lo,price_hi=price_hi,right=right_t,
                            status=status or a1_status(setup_result or result))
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
    digitized = digitize(config["source"],plot,config["price_axis"],scale=scale,
                         colours=config.get("colours"),bull=config.get("bull"))
    integrity = screenshot_integrity(config,digitized)
    candles = digitized["candles"]
    dropped = None
    if not config.get("last_candle_closed",False):
        dropped = candles[-1]
        candles = candles[:-1]
    rows = _rows(candles,step)
    cutoff = rows[-1]["t"]
    data = {"instrument":config.get("instrument","Chart"),"as_of":cutoff,"timeframes":[tf],
            "ohlc":{tf:rows},"zone_policy":{tf:dict(ZONE_POLICY)}}
    result = analyze(data)
    setup = discover(result,closed_bars(rows,cutoff),lookback=48,minimum_clearance=config.get("minimum_clearance"),
                     indicator_gate=config.get("indicator_gate",{}))
    setup_result = analyze({**data,"setup":setup}) if setup else None
    if integrity["status"]!="OK":
        # Every plan stays WAIT: a count or setup read without the latest bars is not current (B7).
        setup,setup_result = None,None
        result["status"] = "WAIT"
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
    items = build_items(result,setup_result,tf,times=times,price_lo=price_lo,price_hi=price_hi,
                        right_t=right_t,wave_levels=wave_levels,bars=closed_bars(rows,cutoff),
                        status=a1_status(setup_result or result,off_screen=integrity["status"]!="OK"))
    spec = {"plot":[plot[0],plot[1],max(plot[2],right_x),plot[3]],"time_axis":time_axis,
            "price_axis":config["price_axis"],"scale":scale,"omit_crowded_labels":True,"legend":"concepts",
            "reserve_last_bars":3,"right_t":right_t}
    prefix = config.get("file_prefix","Chart")
    files,drawn = {},{}
    for name,layer in (("Waves","Elliott Wave"),("Fibonacci","Fibonacci"),("Structure","Market Structure"),
                       ("Zones","Demand–Supply"),("Setup","Trade Setup"),("Combined","Combined Analysis")):
        path = destination/f"{prefix}_{name}.png"
        drawn[name] = render(config["source"],path,{**spec,"layer":layer,"items":items})
        with Image.open(path) as out:
            out.load()
            if out.size != (width,height):
                raise ValueError("Export dimensions changed")
        files[name] = path.name
    rows_z = result["evidence"].get(tf,{}).get("zones",[])
    report = {"instrument":data["instrument"],"timeframe":tf,"source_kind":"SCREENSHOT_DIGITIZED",
              "candles_read":len(digitized["candles"]),"last_candle_dropped":dropped is not None,
              "price_resolution":digitized["price_resolution"],"note":digitized["note"],
              "bias":result["bias"],"status":(setup_result or result)["status"],"integrity":integrity,
              "status_reason":"latest bars off-screen" if integrity["status"]!="OK" else None,
              "relabels":[{k:e[k] for k in ("old","new","trigger")} for e in (result.get("elliott") or {}).get("relabels",[])],
              "zones":[{"side":_name(r["zone"]["side"]),"low":r["zone"]["low"],"high":r["zone"]["high"],
                        "state":r["state"],"springs":r.get("springs",[]),"pattern":r["zone"]["pattern"]} for r in rows_z],
              "primary":(result.get("primary") or {}).get("pattern"),"alternate":(result.get("alternate") or {}).get("pattern"),
              "wave_projections":wave_levels,"setup":setup,"trade_plan":(setup_result or {}).get("trade_plan"),
              "settings":{"zone_policy":ZONE_POLICY},"views":files,"drawn_labels":drawn,"execution_enabled":False}
    (destination/f"{prefix}_Report.json").write_text(json.dumps(report,default=str,indent=1,ensure_ascii=False),encoding="utf-8")
    (destination/f"{prefix}_MR.md").write_text(marathi_summary(report),encoding="utf-8")
    return report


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
    return "\n".join(lines)+"\n"
