"""JSON entry point for the existing AMW A1 chart analysis skill."""
import argparse
import sys
from dataclasses import asdict
import json
from datetime import datetime, timezone
from pathlib import Path

from market import (PROFILES, Zone, closed_bars, pivots, alternating, structure,
                    zone_candidates, zone_state, opposing, pullback, fibonacci, clusters,
                    indicator_evidence)
from overlay import render, evidence_items
from waves import Result, validate
from intelligence import wave_evidence, price_action, refinement, reversal_areas, trade_plan


def wave_candidates(bars, swings, cutoff, options):
    by_time = {b.t: b for b in bars}
    result = []
    explicit = options.get("hypotheses")
    if explicit is None:
        explicit = []
        for end in range(max(1,len(swings)-2),len(swings)+1):
            for size, patterns in ((4,("zigzag","flat")),(6,("impulse","leading","ending","triangle","truncated"))):
                if end>=size:
                    window = swings[end-size:end]
                    for pattern in patterns:
                        explicit.append({"pattern":pattern,"anchors":[[p.t,p.price,p.known] for p in window]})
    internal = list(pivots(bars, options.get("internal_wave_pivot_width", 1)))
    for item in explicit:
        anchors = item["anchors"]
        if not anchors or any(t>known or known>cutoff for t,_,known in anchors):
            continue
        if bars and any(t not in by_time or price not in (by_time[t].low,by_time[t].high)
                        or known not in by_time for t,price,known in anchors):
            raise ValueError("Wave anchor must match an available candle extreme and confirmation")
        if bars and item.get("complete") and any(
            (t,price,known) not in options["_confirmed_pivots"] for t,price,known in anchors
        ):
            raise ValueError("Completed hypotheses require confirmed pivots")
        times,prices,known = zip(*anchors)
        def validate_child(child):
            nested = dict(child)
            pattern = nested.pop("pattern")
            prices = nested.pop("prices")
            if "children" in nested:
                nested["children"] = [validate_child(c) for c in nested["children"]]
            return validate(pattern,prices,**nested)

        children = item.get("children")
        result_count = validate(item["pattern"],prices,times=times,
                                subdivisions=item.get("subdivisions"),position=item.get("position"),
                                forms=item.get("forms"),
                                complete=bool(bars and item.get("complete", False)),
                                **options.get("wave_policy",{}),
                                children=None if children is None or not bars else [validate_child(c) for c in children])
        legs = wave_evidence(anchors, [p for p in internal if p.known <= max(known)],
                             item["pattern"],options.get("wave_policy",{}))
        result.append({"internal_waves":legs,**asdict(result_count),"status":result_count.status,"anchors":anchors,
                       "detected_at":max(known),"degree":item.get("degree"),
                       "next_bias":item.get("next_bias"),"invalidation":item.get("invalidation"),
                       "current_wave":item.get("current_wave")})
    # Guidelines that were mandatory rules before v0.5.0 keep their ranking weight: MET still
    # supports a count, and a deviating count ranks below every non-deviating one (it used to FAIL).
    # Newer informational guidelines carry no ranking weight, so the primary choice is unchanged.
    former_rules = ("flat_B_at_least_flat_min","wave_4_overlaps_wave_1")
    return sorted(result,key=lambda x:(
        x["status"]==Result.PASS,
        x["status"]!=Result.FAIL,
        -sum(x["guidelines"].get(g)=="DEVIATES" for g in former_rules),
        sum(s==Result.PASS for s in x["rules"].values())+sum(x["guidelines"].get(g)=="MET" for g in former_rules),
        x["detected_at"]),reverse=True)


def m5_levels(count, timeframe):
    """M5 levels for the next leg of a count, in the analyzer's level shape (anchors as (t, price))."""
    from ew_engine import base_pattern, count_levels
    anchors = [(t,p) for t,p,_ in count["anchors"]]
    if len(anchors) < 2 or anchors[0][1] == anchors[1][1]:
        return []
    when = {p:t for t,p in reversed(anchors)}                  # anchor price -> its time
    d = 1 if anchors[1][1] > anchors[0][1] else -1
    out = []
    for lv in count_levels({"pattern":base_pattern(count["pattern"]),"subtype":count["pattern"],
                            "direction":d,"anchors":count["anchors"]}):
        used = tuple((when.get(v,anchors[-1][0]),v) for _,v in lv["anchors"])
        out.append({"name":lv["name"],"ratio":lv["ratio"],"price":lv["price"],"formula":lv["formula"],
                    "anchors":used,"timeframe":timeframe,"swing":tuple(sorted({t for t,_ in used})),
                    "role":lv["role"],"source":lv["source"],**({"condition":lv["condition"]} if "condition" in lv else {})})
    return out


