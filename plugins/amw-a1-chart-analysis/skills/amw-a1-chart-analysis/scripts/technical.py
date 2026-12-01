"""Causal session and price-level evidence on closed candles."""
from datetime import datetime
from zoneinfo import ZoneInfo

from market import pivots


def session_evidence(bars, sessions, opening_minutes=15, timezone="Asia/Kolkata"):
    if opening_minutes<=0:
        raise ValueError("Opening range must be positive")
    tz = ZoneInfo(timezone)
    by_time = {b.t:b for b in bars}
    completed = []
    levels = []
    gaps = []
    last_session_end = None
    for start,end in sessions:
        window = [by_time[t] for t in range(start+60,end+1,60) if t in by_time]
        if not window or window[0].t!=start+60:
            continue
        first = window[0]
        if completed:
            previous = completed[-1]
            if previous[-1].t==last_session_end:
                prior = previous[-1].close
                levels.extend(({"label":k,"price":v,"known":first.t} for k,v in
                               (("PDH",max(b.high for b in previous)),("PDL",min(b.low for b in previous)),("PDC",prior))))
                if first.open!=prior:
                    side = 1 if first.open>prior else -1
                    gaps.append({"start":first.t,"side":side,"open":first.open,"previous_close":prior,
                                 "low":min(prior,first.open),"high":max(prior,first.open),
                                 "size":abs(first.open-prior)})
        opening = [b for b in window if b.t<=start+opening_minutes*60]
        if len(opening)==opening_minutes:
            levels.extend({"label":label,"price":value,"known":opening[-1].t}
                          for label,value in (("ORH",max(b.high for b in opening)),("ORL",min(b.low for b in opening))))
        week = datetime.fromtimestamp(first.t,tz).date().isocalendar()[:2]
        if completed:
            prior_week = datetime.fromtimestamp(completed[-1][0].t,tz).date().isocalendar()[:2]
            if week!=prior_week:
                weeks = [w for w in completed if datetime.fromtimestamp(w[0].t,tz).date().isocalendar()[:2]==prior_week]
                # A dataset beginning midweek cannot substantiate prior-week extremes.
                if weeks and datetime.fromtimestamp(weeks[0][0].t,tz).weekday()==0:
                    levels.extend({"label":label,"price":value,"known":first.t}
                                  for label,value in (("PWH",max(b.high for w in weeks for b in w)),
                                                      ("PWL",min(b.low for w in weeks for b in w))))
        if len(window)==(end-start)//60:
            completed.append(window)
        last_session_end = end
    for gap in gaps:
        side = gap["side"]
        depth = 0
        filled = None
        for bar in bars:
            if bar.t<gap["start"]:
                continue
            extreme = bar.low if side==1 else bar.high
            depth = max(depth,side*(gap["open"]-extreme),0)
            if depth>=gap["size"]-1e-9:
                filled = bar.t
                break
        gap.update({"fill_fraction":min(1,depth/gap["size"]),"filled_at":filled,
                    "state":"FULL" if filled else "PARTIAL" if depth else "UNFILLED"})
    # Keep one current record per named reference, while preserving gap history.
    return {"gaps":gaps,"levels":list({x["label"]:x for x in levels}.values())}


def swing_levels(bars, tolerance):
    if not bars or tolerance<=0:
        return []
    groups = []
    for p in list(pivots(bars,2))[-90:]:
        hit = next((g for g in groups if abs(g[0].price-p.price)<=tolerance),None)
        if hit is None:
            groups.append([p])
        elif hit[-1].t!=p.t:
            hit.append(p)
    return [{"price":sum(p.price for p in group)/len(group),"touches":len(group),
             "known":max(p.known for p in group),"sides":sorted({p.side for p in group}),
             "role":"R" if sum(p.price for p in group)/len(group)>bars[-1].close else "S",
             "mixed_pivot_roles":len({p.side for p in group})>1}
            for group in groups if len(group)>=2]


def rsi_samples(bars, period=14):
    if period<2:
        raise ValueError("RSI period must be at least two")
    if len(bars)<=period:
        return []
    moves = [b.close-a.close for a,b in zip(bars,bars[1:])]
    g = sum(max(v,0) for v in moves[:period])/period
    l = sum(max(-v,0) for v in moves[:period])/period
    output = []
    for i in range(period,len(bars)):
        if i>period:
            v=moves[i-1]
            g=(g*(period-1)+max(v,0))/period
            l=(l*(period-1)+max(-v,0))/period
        rsi = (50 if g==0 else 100) if l==0 else 100-100/(1+g/l)
        output.append({"t":bars[i].t,"known":bars[i].t,"rsi":rsi})
    return output


