"""Resample explicit closed bars, discover pullbacks and export original OHLC charts."""
from csv import DictReader
from hashlib import sha256
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from overlay import evidence_items, render
from market import Zone, closed_bars
from advance_plans import projections, planned_area, marathi_report, lifecycle
from technical import session_evidence, swing_levels, rsi_samples, chart_levels, momentum_chart, double_turns, conditional_watches, nested_execution, qualify_watch, trendlines, reversal_confluence, structural_models, synchronized_momentum
from signals import PROFILES, scan, validate_signals, to_signal

MINUTES = {"1m":1,"5m":5,"15m":15,"30m":30,"1H":60,"4H":240,"1D":1440,"1W":10080}
ZONE_POLICY = {"atr_period":14,"base_body":.5,"base_width_atr":1,
               "departure_atr":1,"departure_body":.6,"plotting":"full_range",
               # Owner decision 1 Dec ("A", after web research): MK base of up to 5 NRC candles and
               # SD24 p8 validity (a later close not touching the zone). Other numbers: plugin conventions.
               "max_base_candles":5,"validity_close":True,
               # Owner decision 1 Dec ("Defaults 6 candle"): broken-zone states with a 6-bar spring window.
               "spring_window_bars":6,
               # Pending the owner: whether a spring makes the zone active again. Until he decides it is a
               # flag only (the zone stays broken), so setups do not change.
               "spring_reactivates":False}
OWNER_ZONE_CHOICES = ("max_base_candles","validity_close","spring_window_bars")


def resample(rows, source_tf, target_tf, cutoff, sessions, *, include_tail=False):
    step, period = 60*MINUTES[source_tf],60*MINUTES[target_tf]
    bars = {b.t:b for b in closed_bars(rows,cutoff)}
    if step>=period:
        return []
    result = []
    previous = None
    for start,end in sessions:
        if end<=start or (previous is not None and start<previous):
            raise ValueError("Sessions must be chronological and non-overlapping")
        previous = end
        # Daily bars cover a full explicitly supplied session. Weekly bars
        # require a separately supplied completed calendar/week series.
        if target_tf=="1W":
            continue
        ends = [end] if target_tf=="1D" else range(start+period,end+1,period)
        ends = list(ends)
        if include_tail and target_tf!="1D" and (end-start)%period:
            ends.append(end)
        for close in ends:
            tail = target_tf!="1D" and (close-start)%period!=0
            first = start if target_tf=="1D" else (close-(close-start)%period if tail else close-period)
            if close>cutoff or (close-first)%step:
                continue
            parts = [bars.get(t) for t in range(first+step,close+1,step)]
            if not parts or any(b is None for b in parts):
                continue
            volume = None if any(b.volume is None for b in parts) else sum(b.volume for b in parts)
            result.append({"t":close,"open":parts[0].open,"high":max(b.high for b in parts),
                           "low":min(b.low for b in parts),"close":parts[-1].close,"volume":volume,
                           **({"partial":True} if tail else {})})
    return result


def discover(result, bars, *, lookback, minimum_clearance, indicator_gate):
    if lookback < 1:
        raise ValueError("Discovery lookback must be positive")
    if not bars or not result.get("evidence"):
        return None
    frame = result["evidence"].get(result["profile"][-1],{})
    closed = bars[-lookback:]
    bias = {"BULLISH":1,"BEARISH":-1}.get(result.get("bias"))
    for kind, broken, pivot in reversed(frame.get("internal",{}).get("events",[])):
        if kind not in ("MSS","CHoCH") or pivot.side!=bias or broken<closed[0].t:
            continue
        for row in reversed(frame.get("zones",[])):
            z = Zone(**row["zone"])
            if not row["active"] or z.side!=bias or bias*(pivot.price-z.distal)<=0:
                continue
            visits = [b for b in closed if z.confirmed<b.t<broken and
                      b.low<=z.high and b.high>=z.low and bias*(b.close-pivot.price)<=0]
            if visits:
                return {"side":bias,"zone":asdict(z),"visit":visits[-1].t,"level":pivot.price,
                        "minimum_clearance":minimum_clearance,"indicator_gate":indicator_gate}
    return None