def ew_run(bars, data, cutoff):
    """M1-M10 engine output (context only; never changes the A1 status)."""
    from ew_engine import run
    try:
        return run(bars,data,cutoff)
    except ValueError as error:
        return {"error":str(error),"execution_eligible":False}


def anchor_momentum(count, samples):
    """EW-12 evidence only: RSI at the matched anchors (impulse P3 vs P5, zigzag/flat A vs C end).
    RSI divergence is the owner's indicator; it never changes a count or a gate here."""
    anchors = count["anchors"]
    pair = (3,5) if len(anchors)==6 else (1,3) if len(anchors)==4 else None
    if pair is None:
        return {"status":"NOT_APPLICABLE"}
    (t1,p1,_),(t2,p2,_) = anchors[pair[0]],anchors[pair[1]]
    r1,r2 = samples.get(t1),samples.get(t2)
    if r1 is None or r2 is None:
        return {"status":"UNAVAILABLE","anchors":[t1,t2],"reason":"No RSI sample at both anchors on the wave timeframe"}
    side = 1 if p2>p1 else -1 if p2<p1 else 0
    diverges = side!=0 and side*(r2-r1)<0
    return {"status":"DIVERGENCE" if diverges else "NO_DIVERGENCE","anchors":[t1,t2],"prices":[p1,p2],"rsi":[r1,r2]}