def chart_levels(spec, sessions, levels, layer, *, gaps=False):
    times = [t for t,_ in spec["time_axis"]]
    low,high = spec["price_axis"][0][0],spec["price_axis"][-1][0]
    first,last = times[0],times[-1]
    out = []
    for level in levels:
        price = level["price"]
        start = next((t for t in times if t>=level["known"]),None)
        if start is not None and low<=price<=high:
            out.append({"layer":layer,"shape":"line","points":[(start,price),(last,price)],
                        "label":f'{level["label"]} {price:,.2f}'})
    if gaps:
        for gap in sessions["gaps"]:
            end = gap["filled_at"] or last
            start = next((t for t in times if t>=gap["start"]),None)
            stop = next((t for t in reversed(times) if t<=end),None)
            if start is None or stop is None or stop<start:
                continue
            a,b=max(low,gap["low"]),min(high,gap["high"])
            if a<b:
                out.append({"layer":layer,"shape":"zone","style":"Demand" if gap["side"]==1 else "Supply",
                            "points":[(start,a),(stop,b)],"label":f'G{"+" if gap["side"]==1 else "-"} {gap["size"]:.1f} {gap["state"]}'})
    return out


def momentum_chart(filename, samples, evidence, title):
    from PIL import Image, ImageDraw, ImageFont

    recent = samples[-180:]
    if len(recent)<2:
        return
    img = Image.new("RGB",(1100,400),"#101826")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=16)
    d.text((36,20),title,fill="#e7eef8",font=font)
    coords = {r["t"]:(50+round(i*980/(len(recent)-1)),330-round(r["rsi"]*2.7))
              for i,r in enumerate(recent)}
    for threshold in (30,50,70):
        y = 330-round(threshold*2.7)
        d.line((50,y,1030,y),fill="#334155")
        d.text((1040,y-9),str(threshold),fill="#acb8c8",font=font)
    d.line(list(coords.values()),fill="#5eead4",width=2)
    divergences = [r for r in evidence.get("divergences",[])
                   if all(p.t in coords for p in r["pivots"])]
    for r in divergences[-3:]:
        points = [coords[p.t] for p in r["pivots"]]
        color = "#facc15" if "Bullish" in r["kind"] else "#fb7185"
        d.line(points,fill=color,width=3)
        x,y = points[-1]
        d.ellipse((x-3,y-3,x+3,y+3),fill=color)
    d.text((36,363),f'RSI {recent[-1]["rsi"]:.2f} | ATR {evidence["atr_sma"]:.2f}' if evidence.get("atr_sma") is not None
           else f'RSI {recent[-1]["rsi"]:.2f} | ATR unavailable',fill="#e7eef8",font=font)
    img.save(filename)


def double_turns(bars, tolerance):
    """Find double tops/bottoms with an opposite confirmed neckline pivot."""
    if tolerance<=0:
        return []
    swings = list(pivots(bars,2))
    patterns = []
    for a,n,b in zip(swings,swings[1:],swings[2:]):
        if a.side!=b.side or a.side==n.side or abs(a.price-b.price)>tolerance:
            continue
        side=-a.side
        height = abs((a.price+b.price)/2-n.price)
        if height<=tolerance:
            continue
        stop = max(a.price,b.price) if side==-1 else min(a.price,b.price)
        broke = retest = invalidated = None
        for bar in bars:
            if bar.t<=b.known:
                continue
            if side*(bar.close-stop)<0:
                invalidated=bar.t
                break
            if broke is None and side*(bar.close-n.price)>0:
                broke=bar.t
            elif broke is not None and retest is None and bar.low<=n.price<=bar.high and side*(bar.close-n.price)>0:
                retest=bar.t
        patterns.append({"pattern":"DOUBLE_TOP" if side==-1 else "DOUBLE_BOTTOM",
                         "known":b.known,"neckline":n.price,"break":broke,"retest":retest,
                         "invalidation":stop,"invalidated_at":invalidated,
                         "projection":n.price+side*height})
    return patterns


