"""Evidence-backed wave explanations, zone refinement and trade plans."""
from waves import Result, validate


def wave_evidence(points, internal, outer, policy):
    """Inspect confirmed lower-degree pivot windows bounded by each parent leg."""
    legs = []
    for index, (a, b) in enumerate(zip(points,points[1:]),1):
        within = [p for p in internal if a[0] < p.t < b[0]]
        candidate = [(a[0],a[1]),*((p.t,p.price) for p in within),(b[0],b[1])]
        prices = [price for _,price in candidate]
        labels = {4:("zigzag","flat","double_zigzag","double_three"),
                  6:("impulse","leading","ending","triangle","triple_zigzag","triple_three")}
        trials = []
        for name in labels.get(len(prices),()):
            result = validate(name,prices,complete=False,**policy)
            trials.append({"pattern":result.pattern,"rules":result.rules,"status":result.status})
        if any(t["status"]!=Result.FAIL for t in trials):
            state = "PROVISIONAL"
        else:
            state = "INSUFFICIENT_EVIDENCE"
        label = "ABC"[index-1] if outer in ("zigzag","flat") else str(index)
        legs.append({"label":label,"start":a,"end":b,"observed_internal_pivots":candidate[1:-1],
                     "candidates":trials,"state":state,
                     "limitation":"Pivot geometry alone does not verify subwave degree or subdivisions."})
    return legs


def price_action(bars, points):
    sweeps = []
    latest = {}
    consumed = set()
    pending = iter(points)
    point = next(pending,None)
    gaps = []
    for i, bar in enumerate(bars):
        while point and point.known < bar.t:
            latest[point.side] = point
            point = next(pending,None)
        for side, pivot in latest.items():
            if pivot in consumed:
                continue
            extreme = bar.high if side==1 else bar.low
            if side*(extreme-pivot.price)>0:
                if side*(bar.close-pivot.price)<=0:
                    sweeps.append({"at":bar.t,"side":side,"pivot":pivot,"extreme":extreme})
                consumed.add(pivot)
        if i>=2:
            first = bars[i-2]
            if bar.low>first.high:
                gaps.append({"at":bar.t,"side":1,"range":(first.high,bar.low)})
            elif bar.high<first.low:
                gaps.append({"at":bar.t,"side":-1,"range":(bar.high,first.low)})
    return {"sweeps":sweeps,"three_candle_imbalances":gaps}


def refinement(zones, profile, evidence, limits):
    rows = []
    for tf, parent in zones:
        atr = (evidence[tf].get("momentum") or {}).get("atr_sma")
        width_atr = (parent.high-parent.low)/atr if atr else None
        limit = limits.get(tf)
        narrower = []
        for lower, child in zones:
            lower_atr = (evidence[lower].get("momentum") or {}).get("atr_sma")
            lower_limit = limits.get(lower)
            if (profile.index(lower)>profile.index(tf) and child.side==parent.side and child.base
                and child.confirmed>=parent.formed and parent.low<=child.low<child.high<=parent.high
                and child.high-child.low<parent.high-parent.low
                and (lower_limit is None or (lower_atr and child.high-child.low<=lower_atr*lower_limit))):
                narrower.append((lower,child))
        narrower.sort(key=lambda row:(-profile.index(row[0]),row[1].high-row[1].low))
        wide = limit is not None and width_atr is not None and width_atr>limit
        rows.append({"timeframe":tf,"zone":parent,"width_atr":width_atr,
                     "width_status":"WIDE" if wide else "UNASSESSED" if limit is None or width_atr is None else "WITHIN_LIMIT",
                     "execution_refinement":narrower[0] if narrower else None,
                     "refinement_status":"NESTED_BASE" if narrower else "PENDING"})
    return rows


def reversal_areas(fib_clusters, zones):
    output = []
    for cluster in fib_clusters:
        low, high = min(x["price"] for x in cluster), max(x["price"] for x in cluster)
        for tf, area in zones:
            bottom, top = max(low,area.low), min(high,area.high)
            if bottom<=top and area.base:
                output.append({"side":area.side,"range":(bottom,top),"width":top-bottom,
                               "timeframe":tf,"invalidation":area.distal,
                               "support":["INDEPENDENT_FIB_CLUSTER",area.pattern],
                               "confirmation":"Closed structure break and subsequent directional retest",
                               "classification":"POTENTIAL_REVERSAL_AREA"})
    return output


def rr_target(reference, stop, side, ratio):
    """Owner decision (1 Dec): a trade with no opposing zone ahead exits at `ratio` x risk (his value: 3)."""
    risk = side*(reference-stop)
    return {"price":reference+side*ratio*risk,"reward_risk":float(ratio),"source":"OWNER_RR_SETTING"}


def trade_plan(setup, status, entry, zones, opposing_zone, no_target_rr=None):
    if setup is None:
        return None
    zone = setup["zone"]
    side = setup["side"]
    stop = zone["low"] if side==1 else zone["high"]
    result = {"side":side,"status":status,"entry":entry,"trigger":setup["level"],
              "retest":setup["level"],"structural_stop":stop,"targets":[]}
    # A conditional scenario uses the frozen retest level as a reference and
    # never changes the actual entry field or exports an execution-ready signal.
    reference = entry if entry is not None else setup["level"]
    if side*(reference-stop)<=0 or status in ("INVALIDATED","NO_SETUP"):
        return result
    risk = side*(reference-stop)
    barriers = sorted({z.proximal for _,z in zones if z.side==-side and side*(z.proximal-reference)>0},
                      key=lambda level:side*level)
    if opposing_zone and side*((opposing_zone["low"] if side==1 else opposing_zone["high"])-reference)<=0:
        return result
    values = [{"price":level,"reward_risk":side*(level-reference)/risk} for level in barriers[:3]]
    if not values and no_target_rr:
        values = [rr_target(reference,stop,side,no_target_rr)]
    if entry is None:
        result["conditional"] = {"reference":reference,"risk_points":risk,"targets":values,
                                 "expiry":setup.get("expires_at"),"execution_eligible":False}
    else:
        result["targets"] = values
    return result