def analyze(data):
    if "plans" in data:
        base = {k:v for k,v in data.items() if k not in ("plans","setup","overlay","overlays")}
        return {"plans":{name:analyze({**base,**plan})
                         for name,plan in data["plans"].items()}}
    if "screenshot" in data:
        return screenshot_analysis(data)
    cutoff = data["as_of"]
    profile = tuple(data.get("timeframes") or PROFILES[data.get("profile","intraday")])
    if not profile or len(set(profile)) != len(profile):
        raise ValueError("Provide a nonempty profile with unique timeframes")
    evidence = {}
    zones = []
    momentum = None
    all_bars = {}
    for tf in profile:
        bars = closed_bars(data.get("ohlc",{}).get(tf,[]),cutoff)
        all_bars[tf] = bars
        if not bars:
            continue
        internal = list(pivots(bars,data.get("pivot_width",2)))
        external = list(pivots(bars,data.get("external_pivot_width",5)))
        evidence[tf] = {"price":bars[-1].close,"last_closed":bars[-1].t,
                        "internal":structure(bars,internal),"external":structure(bars,external)}
        evidence[tf]["momentum"] = indicator_evidence(
            bars,internal,data.get("indicators",{}).get(tf,[]))
        evidence[tf]["liquidity"] = price_action(bars,internal)
        evidence[tf]["gaps"] = [
            {"at":b.t,"bounds":bounds,"filled_at":next(
                (c.t for c in bars[i+1:] if (c.low<=bounds[0] if up else c.high>=bounds[1])),None)}
            for i,(a,b) in enumerate(zip(bars,bars[1:]),1)
            if (up := b.low>a.high) or b.high<a.low
            for bounds in [(a.high,b.low) if up else (b.high,a.low)]
        ]
        policy = data.get("zone_policy",{}).get(tf)
        upstream = data.get("atp_zone_settings",{}).get(tf)
        supplied = data.get("zones",{}).get(tf)
        if sum(x is not None for x in (upstream,policy,supplied))>1:
            raise ValueError(f"Multiple zone policies for {tf}")
        candidates = None
        if upstream is not None:
            from atp_adapter import atp_zones
            candidates = atp_zones(bars,upstream)
        elif supplied is not None:
            candidates = (Zone(**row) for row in supplied if row["confirmed"]<=cutoff)
        spring_window = (policy or {}).get("spring_window_bars")
        spring_reactivates = (policy or {}).get("spring_reactivates",False)
        if policy is not None:
            policy = {k:v for k,v in policy.items() if k not in ("spring_window_bars","spring_reactivates")}
        if policy is not None and candidates is None:
            candidates = zone_candidates(bars,**policy)
        if candidates is not None:
            available = {b.t for b in bars}
            found = [(z,zone_state(z,bars,spring_window,spring_reactivates)) for z in candidates if z.confirmed in available]
            evidence[tf]["zones"] = [{"zone":asdict(z),**state} for z,state in found]
            zones.extend((tf,z) for z,state in found if state["active"])
            # P3b: a confirmed flip is a swap level on the other side - an opposing level for clearance
            # and targets only (never a setup zone; discover() reads the evidence rows above).
            zones.extend((tf,Zone(-z.side,z.low,z.high,z.formed,state["reversal_at"],"SWAP_"+z.pattern,
                                  z.plotting,z.leg_in,z.base,z.departure))
                         for z,state in found if state.get("reversal_at") and spring_window is not None)
    momentum = evidence.get(profile[-1],{}).get("momentum")
    wave_tf = data.get("wave_timeframe",profile[0])
    wave_bars = closed_bars(data.get("ohlc",{}).get(wave_tf,[]),cutoff)
    wave_pivots = list(pivots(wave_bars,data.get("pivot_width",2)))
    wave_options = dict(data)
    wave_options["_confirmed_pivots"] = {
        (p.t,p.price,p.known) for p in wave_pivots + list(pivots(wave_bars,data.get("external_pivot_width",5)))
    }
    counts = wave_candidates(wave_bars,alternating(wave_pivots),cutoff,wave_options)
    good = [c for c in counts if c["status"]!=Result.FAIL]
    momentum_samples = {s["t"]:s["rsi"] for s in data.get("indicators",{}).get(wave_tf,[])
                        if isinstance(s.get("rsi"),(int,float)) and s.get("known",s["t"])<=cutoff}
    for c in good:
        c["momentum_at_anchors"] = anchor_momentum(c,momentum_samples)
    primary = next(iter(good),None)
    # Review H1: the alternate is the best non-FAIL count that differs from the primary (book: the contingency plan).
    alternate = next((c for c in good[1:]
                      if (c["pattern"],c["anchors"])!=(primary["pattern"],primary["anchors"])),None)
    conflict = {c["next_bias"] for c in good if c["status"]==Result.PASS} >= {"BULLISH","BEARISH"}
    bias = evidence.get(profile[0],{}).get("external",{}).get("bias","NEUTRAL")
    intermediate_biases = {evidence[t]["external"]["bias"] for t in profile[:-1] if t in evidence}
    mtf_conflict = intermediate_biases >= {"BULLISH","BEARISH"}
    evidence["mtf"] = {"missing":[t for t in profile if t not in evidence],
                       "conflict":mtf_conflict,"count_conflict":conflict}
    status = "WAIT"
    setup = data.get("setup")
    clearance = None
    trigger = None
    invalidation = None
    nearest = None
    signal_at = None
    entry_price = None
    support = None
    levels = []
    if primary and wave_bars:
        # M5 (ew_fib) replaces the old global-ratio Fibonacci groups: per-wave book ratio sets only.
        levels = m5_levels(primary,wave_tf)
    if not setup and zones and bias in ("BULLISH","BEARISH") and all_bars[profile[-1]]:
        side = 1 if bias=="BULLISH" else -1
        price = all_bars[profile[-1]][-1].close
        clearance, near = opposing(side,price,[z for _,z in zones])
        if near:
            nearest = asdict(near)
        _, near_support = opposing(-side,price,[z for _,z in zones])
        support = asdict(near_support) if near_support else None
    if setup and all_bars[profile[-1]]:
        tf = profile[-1]
        bars = all_bars[tf]
        side = setup["side"]
        expected = "BULLISH" if side==1 else "BEARISH"
        z = Zone(**setup["zone"])
        support = asdict(z) if z.confirmed<=cutoff else None
        if support is not None:
            invalidation = z.distal
        opposing_zones = [area for _,area in zones]
        clearance, nearest = opposing(side,bars[-1].close,opposing_zones)
        if nearest:
            nearest = asdict(nearest)
        # Owner decision (1 Dec): no opposing zone ahead = trade with the structural stop and no
        # target. Unlimited room passes the clearance gate; the reported clearance stays None.
        open_room = nearest is None
        intermediate = [evidence[t]["external"]["bias"] for t in profile[:-1] if t in evidence]
        mixed = any(n not in ("NEUTRAL",expected) for n in intermediate)
        context = (Result.PASS if bias==expected and not mixed and len(intermediate)==len(profile)-1
                   else Result.PENDING)
        events = evidence[tf]["internal"]["events"]
        shifts = {t for kind,t,p in events if p.side==side and t>setup["visit"] and
                  kind in {"MSS","CHoCH"} and p.price==setup["level"]}
        shift = Result.PASS if shifts else Result.PENDING
        indicator = setup.get("indicator_gate") or {}
        indicator_result = (Result(indicator["status"]) if
                            setup["visit"]<=indicator.get("known",float("inf"))<=cutoff else Result.PENDING)
        zone_coverage = all(t in evidence and "zones" in evidence[t] for t in profile)
        if support is not None and any(Zone(**row["zone"])==z for row in evidence[tf].get("zones",[])):
            status, broke, trigger = pullback(bars,side,z,setup["level"],setup["visit"],context=context,
                                             shift=shift,count_conflict=conflict,
                                             clearance=(float("inf") if open_room else clearance) if zone_coverage else None,
                                             minimum=setup.get("minimum_clearance"),indicator_gate=indicator_result,
                                             shift_times=shifts)
            evidence["trigger_break_at"] = broke
            if status=="SETUP_CONFIRMED":
                signal_at = max(trigger,indicator["known"],*(evidence[t]["last_closed"] for t in profile))
                entry_price = next((b.close for b in bars if b.t==signal_at),None)
    refinements = refinement(zones,profile,evidence,data.get("zone_width_limits_atr",{}))
    if status=="SETUP_CONFIRMED":
        area = next((r for r in refinements if r["timeframe"]==profile[-1] and
                     asdict(r["zone"])==support),None)
        if area and area["width_status"]=="WIDE":
            status,signal_at,entry_price = "WAIT",None,None
            evidence["execution_gate"] = "EXECUTION_ZONE_TOO_WIDE"
    fib_clusters = clusters(levels,data["fib_cluster_tolerance"]) if "fib_cluster_tolerance" in data else []
    elliott = ew_run(wave_bars,data,cutoff)
    return {"instrument":data.get("instrument"),"exchange":data.get("exchange"),"as_of":cutoff,
            "refinement":refinements,
            "reversal_areas":reversal_areas(fib_clusters,zones),
            "trade_plan":trade_plan(setup,status,entry_price,zones,nearest,data.get("no_target_reward_risk",3)),
            "profile":profile,"evidence":evidence,"counts":counts,"primary":primary,"alternate":alternate,
            "bias":bias,"status":status,"clearance":clearance,"nearest_opposing":nearest,
            "clearance_status":("NO_OPPOSING_ZONE_AHEAD" if setup and all_bars[profile[-1]] and nearest is None
                                else "MEASURED" if clearance is not None else None),
            "support":support,"signal_at":signal_at,
            "retest_at":trigger,"invalidation":invalidation,"fibonacci":levels,
            "wave_timeframe":wave_tf,"entry_price":entry_price,"setup_visit":setup["visit"] if setup else None,
            "prz":fib_clusters,"elliott":elliott,
            "momentum":momentum,"a1":status=="SETUP_CONFIRMED"}