def conditional_watches(result):
    """Find price-backed watch zones on each side without asserting entry."""
    tf = result["profile"][-1]
    frame = result["evidence"].get(tf,{})
    if not frame:
        return []
    price = frame["price"]
    active = [item["zone"] for item in frame.get("zones",[]) if item["active"] and item["zone"]["base"]]
    swings = frame["internal"]["swings"]
    output = []
    for side in (1,-1):
        areas = [z for z in active if z["side"]==side and
                 (z["low"]<=price if side==1 else z["high"]>=price)]
        if not areas:
            continue
        zone = min(areas,key=lambda z:max(0,side*(price-(z["high"] if side==1 else z["low"]))))
        stop = zone["low"] if side==1 else zone["high"]
        edge = zone["high"] if side==1 else zone["low"]
        # Require a former lower high / higher low after the base was confirmed.
        pivot = next((p for label,p in reversed(swings) if label==("LH" if side==1 else "HL")
                      and p.known>=zone["confirmed"] and side*(p.price-edge)>0),None)
        trigger = pivot.price if pivot else None
        targets = []
        if trigger is not None:
            risk = side*(trigger-stop)
            levels = sorted({z["low"] if side==1 else z["high"] for z in active if z["side"]==-side},
                            key=lambda v:side*v)
            if not any(z["side"]==-side and z["low"]<=trigger<=z["high"] for z in active):
                targets = [{"price":t,"reward_risk":side*(t-trigger)/risk}
                           for t in levels if side*(t-trigger)>0][:3]
        output.append({"side":side,"zone":zone,"trigger":trigger,"retest":trigger,"stop":stop,
                        "targets":targets,"expiry":None,"status":"WAIT",
                        "missing_context":result["evidence"]["mtf"]["missing"],
                        "execution_eligible":False})
    return output


def nested_execution(watch, parents, execution, reference_price):
    """Require a 15m parent, 5m base and a later 1m base inside both."""
    middle = watch["zone"]
    def inside(inner, outer):
        return (inner["side"]==outer["side"] and outer["low"]<=inner["low"]
                and inner["high"]<=outer["high"] and inner.get("base"))
    parent = next((z for z in reversed(parents) if inside(middle,z)
                   and z["confirmed"]<=middle["confirmed"]),None)
    candidates = [z for z in execution if parent and inside(z,middle) and
                  z["confirmed"]>=middle["confirmed"]]
    if not candidates:
        return {**watch,"trigger":None,"retest":None,"stop":None,"targets":[],
                "refinement_status":"BLOCKED_NO_COMPLETE_NESTED_CHAIN"}
    zone = min(candidates,key=lambda z:abs(reference_price-(z["low"]+z["high"])/2))
    return {**watch,"parent_zone":parent,"setup_zone":middle,"zone":zone,
            "stop":zone["low"] if zone["side"]==1 else zone["high"],"trigger":None,
            "retest":None,"targets":[],"refinement_status":"NESTED_15M_5M_1M"}


def qualify_watch(watch, opposing, minimum_rr, tolerance, no_target_rr=None):
    """Grade a watch against its opposing levels. Merge adjacent target edges.

    minimum_rr is the user's own setting. None means no R:R filter: the first-target
    R:R is reported, never used to reject (CLAUDE.md 3, OWNER_RULES C.3)."""
    side = watch["side"]
    entry, stop = watch.get("trigger"), watch.get("stop")
    trade = dict(watch,targets=[])
    if entry is None or stop is None or side*(entry-stop)<=0:
        return dict(trade,quality="REJECTED",quality_reason="Missing valid local trigger or stop")
    risk = side*(entry-stop)
    if any(z["low"]<=entry<=z["high"] for z in opposing):
        return dict(trade,quality="REJECTED",quality_reason="Trigger lies inside opposing zone")
    levels = sorted({z["low"] if side==1 else z["high"] for z in opposing},key=lambda p:side*p)
    distinct = []
    for level in levels:
        if side*(level-entry)>0 and (not distinct or abs(level-distinct[-1])>tolerance):
            distinct.append(level)
    targets = [{"price":p,"reward_risk":side*(p-entry)/risk} for p in distinct[:3]]
    if not targets:
        # Owner decisions (1 Dec): no opposing zone ahead - take the trade with the stop loss, and exit at his
        # own reward/risk (no_target_rr, his value 3) when given; otherwise no target.
        if no_target_rr:
            return dict(trade,targets=[{"price":entry+side*no_target_rr*risk,"reward_risk":float(no_target_rr),
                                        "source":"OWNER_RR_SETTING"}],quality="CONDITIONAL",
                        quality_reason=f"No opposing zone ahead: stop-loss trade, target at 1:{no_target_rr:g} (owner setting)")
        return dict(trade,targets=targets,quality="CONDITIONAL",
                    quality_reason="No opposing zone ahead: stop-loss trade, no target (exit by the user's settings)")
    if minimum_rr is None:
        return dict(trade,targets=targets,quality="CONDITIONAL",
                    quality_reason="No minimum R:R setting: first-target R:R shown, not filtered")
    if targets[0]["reward_risk"]>=minimum_rr:
        return dict(trade,targets=targets,quality="CONDITIONAL",
                    quality_reason="First opposing target meets the user's minimum R:R")
    return dict(trade,targets=targets,quality="REJECTED",quality_reason="First-target R:R below the user's minimum")


