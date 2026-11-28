"""Projected prices and pre-entry plans. Lifecycle uses separately validated events."""
from market import fibonacci

RATIOS = (.382,.5,.618,.786,1,1.272,1.618,2,2.618)


def projections(count, timeframe, *, observed=(), approximate=False):
    """Derive each applicable measurement from the count's own anchors."""
    if not count or count["status"]=="FAIL":
        return []
    anchors = count.get("anchors") or list(zip(
        (p[0] for p in count.get("pixel_anchors",[])),count.get("visual_prices",[])))
    a = [(p[0],p[1]) for p in anchors]
    name = count["pattern"]
    groups = []
    if name=="zigzag" or "flat" in name:
        if len(a)>=2:
            groups.append(("B","RETRACEMENT",a[:2]))
        if len(a)>=3:
            groups.append(("C","COMPLETION",a[:3]))
    elif name.startswith(("impulse","leading","ending","extended_","truncated")):
        for role,kind,points,minimum in (
            ("2","RETRACEMENT",a[:2],2),("3","EXTENSION",a[:3],3),
            ("4","RETRACEMENT",a[2:4],4),("5","EXTENSION",a[2:5],5)):
            if len(a)>=minimum:
                groups.append((role,kind,points))
    output = []
    for role,kind,points in groups:
        invalidation = count.get("invalidation")
        if invalidation is None and (name=="zigzag" or role=="2"):
            invalidation = a[0][1]
        # A Zigzag origin is a B-wave constraint. A post-C reversal
        # through it is not a retroactive invalidation of a completed count.
        frozen = bool(count.get("invalidation") is not None)
        eligible_bars = [b for b in observed if b.t>points[-1][0]]
        for level in fibonacci(role,*points,timeframe=timeframe):
            if level["ratio"] not in RATIOS:
                continue
            invalidated = frozen and any(
                (b.high>invalidation if count.get("next_bias")=="BEARISH" else b.low<invalidation)
                for b in eligible_bars if b.t>count.get("detected_at",points[-1][0])) if count.get("next_bias") in ("BEARISH","BULLISH") else False
            # Screenshot crossing is inferred only from the next plotted
            # endpoint, with uncertainty explicit. Exact OHLC uses candle range.
            target_index = {"A":1,"B":2,"C":3,"2":2,"3":3,"4":4,"5":5}[role]
            endpoint = a[target_index][1] if len(a)>target_index else None
            hit = any(b.low<=level["price"]<=b.high for b in eligible_bars)
            if approximate and endpoint is not None:
                start = points[-1][1]
                hit = min(start,endpoint)<=level["price"]<=max(start,endpoint)
            output.append({**level,"wave_role":role,"measurement":kind,"count":name,
                           "count_status":count["status"],"count_invalidation":invalidation,
                           "invalidation_scope":"FROZEN_COUNT" if frozen else
                           "WAVE_RULE_REFERENCE" if invalidation is not None else None,
                           "approximate":approximate,
                           "state":"INVALIDATED" if invalidated else "TOUCHED" if hit else "PENDING"})
    return output


def planned_area(zone, projected, direction):
    """One projection per underlying swing. Confluence requires a real base."""
    relevant = [p for p in projected if p["state"]!="INVALIDATED"]
    if zone is not None:
        lo,hi = zone["price_range"]
        matched = {}
        for p in relevant:
            if lo<=p["price"]<=hi:
                matched.setdefault(tuple(p["swing"]),p)
        return {"kind":"ZONE_PROJECTION_CONFLUENCE" if matched else "WATCH_AREA",
                "side":direction,"range":[lo,hi],"timeframe":zone.get("timeframe"),
                "zone":zone,"supporting_projections":list(matched.values())}
    return {"kind":"WATCH_AREA","side":direction,"range":None,"timeframe":None,
            "zone":None,"supporting_projections":[]}


def lifecycle(events, *, expires, cutoff):
    """Only replay timestamped validated evidence; freeze terminal outcomes."""
    state = "WATCH"
    stamps = {}
    flow = {"WATCH":("ZONE_TOUCHED","ZONE_TOUCHED"),
            "ZONE_TOUCHED":("CLOSED_BREAK","WAIT_RETEST"),
            "WAIT_RETEST":("CLOSED_RETEST","CONFIRMED")}
    for t,event in sorted(events,key=lambda item:item[0]):
        if t>cutoff or expires is not None and t>=expires:
            break
        if event=="INVALIDATED":
            return "INVALIDATED",{**stamps,"INVALIDATED":t}
        expected = flow.get(state)
        if expected and event==expected[0] and (not stamps or t>max(stamps.values())):
            state=expected[1]
            stamps[state]=t
            if state=="CONFIRMED":
                return state,stamps
    if expires is not None and cutoff>=expires:
        return "EXPIRED",{**stamps,"EXPIRED":expires}
    return state,stamps


def marathi_report(instrument, levels, plans, *, approximate=True):
    def fmt(v):
        return "—" if v is None else f"{v:,.2f}"
    lines = [f"# {instrument} · AMW A1 आगाऊ ट्रेड प्लॅन","",
             "आगाऊ पातळ्या निरीक्षणासाठी आहेत. बंद break आणि त्यानंतरचा बंद directional retest आवश्यक आहे.",
             ("स्क्रीनशॉटचे भाव अंदाजे आहेत. TOUCHED म्हणजे दिसलेल्या wave-leg च्या किंमत पट्ट्यात पातळी येते." if approximate else "पातळ्या बंद OHLC bars वरून मोजल्या आहेत."),"",
             "## Elliott Wave projections","","| Count | Wave | Ratio | भाव | स्थिती |","|---|---|---:|---:|---|"]
    for p in levels:
        if p["ratio"] in (.618,1,1.618):
            lines.append(f'| {p["count"]} | {p["wave_role"]} | {p["ratio"]:g} | {fmt(p["price"])} | {p["state"]} |')
    lines.extend(("", "## चार स्वतंत्र प्लॅन", "",
                  "| Profile | बाजू | Wave / TF | Zone | संदर्भ | Stop / Entry | Lifecycle | अपुरा पुरावा |",
                  "|---|---|---|---|---:|---|---|---|"))
    for p in plans:
        area=p["planned_area"]["range"]
        band="–".join(map(fmt,area)) if area else "—"
        missing=", ".join(p["missing"])
        lines.append(f'| {p["category"]} | {p["direction"]} | {p.get("wave_scenario") or "—"} / {p.get("wave_timeframe") or "—"} | {band} | {fmt(p.get("reference_level"))} | {fmt(p.get("stop"))} / {fmt(p.get("entry"))} | {p["lifecycle"]} | {missing} |')
    for p in plans:
        lines.extend(("",f'**{p["category"]} {p["direction"]}** · {p["confirmation_rule"]}'))
    return "\n".join(lines)+"\n"