def commentary(result):
    if "plans" in result:
        return "\n\n".join(f"## {name}\n\n{commentary(plan)}" for name,plan in result["plans"].items())
    def display(value):
        return "N/A" if value is None else str(value)

    primary = result["primary"] or {}
    alternate = result["alternate"] or {}
    areas = {z["side"]:f'{z["low"]}–{z["high"]}' for z in
             [result["support"],result["nearest_opposing"]] if z}
    momentum = result.get("momentum") or {}
    as_of = result["as_of"]
    if as_of is not None:
        as_of = datetime.fromtimestamp(as_of,timezone.utc).isoformat()
    blocks = {
        "Instrument":" / ".join(display(result[k]) for k in ("instrument","exchange")),
        "Timeframe / As-of": f'{" → ".join(result["profile"])} / {display(as_of)}',
        "Trend":result["bias"],"Elliott Pattern":primary.get("pattern","").replace("flat_family_subtype_provisional","FLAT FAMILY — SUBTYPE PROVISIONAL") or None,
        "Current Wave":primary.get("current_wave"),
        "Pattern Status": ("Confirmed" if primary.get("status")==Result.PASS else "Provisional") if primary else None,
        "Alternate Count":alternate.get("pattern"),"Demand Zone":areas.get(1),"Supply Zone":areas.get(-1),
        "Potential Reversal Zone": ([f'{min(x["price"] for x in c):.2f}–{max(x["price"] for x in c):.2f}'
                                     for c in result["prz"]] or None),
        "RSI / Momentum":(", ".join(f"{k} {momentum[k]:.2f}" for k in
                             ("rsi","relative_volume","atr_sma") if isinstance(momentum.get(k),(int,float))) or None),"Trade Bias":result["bias"],"Trade Status":result["status"],
        "Entry Confirmation":"Closed directional retest" if result["retest_at"] else None,
        "Invalidation / Structural SL":result["invalidation"],"Target 1 / Target 2 / Target 3": [t["price"] for t in (result.get("trade_plan") or {}).get("targets",[])] or None,
        "Opposing Zone Clearance":result["clearance"],"A1 Eligibility":"A1" if result["a1"] else "प्रलंबित किंवा अपात्र",
    }
    status = result["status"]
    message = (f'चार्टमधील उपलब्ध पुराव्यानुसार दिशा {result["bias"]} आहे आणि सध्याचा निर्णय {status} आहे. '
               f'Wave count {display(primary.get("pattern"))} आणि जवळचे सक्रिय क्षेत्र '
               f'{display(areas.get(-1) or areas.get(1))} आहे. ')
    if result.get("screenshot"):
        measure = primary.get("b_retracement")
        if measure is not None and primary.get("pattern")=="flat_family_subtype_provisional":
            message = f"या चार्टवरील निवडलेल्या swings वर B चे retracement अंदाजे {measure:.1%} आहे. "
            if any(c["pattern"]=="zigzag" and c["rules"].get("B_retracement")==Result.FAIL
                   and c["pixel_anchors"][:3]==primary["pixel_anchors"][:3] for c in result["counts"]):
                message += "या anchors वर Zigzag बाद होतो. "
            message += ("Flat family शक्य आहे. C च्या अंतर्गत उपलहरी आणि समाप्तीची पुष्टी आवश्यक आहे. "
                        "Closed-candle structure break आणि directional retest पडताळेपर्यंत WAIT.")
    elif status=="SETUP_CONFIRMED":
        message += ("स्थानिक structure break नंतरची directional retest candle बंद झाली आहे. "
                    "पुढील opposing zone पर्यंतची जागा आणि संरचनात्मक invalidation वरील नोंदीत तपासा.")
    elif status=="INVALIDATED":
        message += ("बंद भावाने ठरवलेली संरचनात्मक मर्यादा भेदली आहे. पुढील दिशेसाठी नवीन swing "
                    "आणि त्याचा स्वतंत्र pullback, structure break आणि बंद retest यांचा पुरावा आवश्यक आहे.")
    else:
        message += ("पुढील हालचालीसाठी संबंधित स्थानिक स्तराचा closed-candle break आणि त्यानंतरची "
                    "दिशात्मक retest candle तपासा. अपेक्षित पुष्टी व opposing zone पर्यंतची पुरेशी जागा दिसेपर्यंत थांबा.")
    lines = [f"**{label}** {display(value)}" for label,value in blocks.items()]
    return "\n\n".join(lines+[f"**संक्षिप्त टिप्पणी** {message}"])