def trendlines(bars):
    """Only draw boundaries through two actual confirmed same-side pivots."""
    points = list(pivots(bars,2))
    lines = []
    for side in (1,-1):
        selected = [p for p in points if p.side==side][-2:]
        if len(selected)==2:
            a,b=selected
            lines.append({"label":"TL-R" if side==1 else "TL-S",
                          "points":[(a.t,a.price),(b.t,b.price)],"known":b.known})
    return lines


def reversal_confluence(regions, gaps, levels):
    """Keep the original Fib/zone region and add separately sourced evidence."""
    out = []
    for region in regions:
        lo,hi = region["range"]
        source = region["timeframe"]
        refs = [v for v in levels.get(source,{}).get("levels",[]) if lo<=v["price"]<=hi]
        open_gaps = [g for g in gaps if g["state"]!="FULL" and max(lo,g["low"])<=min(hi,g["high"])]
        if refs or open_gaps:
            out.append({**region,"clustered_sr":refs,"overlapping_session_gaps":open_gaps,
                        "execution_eligible":False})
    return out


def retest_lifecycle(bars, side, trigger, stop, broken_at, expires, cutoff):
    """A break must precede its retest; all times are closed-bar timestamps.

    expires=None means no expiry (only the user's own setting can set one)."""
    trail = ["TRIGGER_CONFIRMED","WAITING_FOR_RETEST"]
    break_bar = next((b for b in bars if b.t==broken_at and b.t<=cutoff),None)
    if not break_bar or side*(trigger-stop)<=0 or side*(break_bar.close-trigger)<=0:
        return ["REJECTED"],None
    for b in bars:
        if b.t<=broken_at or b.t>cutoff:
            continue
        if expires is not None and b.t>expires:
            break
        if side*(b.close-trigger)<0 or side*(b.close-stop)<=0:
            return trail+["INVALIDATED"],None
        if b.low<=trigger<=b.high and side*(b.close-trigger)>0 and side*(b.close-b.open)>0:
            # Do not infer the order of a stop touch and a retest in one bar.
            if side*((b.low if side==1 else b.high)-stop)<=0:
                return trail+["INVALIDATED"],None
            return trail+["ENTRY_CONFIRMED"],b
    return trail+(["EXPIRED"] if expires is not None and cutoff>=expires else []),None