def candle_chart(bars, filename, label, *, partial_times=(), extra_prices=()):
    from PIL import Image, ImageDraw, ImageFont

    bars = bars[-180:]
    if not bars:
        return None
    lo,hi = min(b.low for b in bars),max(b.high for b in bars)
    # Projected levels the chart must show (v0.9.1 Elliott engine view), so they are not cut off.
    lo,hi = min([lo,*extra_prices]),max([hi,*extra_prices])
    spread = hi-lo or max(abs(hi)*.001,1)
    lo,hi = lo-.06*spread,hi+.06*spread
    width,height = 1100,620
    plot = [48,64,988,552]
    x0,y0,x1,y1 = plot
    image = Image.new("RGB",(width,height),"#101826")
    d = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=15)
    d.text((48,23),label,fill="#e7eef8",font=font)
    def y(p):
        return round(y1-(p-lo)/(hi-lo)*(y1-y0))
    axis = [(lo+(hi-lo)*i/4,y(lo+(hi-lo)*i/4)) for i in range(5)]
    for price,py in axis:
        d.line((x0,py,x1,py),fill="#29374a")
        d.text((x1+10,py-6),f"{price:.2f}",fill="#acb8c8",font=font)
    coordinates = []
    for i,b in enumerate(bars):
        x = x0+round((i+.5)*(x1-x0)/len(bars))
        coordinates.append([b.t,x])
        color = "#2dd4a0" if b.close>=b.open else "#fb7185"
        if b.t in partial_times:
            color = "#eab308"
        half = max(1,min(6,(x1-x0)//(3*len(bars))))
        d.line((x,y(b.high),x,y(b.low)),fill=color)
        d.rectangle((x-half,min(y(b.open),y(b.close)),x+half,max(y(b.open),y(b.close))),fill=color)
    for i in sorted({0,len(bars)//2,len(bars)-1}):
        stamp = datetime.fromtimestamp(bars[i].t,timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M IST")
        d.text((min(coordinates[i][1],x1-110),y1+18),stamp,fill="#acb8c8",font=font)
    image.save(filename)
    return {"plot":plot,"time_axis":coordinates,"price_axis":axis}


def read_csv(config):
    with Path(config["file"]).open(newline="",encoding="utf-8-sig") as stream:
        rows = []
        for row in DictReader(stream):
            raw = row[config.get("time_column","t")]
            if raw.isdecimal():
                timestamp = int(raw)
            else:
                stamp = datetime.fromisoformat(raw)
                if stamp.tzinfo is None:
                    if not config.get("timezone"):
                        raise ValueError("Naive CSV timestamp requires timezone")
                    stamp = stamp.replace(tzinfo=ZoneInfo(config["timezone"]))
                timestamp = int(stamp.timestamp())
            timestamp += config.get("close_offset_seconds",0)
            values = {name:float(row[name]) for name in ("open","high","low","close")}
            if row.get("volume") not in (None,""):
                values["volume"] = float(row["volume"])
            rows.append({"t":timestamp,**values})
        return rows


def full_chart_items(result, tf, spec, bars):
    """The auto-chart builder on an OHLC chart: every zone state, swap levels, whole-chart structure,
    book projections and the setup, kept to the candles and prices this chart shows."""
    from auto_chart import build_items, fit_items
    times = [t for t,_ in spec["time_axis"]]
    lo,hi = spec["price_axis"][0][0],spec["price_axis"][-1][0]
    levels = []
    if tf == result.get("wave_timeframe"):
        levels = [dict(level,hypothesis=h) for h,key in (("PRIMARY","primary"),("ALTERNATE","alternate"))
                  for level in projections(result.get(key),tf,observed=bars)]
    items = build_items(result,result if result.get("setup_visit") else None,tf,times=times,price_lo=lo,
                        price_hi=hi,right_t=times[-1],wave_levels=levels,bars=[b for b in bars if b.t in set(times)])
    return fit_items(items,set(times),times[0])


def run(data, output, analyze):
    cutoff = data["as_of"]
    requested = data.get("plans") or {k:{"timeframes":v} for k,v in data.get("signal_profiles",PROFILES).items()}
    frames = {tf:list(rows) for tf,rows in data.get("ohlc",{}).items()}
    for tf, config in data.get("csv",{}).items():
        if tf in frames:
            raise ValueError(f"Duplicate OHLC inputs for {tf}")
        frames[tf] = read_csv(config)
    source = data.get("source_timeframe")
    if source and source in frames and data.get("sessions"):
        for tf in {tf for p in requested.values() for tf in p["timeframes"]}:
            if tf not in frames and tf in MINUTES:
                rows = resample(frames[source],source,tf,cutoff,data["sessions"])
                if rows:
                    frames[tf] = rows
    if data.get("auto_zone_policy",True):
        policy = {tf:dict(ZONE_POLICY) for tf in frames
                  if tf not in data.get("zones",{}) and tf not in data.get("atp_zone_settings",{})}
        policy.update(data.get("zone_policy",{}))
    else:
        policy = data.get("zone_policy",{})
    session_rows = data.get("sessions",[])
    technical = session_evidence(closed_bars(frames.get("1m",[]),cutoff),session_rows,
                                 data.get("opening_range_minutes",15))
    samples = dict(data.get("indicators",{}))
    if "15m" in frames and "15m" not in samples:
        samples["15m"] = rsi_samples(closed_bars(frames["15m"],cutoff),data.get("rsi_period",14))
    inputs = {**data,"ohlc":frames,"zone_policy":policy,"indicators":samples}
    plans = {}
    summaries = {}
    for name, config in requested.items():
        cfg = {**inputs,**config}
        cfg.pop("plans",None)
        preliminary = analyze(cfg)
        tf = config["timeframes"][-1]
        bars = closed_bars(frames.get(tf,[]),cutoff)
        if not cfg.get("setup"):
            setup = discover(preliminary,bars,lookback=data.get("discovery_bars",48),
                             minimum_clearance=data.get("minimum_clearance"),
                             indicator_gate=data.get("indicator_gates",{}).get(name,{}))
            if setup is not None:
                cfg["setup"] = setup
        plans[name] = {**config,"setup":cfg.get("setup")}
        summaries[name] = analyze(cfg)
    root = Path(output)
    root.mkdir(parents=True,exist_ok=True)
    charts = {}
    tails = []
    if source and source in frames and session_rows and "4H" in frames and "4H" not in data.get("ohlc",{}) and "4H" not in data.get("csv",{}):
        tails = [r for r in resample(frames[source],source,"4H",cutoff,session_rows,include_tail=True)
                 if r.pop("partial",False)]
    if tails:
        tail_path = root/"4H_session_tails.png"
        candle_chart(closed_bars(sorted(frames["4H"]+tails,key=lambda row:row["t"]),cutoff),
                     tail_path,f"{data.get('instrument','OHLC')} | 4H + partial session tails (yellow)",
                     partial_times={r["t"] for r in tails})
    for tf, rows in frames.items():
        if tf not in MINUTES:
            continue
        path = root/(tf+".png")
        coordinate_spec = candle_chart(closed_bars(rows,cutoff),path,f"{data.get('instrument','OHLC')} | {tf}")
        if coordinate_spec:
            charts[tf] = {"file":str(path),"coordinates":coordinate_spec}
    overlays = {}
    for name, result in summaries.items():
        views = {}
        for layer,tf in (("Elliott Wave",result["wave_timeframe"]),("Fibonacci",result["wave_timeframe"]),
                         ("Demand–Supply",result["profile"][-1]),("Market Structure",result["profile"][-1]),
                         ("Trade Setup",result["profile"][-1])):
            chart = charts.get(tf)
            if not chart:
                continue
            spec = chart["coordinates"]
            items = [item for item in full_chart_items(result,tf,spec,closed_bars(frames.get(tf,[]),cutoff))
                     if item["layer"]==layer]
            if not items:
                continue
            filename = root/(str(len(overlays))+"_"+layer.replace(" ","_")+".png")
            render(chart["file"],filename,{**spec,"layer":layer,"items":items,"omit_crowded_labels":True,"legend":"concepts"})
            from PIL import Image
            with Image.open(chart["file"]) as original,Image.open(filename) as marked:
                marked.load()
                if marked.size!=original.size:
                    raise ValueError("Export dimensions changed")
            views[layer] = str(filename)
        # v0.9.0: the Elliott engine view (M3-M7): counts, invalidation, M5 levels, clusters, channels,
        # triangle thrust and the book setups' structural levels, on the wave timeframe.
        chart = charts.get(result["wave_timeframe"])
        engine = result.get("elliott") or {}
        if chart and engine.get("primary"):
            from auto_chart import fit_items
            from ew_overlay import items as ew_items, key_prices, zoom_bars
            wave_bars = closed_bars(frames.get(result["wave_timeframe"],[]),cutoff)
            zoom = root/(f'{result["wave_timeframe"]}_ew_zoom_{name}.png')
            shown = zoom_bars(wave_bars,engine)
            spec = candle_chart(shown,zoom,
                                f'{data.get("instrument","OHLC")} | {result["wave_timeframe"]} | Elliott engine',
                                extra_prices=key_prices(engine,shown))
            chart = {"file":str(zoom),"coordinates":spec} if spec else chart
            spec = chart["coordinates"]
            times = [t for t,_ in spec["time_axis"]]
            from ew_overlay import a1_status
            marks = fit_items(ew_items(engine,spec,status=a1_status(result)),set(times),times[0])
            if marks:
                filename = root/(str(len(overlays))+"_Elliott_Engine.png")
                render(chart["file"],filename,{**spec,"layer":"Combined Analysis","items":marks,
                       "omit_crowded_labels":True,"legend":"concepts","reserve_last_bars":3})
                views["Elliott Engine"] = str(filename)
        overlays[name] = views
    additions = {}
    price_structure = {}
    for tf in ("5m","15m","30m","1H","4H","1D"):
        bars = closed_bars(frames.get(tf,[]),cutoff)
        if bars:
            tolerance = max(abs(bars[-1].close)*.0005,.01)
            price_structure[tf] = {"levels":swing_levels(bars,tolerance),
                                   "classical_patterns":double_turns(bars,tolerance),"trendlines":trendlines(bars)}
    confluence = {name:reversal_confluence(result["reversal_areas"],technical["gaps"],price_structure)
                  for name,result in summaries.items()}
    for name,tf,wanted in (("Master","15m","Combined Analysis"),("Fibonacci_Gaps_PRZ","1H","Combined Analysis")):
        if tf not in charts:
            continue
        chart = charts[tf]
        spec = chart["coordinates"]
        bars = closed_bars(frames[tf],cutoff)
        sr = sorted(swing_levels(bars,max(abs(bars[-1].close)*.0005,.01)),
                    key=lambda v:abs(v["price"]-bars[-1].close))[:4]
        inputs_sr = [{**v,"label":f'{"Resistance" if v["role"]=="R" else "Support"} x{v["touches"]}'} for v in sr]
        added = chart_levels(spec,technical,technical["levels"]+inputs_sr,"Market Structure",gaps=True)
        visible = {t for t,_ in spec["time_axis"]}
        for line in price_structure[tf]["trendlines"]:
            if all(t in visible for t,_ in line["points"]):
                added.append({"layer":"Market Structure","shape":"line","points":line["points"],"label":line["label"]})
        if name=="Fibonacci_Gaps_PRZ":
            res = next((r for r in summaries.values() if r["wave_timeframe"]==tf),None)
            if res:
                added.extend(i for i in evidence_items(res,tf,spec) if i["layer"]=="Fibonacci")
        output_path = root/(name+".png")
        render(chart["file"],output_path,{**spec,"layer":wanted,"items":added,
               "omit_crowded_labels":True})
        additions[name]=str(output_path)
    watches = {}
    records = scan({**inputs,"plans":plans},analyze)
    seen_watches = {}
    # The user's own setting only; unset means no R:R filter anywhere (OWNER_RULES C.3).
    minimum_rr = data.get("minimum_reward_risk")
    # Owner decision (1 Dec): "1 risk reward 1:3" - exit of a trade with no opposing zone ahead.
    no_target_rr = data.get("no_target_reward_risk",3)
    if no_target_rr is not None and no_target_rr<=0:
        raise ValueError("No-target reward/risk must be positive")
    if minimum_rr is not None and minimum_rr<=0:
        raise ValueError("Minimum reward/risk must be positive")
    for name in ("INTRADAY","SWING","SHORT_SWING"):
        if name not in summaries:
            continue
        result = summaries[name]
        available = conditional_watches(result)
        if name=="INTRADAY":
            frames_ev = result["evidence"]
            one = summaries.get("SCALPING",{}).get("evidence",{}).get("1m",{})
            parents = [r["zone"] for r in frames_ev.get("15m",{}).get("zones",[]) if r["active"]]
            children = [r["zone"] for r in one.get("zones",[]) if r["active"]]
            adjusted = []
            for watch in available:
                w = nested_execution(watch,parents,children,one.get("price",0))
                if w["stop"] is not None:
                    side = w["side"]
                    z = w["zone"]
                    edge = z["high"] if side==1 else z["low"]
                    atr = one.get("momentum",{}).get("atr_sma")
                    pivot = next((p for tag,p in reversed(one.get("internal",{}).get("swings",[]))
                                  if tag==("LH" if side==1 else "HL") and p.known>=z["confirmed"]
                                  and atr and 0<side*(p.price-edge)<=2*atr),None)
                    if pivot:
                        w.update(trigger=pivot.price,retest=pivot.price)
                adjusted.append(w)
            available = adjusted
        approved = []
        target_frame = (one if name=="INTRADAY" else result["evidence"].get(result["profile"][-1],{}))
        atr = target_frame.get("momentum",{}).get("atr_sma") or 0
        for watch in available:
            opposite = [z["zone"] for z in target_frame.get("zones",[])
                        if z["active"] and z["zone"]["side"]==-watch["side"]]
            watch = qualify_watch(watch,opposite,minimum_rr,max(.05,.1*atr),no_target_rr)
            key = (name=="INTRADAY",watch["side"],watch["zone"]["confirmed"],watch["zone"]["low"],
                   watch["zone"]["high"],watch["trigger"],watch["stop"])
            if key in seen_watches:
                seen_watches[key]["profiles"].append(name)
            else:
                watch["profiles"] = [name]
                seen_watches[key] = watch
                approved.append(watch)
        available = approved
        watches[name] = approved
        tf = result["profile"][-1]
        chart = charts.get(tf)
        if chart is None:
            continue
        spec = chart["coordinates"]
        grid = [t for t,_ in spec["time_axis"]]
        low,high = spec["price_axis"][0][0],spec["price_axis"][-1][0]
        marks = []
        for watch in available:
            z = watch["zone"]
            side = watch["side"]
            label = "L" if side==1 else "S"
            signal = to_signal(inputs,result,name,("ZONE_WATCH",side,z["confirmed"],watch["stop"]))
            signal["record_type"] = "TRADE_OPPORTUNITY"
            signal["conditional_plan"] = watch
            if watch["quality"]=="REJECTED":
                signal["grade"] = "REJECTED"
                signal["blocking_reasons"].append(watch["quality_reason"])
            records.append(signal)
            start = next((t for t in grid if t>=z["confirmed"]),None)
            if start is None:
                continue
            a,b = max(low,z["low"]),min(high,z["high"])
            if a<b:
                marks.append({"layer":"Trade Setup","shape":"zone","style":"Demand" if side==1 else "Supply",
                              "points":[(start,a),(grid[-1],b)],"label":f'{label} {"REJ" if watch["quality"]=="REJECTED" else "WAIT"}'})
            for tag,value in (("BR/RT",watch["trigger"]),("SL",watch["stop"]),
                              *((f"T{i}",t["price"]) for i,t in enumerate(watch["targets"],1))):
                if value is not None and low<=value<=high:
                    marks.append({"layer":"Trade Setup","shape":"line","projected":True,
                                  "points":[(start,value),(grid[-1],value)],"label":f"{label} {tag} {value:,.2f}"})
        filename = root/(name+"_Opportunity.png")
        marks.insert(0,{"layer":"Trade Setup","points":[(grid[0],low+(high-low)*.94)],
                        "label":name+" | WAIT / conditional"})
        render(chart["file"],filename,{**spec,"layer":"Trade Setup","items":marks,"omit_crowded_labels":True,"legend":"concepts"})
        additions[name] = str(filename)
    momentum = next((r["evidence"]["15m"]["momentum"] for r in summaries.values()
                     if "15m" in r["evidence"]),None)
    if momentum and len(samples.get("15m",[]))>=2:
        path = root/"RSI_15m_Momentum.png"
        momentum_chart(path,samples["15m"],momentum,f"{data.get('instrument','OHLC')} | 15m RSI / ATR")
        additions["Momentum"] = str(path)
        if "15m" in charts:
            chart = charts["15m"]
            sync = root/"Price_RSI_15m.png"
            synchronized_momentum(chart["file"],sync,chart["coordinates"],samples["15m"],momentum)
            additions["SynchronizedMomentum"] = str(sync)
    intraday = summaries.get("INTRADAY",{})
    one_minute = summaries.get("SCALPING",{}).get("evidence",{}).get("1m",{})
    models = structural_models(closed_bars(frames.get("1m",[]),cutoff),one_minute,
                               technical["gaps"],intraday.get("primary"),session_rows,cutoff,
                               minimum_rr,intraday.get("bias"),
                               lookback_bars=data.get("structure_model_lookback_bars",375),
                               expiry_bars=data.get("structure_model_expiry_bars"),no_target_rr=no_target_rr)
    all_projections = []
    advanced = []
    for category in ("INTRADAY","SWING"):
        result = summaries.get(category)
        levels = []
        if result:
            tf = result["wave_timeframe"]
            bars = closed_bars(frames.get(tf,[]),cutoff)
            levels = [dict(p,hypothesis=label,profile=category)
                      for label,key in (("PRIMARY","primary"),("ALTERNATE","alternate"))
                      for p in projections(result.get(key),tf,observed=bars)]
            all_projections.extend(levels)
        for side,direction in ((1,"LONG"),(-1,"SHORT")):
            watch = next((w for w in watches.get(category,[]) if w["side"]==side),None)
            missing = list(result["evidence"]["mtf"]["missing"]) if result else ["Profile OHLC"]
            if category=="SWING" and not any(tf in frames for tf in ("1D","4H")):
                missing.append("Daily/4H")
            zone_raw = watch.get("zone") if watch and not missing else None
            zone = {"price_range":[zone_raw["low"],zone_raw["high"]],
                    "timeframe":"1m" if watch.get("refinement_status")=="NESTED_15M_5M_1M"
                                else result["profile"][-1],
                    "source":zone_raw} if zone_raw else None
            if not zone:
                missing.append("Supported setup zone")
            targets = [] if not watch or not zone else watch.get("targets",[])
            stop = watch.get("stop") if watch and zone else None
            trigger = watch.get("trigger") if watch and zone else None
            if trigger is None:
                missing.append("Frozen execution trigger")
            # Owner decision (1 Dec): a qualified watch with no opposing zone ahead is a stop-loss
            # trade with no target; only a missing watch/zone still counts as missing evidence.
            stop_loss_only = bool(watch and zone and not targets and watch.get("quality")!="REJECTED")
            if not targets and not stop_loss_only:
                missing.append("Validated opposing zone / clearance")
            if watch and watch.get("quality")=="REJECTED":
                missing.append(watch["quality_reason"])
            used = result.get("primary") if result and not result["evidence"]["mtf"]["missing"] else None
            # Planned candidate data cannot award confirmation. Only the
            # existing OHLC setup engine can attest an eligible entry.
            confirmed = bool(result and result.get("a1") and result.get("trade_plan")
                             and result["trade_plan"]["side"]==side and not missing
                             and (not targets or minimum_rr is None or targets[0]["reward_risk"]>=minimum_rr))
            expires = watch.get("expiry") if watch else None
            facts = []
            same_side = result and result.get("trade_plan") and result["trade_plan"]["side"]==side
            if same_side:
                for when,event in ((result.get("setup_visit"),"ZONE_TOUCHED"),
                                   (result["evidence"].get("trigger_break_at"),"CLOSED_BREAK"),
                                   (result.get("retest_at") if confirmed else None,"CLOSED_RETEST")):
                    if when is not None:
                        facts.append((when,event))
                if result["status"]=="INVALIDATED":
                    facts.append((cutoff,"INVALIDATED"))
            state,events = lifecycle(facts,expires=expires,cutoff=cutoff)
            opposing_zone = None
            clearance = None
            if targets and trigger is not None:
                clearance = side*(targets[0]["price"]-trigger)
                opposing_zone = targets[0]["price"]
            plan = {"category":category,"direction":direction,
                    "wave_scenario":used["pattern"] if used else None,
                    "wave_timeframe":result["wave_timeframe"] if used else None,
                    "planned_area":planned_area(zone,[p for p in levels
                      if p["wave_role"] in ("C","2","4") and
                      ((p["anchors"][1][1]<p["anchors"][0][1])==(side==1) if p["wave_role"]=="C" else
                       (p["anchors"][1][1]>p["anchors"][0][1])==(side==1))],direction),
                    "reference_level":trigger,"trigger":trigger,
                    "wave_invalidation":used.get("invalidation") if used else None,"zone_invalidation":stop,
                    "opposing_zone":opposing_zone,"clearance":clearance,
                    "stop":stop,"entry":result["entry_price"] if state=="CONFIRMED" else None,
                    "targets":[dict(t,source="Opposing zone edge") for t in targets],
                    "reward_risk":targets[0]["reward_risk"] if targets else None,
                    "expiry":expires,"lifecycle_events":events,
                    "lifecycle":state,"missing":missing,
                    "confirmation_rule":("पात्र zone मध्ये pullback, स्थानिक lower high वर बंद break आणि नंतर त्याच पातळीवर bullish retest close."
                                         if side==1 else "पात्र zone मध्ये pullback, स्थानिक higher low खाली बंद break आणि नंतर त्याच पातळीवर bearish retest close."),
                    "execution_eligible":False}
            profile = result["profile"] if result else ()
            execution = profile[-1] if profile else None
            plan["status"] = "SETUP_CONFIRMED" if state=="CONFIRMED" else "WAIT"
            plan["timeframes"] = {"context":"/".join(profile[:-2]) or None,
                                  "setup":profile[-2] if len(profile)>1 else None,"execution":execution}
            plan["execution_timeframe"] = execution
            plan["watch_area"] = ({"range":zone["price_range"],"kind":"ZONE","timeframe":zone["timeframe"],
                                   "approximate":False,"source":"OHLC_ZONE"} if zone else None)
            pivot = "lower high" if side==1 else "higher low"
            plan["trigger_rule"] = (f"Pullback into the watch area, then a closed {execution} candle "
                                    f'{"above" if side==1 else "below"} the local {pivot}, then a LATER '
                                    f'{"bullish" if side==1 else "bearish"} {execution} close on the retest of that same level.')
            if trigger is None:
                plan["trigger_status"] = f"Pending: no frozen {execution} {pivot} for this plan"
            plan["trade_clearance"] = ({"status":"MEASURED","value":clearance,"basis":"TRIGGER_LEVEL",
                                        "opposing_level":opposing_zone} if clearance is not None else
                                       {"status":"PENDING","value":None,"reason":"No frozen trigger and validated opposing zone"})
            advanced.append(plan)
    user_policy = data.get("zone_policy",{})
    settings = {
        # OR-3: every number says where it came from. Plugin conventions are not book rules.
        "zone_policy":{tf:{"source":"USER" if tf in user_policy else "PLUGIN_CONVENTION",
                           "owner_decision_keys":[k for k in OWNER_ZONE_CHOICES
                                                  if tf not in user_policy or k not in user_policy[tf]],**values}
                       for tf,values in sorted(policy.items())},
        "minimum_reward_risk":minimum_rr if minimum_rr is not None else "NOT_SET",
        "minimum_clearance":data.get("minimum_clearance","NOT_SET"),
        "no_target_reward_risk":{"value":no_target_rr,
            "source":"USER" if "no_target_reward_risk" in data else "OWNER_DECISION_1_DEC"},
        "structure_model_lookback_bars":{"value":data.get("structure_model_lookback_bars",375),
            "source":"USER" if "structure_model_lookback_bars" in data else "PLUGIN_CONVENTION"},
        "structure_model_expiry_bars":data.get("structure_model_expiry_bars","NOT_SET"),
        # Owner decision (1 Dec): "fib_fit_tolerance 0.05 ani cluster_tolerance 8% set kar".
        **{key:{"value":(data.get("ew_policy") or {}).get(key,default),
                "source":"USER" if key in (data.get("ew_policy") or {}) else "OWNER_DECISION_1_DEC"}
           for key,default in (("fib_fit_tolerance",.05),("cluster_tolerance",.08))},
    }
    (root/"Advance_Plans_MR.md").write_text(marathi_report(data.get("instrument","OHLC"),
                                                           all_projections,advanced,approximate=False,
                                                           settings=settings,
                                                           engines={n:r.get("elliott") for n,r in summaries.items()}),
                                            encoding="utf-8")
    source_rows = frames.get(source,[]) if source else frames
    digest = sha256(json.dumps(source_rows,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"advance_plans":advanced,"wave_projections":all_projections,"settings":settings,"provenance":{"strategy_version":"0.11.0","input_sha256":digest,
                           "runtime":"scripts/analyze.py --ohlc-output","cutoff":cutoff,
                           "plugin_release":data.get("verified_plugin_release")},
            "charts":charts,"technical_views":additions,"session_evidence":technical,
            "execution_models":models,"partial_4h_tails":tails,"reversal_confluence":confluence,"conditional_watches":watches,"price_structure":price_structure,"overlays":overlays,"analysis":summaries,
            "signals":validate_signals(records)}