def screenshot_analysis(data):
    from overlay import screenshot_counts

    screen = data["screenshot"]
    counts = screenshot_counts(screen["plot"],screen["price_axis"],screen.get("candidates",[]),screen.get("scale","linear"))
    good = [c for c in counts if c["status"]!=Result.FAIL]
    return {"instrument":data.get("instrument"),"exchange":data.get("exchange"),"as_of":data.get("as_of"),
            "profile":tuple(data.get("timeframes",["N/A"])),"screenshot":True,"counts":counts,
            "primary":next(iter(good),None),"alternate":None,"support":None,"nearest_opposing":None,
            "bias":"NEUTRAL","status":"WAIT","clearance":None,"invalidation":None,"retest_at":None,
            "prz":[],"a1":False}


def replay(data, cutoffs):
    first_confirmation = None
    first_entry_price = None
    for cutoff in sorted(set(cutoffs)):
        snapshot = analyze({**data,"as_of":cutoff})
        if first_confirmation is None and snapshot["status"]=="SETUP_CONFIRMED":
            first_confirmation = snapshot["signal_at"]
            first_entry_price = snapshot["entry_price"]
        if snapshot["status"]=="SETUP_CONFIRMED":
            snapshot["signal_at"] = first_confirmation
            snapshot["entry_price"] = first_entry_price
        snapshot["first_confirmation"] = first_confirmation
        yield snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--screenshot-output",type=Path,help="Generate validated screenshot evidence views")
    parser.add_argument("--chart-output",type=Path,
                        help="Any uploaded chart: digitize the candles and run the full engine on it (auto_chart.py)")
    parser.add_argument("--ohlc-output",type=Path,help="Generate OHLC timeframe charts and analytical signals")
    parser.add_argument("--signals",action="store_true",help="Emit validated analytical signal JSON")
    parser.add_argument("--marathi",action="store_true")
    parser.add_argument("--replay",type=int,nargs="+",help="Evaluate sorted Unix close timestamps")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf8"))
    if args.chart_output:
        from auto_chart import run as chart_run
        print(json.dumps(chart_run(data,args.chart_output),default=str,ensure_ascii=False,indent=1))
        return
    if args.screenshot_output:
        if args.replay or args.ohlc_output:
            parser.error("Screenshot exports use a single original image")
        from screenshot_bundle import bundle
        print(json.dumps(bundle(data,args.screenshot_output),default=asdict,indent=2))
        return
    if args.ohlc_output:
        if args.replay or "screenshot" in data:
            parser.error("OHLC chart export requires one closed-bar cutoff")
        from ohlc_pipeline import run
        report = run(data,args.ohlc_output,analyze)
        contents = json.dumps(report,default=asdict,ensure_ascii=False,indent=2,allow_nan=False)
        (args.ohlc_output/"report.json").write_text(contents,encoding="utf8")
        print(contents)
        return
    if args.signals:
        from signals import scan, validate_signals
        reports = ([validate_signals(scan({**data,"as_of":cutoff},analyze))
                    for cutoff in sorted(set(args.replay))] if args.replay else
                   validate_signals(scan(data,analyze)))
        print(json.dumps(reports,ensure_ascii=False,indent=2))
        return
    if args.replay and "screenshot" in data:
        parser.error("Screenshot mode has no verified chronological replay")
    exports = data.get("overlays",[]) + ([data["overlay"]] if "overlay" in data else [])
    if exports:
        if args.replay:
            parser.error("Use one as-of per overlay export")
        destinations = [Path(c["destination"]).resolve() for c in exports]
        sources = {Path(c["source"]).resolve() for c in exports}
        if len(exports)>5 or len(set(destinations))!=len(destinations) or sources.intersection(destinations):
            parser.error("Use up to five distinct PNG destinations separate from every source")
        for config in exports:
            spec = config["spec"]
            if config.get("evidence_timeframe"):
                if "screenshot" in data:
                    parser.error("Derived overlays require OHLC")
                result = analyze(data)
                if "plans" in result:
                    result = result["plans"][config["plan"]]
                items = evidence_items(result,config["evidence_timeframe"],spec)
                spec = {**spec,"items":[*spec.get("items",[]),*items]}
            render(config["source"],config["destination"],spec)
            from PIL import Image
            with Image.open(config["source"]) as original, Image.open(config["destination"]) as exported:
                exported.load()
                if exported.size!=original.size:
                    raise ValueError("PNG dimensions differ from the source")
    if args.replay:
        print(json.dumps(list(replay(data,args.replay)),
                         default=asdict,ensure_ascii=False,indent=2))
    else:
        result = analyze(data)
        print(commentary(result) if args.marathi else json.dumps(result,default=asdict,ensure_ascii=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, ImportError) as error:
        print(f"WAIT — Evidence unavailable: {error}",file=sys.stderr)
        raise SystemExit(2) from error