def structural_models(bars, frame, gap_history, count, sessions, cutoff, minimum_rr, context, *,
                      lookback_bars=375, expiry_bars=None, no_target_rr=None):
    """Replay independent structural seeds using a shared pullback gate.

    The chart is read as one continuous unit (OWNER_RULES C.4): events come from the last
    lookback_bars closed execution bars, across session boundaries. A model expires only after
    expiry_bars execution bars when the user sets it; otherwise it stays until invalidated.
    `sessions` is kept for call compatibility and no longer frames the read."""
    del sessions
    if not bars or not frame:
        return []
    if lookback_bars<1 or (expiry_bars is not None and expiry_bars<1):
        raise ValueError("Structure-model lookback and expiry must be positive bar counts")
    candle = {b.t:b for b in bars}
    closed = [b for b in bars if b.t<=cutoff]
    if not closed:
        return []
    order = {b.t:i for i,b in enumerate(closed)}
    start = closed[max(0,len(closed)-lookback_bars)].t
    end = cutoff
    step = closed[-1].t-closed[-2].t if len(closed)>1 else 60

    def expiry_time(broken_at):
        """Close time of the expiry_bars-th execution bar after the break (projected if not closed yet)."""
        if expiry_bars is None:
            return None
        i = order[broken_at]+expiry_bars
        return closed[i].t if i<len(closed) else closed[-1].t+(i-len(closed)+1)*step
    structure = frame.get("internal",{})
    zones = [item["zone"] for item in frame.get("zones",[]) if item["active"] and item["zone"]["base"]]
    output = []
    for tag,t,p in structure.get("events",[]):
        if tag not in ("BOS","CHoCH","MSS") or not start<=t<=end or t not in candle:
            continue
        side = p.side
        pivot = next((q for _,q in reversed(structure.get("swings",[]))
                      if q.side==-side and p.t<q.t and q.known<t and side*(p.price-q.price)>0),None)
        if not pivot:
            continue
        seeds = [(tag.upper()+"_RETEST",pivot.price)]
        for sweep in frame.get("liquidity",{}).get("sweeps",[]):
            if sweep["side"]==-side and pivot.t<=sweep["at"]<t:
                seeds.append(("LIQUIDITY_SWEEP_REVERSAL",sweep["extreme"]))
                break
        for gap in gap_history:
            if gap["side"]==side and start<=gap["start"]<t and gap["filled_at"] and gap["filled_at"]<t:
                seeds.append(("GAP_FILL_REVERSAL",pivot.price))
                break
        if (count and count["status"]=="PASS" and count["detected_at"]<t and
            count.get("next_bias")==("BULLISH" if side==1 else "BEARISH")):
            seeds.append(("WAVE_COMPLETION_RETEST",pivot.price))
        expires = expiry_time(t)
        for model,stop in seeds:
            trail,entry = retest_lifecycle(bars,side,p.price,stop,t,expires,cutoff)
            # At a historical cutoff, do not use an obstacle formed after the break.
            # Current active status can hide an older obstacle, so require retest-time
            # zone evidence before grading a replayed retest.
            known_zones = [z for z in zones if z["side"]==-side and z["confirmed"]<=t]
            q = qualify_watch({"side":side,"trigger":entry.close if entry else p.price,"stop":stop},
                              known_zones,minimum_rr,.05,no_target_rr)
            state = trail[-1]
            if entry:
                # A structural retest is a historical event. The report has no
                # point-in-time zone-state / context snapshot for it.
                trail[-1] = "RETEST_OBSERVED"
                state = "EXPIRED" if expires is not None and cutoff>=expires else "WAIT"
                trail.append(state)
            elif state=="WAITING_FOR_RETEST":
                state = "REJECTED" if q["quality"]=="REJECTED" else "WAIT"
                trail.append(state)
            output.append({"model":model,"side":side,"trigger":p.price,"retest":p.price,"stop":stop,
                           "broken_at":t,"retest_at":entry.t if entry else None,"expiry":expires,
                           "status":state,"lifecycle":trail,"quality":q["quality"],"targets":q["targets"],
                           "context":context,"execution_timeframe":"1m","execution_eligible":False})
    return output


def synchronized_momentum(source, filename, spec, samples, evidence):
    from PIL import Image, ImageDraw, ImageFont
    from overlay import price_mapping

    with Image.open(source) as img:
        price = img.convert("RGB")
    width,height = price.size
    canvas = Image.new("RGB",(width,height+205),"#101826")
    canvas.paste(price,(0,0))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=14)
    xs = dict(spec["time_axis"])
    rsi = {r["t"]:r["rsi"] for r in samples if r["t"] in xs}
    py,_ = price_mapping(spec["price_axis"])
    def ry(value):
        return height+171-round(1.45*value)
    left,top,right,bottom = spec["plot"]
    for level in (30,50,70):
        y=ry(level)
        draw.line((left,y,right,y),fill="#334155")
        draw.text((right+8,y-7),str(level),font=font,fill="#acb8c8")
    if len(rsi)>1:
        draw.line([(xs[t],ry(rsi[t])) for t in sorted(rsi)],fill="#5eead4",width=2)
    seen = []
    for record in evidence.get("divergences",[])[-12:]:
        a,b=record["pivots"]
        if all(p.t in rsi and top<=py(p.price)<=bottom for p in (a,b)):
            seen.append(record)
    for record in seen[-3:]:
        color="#facc15" if "Bullish" in record["kind"] else "#fb7185"
        a,b=record["pivots"]
        draw.line((xs[a.t],py(a.price),xs[b.t],py(b.price)),fill=color,width=3)
        draw.line((xs[a.t],ry(rsi[a.t]),xs[b.t],ry(rsi[b.t])),fill=color,width=3)
    draw.text((left,height+181),"15m RSI | matching divergence anchors share candle coordinates",
              font=font,fill="#e7eef8")
    canvas.save(filename)
    return len(seen[-3:])
