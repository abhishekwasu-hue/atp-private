"""Projected prices and pre-entry plans. Lifecycle uses separately validated events."""
from market import fibonacci

RATIOS = (.382,.5,.618,.786,1,1.272,1.618,2,2.618)
# C projections reported for every count (on-chart or off-chart), from that count's own anchors.
C_RATIOS = (.618,1,1.618)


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


def _fmt(v):
    return "—" if v is None else f"{v:,.2f}"


def _band(r, approximate=False):
    if not r:
        return "—"
    return ("≈ " if approximate else "")+"–".join(map(_fmt,r))


def plan_status(plan):
    return plan.get("status") or ("SETUP_CONFIRMED" if plan.get("lifecycle")=="CONFIRMED" else "WAIT")


def _timeframes(plan):
    tfs = plan.get("timeframes") or {}
    parts = [tfs.get("context"),tfs.get("setup"),tfs.get("execution") or plan.get("execution_timeframe")]
    return " → ".join(p for p in parts if p) or "—"


def _watch(plan):
    area = plan.get("watch_area")
    if area and area.get("range"):
        kind = {"POTENTIAL_RETEST_AREA":"potential retest area"}.get(area.get("kind"),area.get("kind","").lower().replace("_"," "))
        return f'{_band(area["range"],area.get("approximate"))} ({kind}, {area.get("timeframe") or "—"})'
    planned = (plan.get("planned_area") or {}).get("range")
    return _band(planned) if planned else "—"


def _plan_table(plans, category):
    rows = [p for p in plans if p["category"]==category]
    lines = ["| बाजू | Timeframes (context → setup → execution) | Watch area | Trigger | Confirmed entry | SL | Targets | R:R | स्थिती |",
             "|---|---|---|---:|---:|---:|---|---:|---|"]
    for p in rows:
        targets = ", ".join(_fmt(t["price"]) for t in p.get("targets") or []) or "—"
        side = {"LONG":"Buy","SHORT":"Sell"}[p["direction"]]
        lines.append(f'| {side} | {_timeframes(p)} | {_watch(p)} | {_fmt(p.get("trigger"))} | {_fmt(p.get("entry"))} | '
                     f'{_fmt(p.get("stop"))} | {targets} | {_fmt(p.get("reward_risk"))} | {plan_status(p)} ({p.get("lifecycle","WATCH")}) |')
    lines.append("")
    for p in rows:
        side = {"LONG":"Buy","SHORT":"Sell"}[p["direction"]]
        lines.append(f'- **{side}** · execution TF: {p.get("execution_timeframe") or "—"} · अपुरा पुरावा: '
                     f'{", ".join(p.get("missing") or []) or "—"}')
        if p.get("trigger_rule"):
            lines.append(f'  - Trigger rule: {p["trigger_rule"]}')
        if p.get("trigger") is None and p.get("trigger_status"):
            lines.append(f'  - Trigger: {p["trigger_status"]}')
    return lines


def _count_lines(count, levels, approximate, definitions=()):
    state = "REJECTED (mandatory rule FAIL)" if count["status"]=="FAIL" else "PROVISIONAL"
    lines = [f'### {count["hypothesis"].title()} · {count["pattern"]} · {state} · `{count["count_id"]}`',"",
             "| Role | Input label | Pixel (x, y) | भाव | भाव स्रोत |","|---|---|---|---:|---|"]
    for a,role in zip(count["anchor_set"],count["roles"]):
        # Raw input labels (e.g. "S2") are shown only when they are explained.
        shown = a["label"] if a["label"]==role or a["label"] in definitions else "—"
        source = {"DISPLAYED_LABEL":"chart वर छापलेला भाव","SCREENSHOT_ESTIMATE":"screenshot अंदाज (pixel)"}.get(a["price_source"],a["price_source"])
        lines.append(f'| {role} | {shown} | {a["pixel"][0]}, {a["pixel"][1]} | {_fmt(a["price"])} | {source} |')
    b = count.get("b_retracement")
    lines.extend(("",f'- B retracement (मोजलेले, याच anchors वरून): {"—" if b is None else f"{b:.1%}"}',
                  f'- Subdivisions: {count["subdivisions"]["required"]} आवश्यक — {count["subdivisions"]["status"]}; C completion: {count["c_completion"]}',
                  f'- Invalidation: {_fmt(count.get("invalidation_price"))} ({count.get("invalidation_basis")})'))
    if count.get("provisional_reason"):
        lines.append(f'- Provisional कारण: {count["provisional_reason"]}')
    rows = [l for l in levels if l.get("count_id")==count["count_id"] and l["wave_role"]=="C" and l["ratio"] in C_RATIOS]
    if rows:
        lines.extend(("","| C ratio | Formula | भाव | Chart | स्थिती |","|---:|---|---:|---|---|"))
        for l in rows:
            where = {"ON_CHART":"chart वर","ABOVE_CHART":"chart बाहेर ↑","BELOW_CHART":"chart बाहेर ↓"}.get(l.get("chart_position"),"—")
            formula = f'{l["formula"]} = {_fmt(l["anchors"][2][1])} + {l["ratio"]:g}×({_fmt(l["anchors"][1][1])} − {_fmt(l["anchors"][0][1])})'
            lines.append(f'| {l["ratio"]:g} | {formula} | {"≈ " if approximate else ""}{_fmt(l["price"])} | {where} | {l["state"]} |')
    return lines+[""]


def marathi_report(instrument, levels, plans, *, approximate=True, counts=None, parent_context=None,
                   rejected_alternates=(), references=(), zones=(), screenshot_timeframe=None, definitions=(),
                   settings=None):
    lines = [f"# {instrument} · AMW A1 आगाऊ ट्रेड प्लॅन","",
             "आगाऊ पातळ्या निरीक्षणासाठी आहेत. Pullback, बंद break आणि त्यानंतरचा बंद directional retest आवश्यक आहे. Broker execution बंद आहे.",
             ("स्क्रीनशॉटचे भाव अंदाजे आहेत. TOUCHED म्हणजे दिसलेल्या wave-leg च्या किंमत पट्ट्यात पातळी येते." if approximate else "पातळ्या बंद OHLC bars वरून मोजल्या आहेत."),"",
             "## Elliott Wave",""]
    if counts:
        for count in counts:
            lines.extend(_count_lines(count,levels,approximate,definitions))
    else:
        lines.extend(("| Count | Wave | Ratio | Formula | Anchors | भाव | स्थिती | Invalidation |","|---|---|---:|---|---|---:|---|---:|"))
        for p in levels:
            if (p["wave_role"]=="C" and p["ratio"] in C_RATIOS) or (p["wave_role"]!="C" and p["ratio"] in (.618,1,1.618)):
                anchors = " → ".join(_fmt(a[1]) for a in p["anchors"])
                lines.append(f'| {p.get("hypothesis","").title()} {p["count"]} | {p["wave_role"]} | {p["ratio"]:g} | {p["formula"]} | {anchors} | '
                             f'{_fmt(p["price"])} | {p["state"]} | {_fmt(p.get("count_invalidation"))} |')
        lines.append("")
    if parent_context:
        lines.append(f'- Parent context: {parent_context["label"]} — {parent_context["status"]} (स्वतंत्र count नाही; anchors, validation किंवा projections नाहीत).')
    for r in rejected_alternates:
        lines.append(f'- Alternate नाकारला ({r.get("pattern")}): {r["reason"]}')
    lines.extend(("","## Intraday प्लॅन",""))
    lines.extend(_plan_table(plans,"INTRADAY"))
    lines.extend(("","## Swing प्लॅन",""))
    lines.extend(_plan_table(plans,"SWING"))
    if references:
        tf = screenshot_timeframe or references[0].get("timeframe")
        lines.extend(("",f"## {tf} Chart References","",
                      f"हे फक्त {tf} chart वरचे संदर्भ आहेत — trigger, entry किंवा Swing पातळी नाहीत.","",
                      "| ID | संदर्भ | निवड नियम | Pixel (x, y) | भाव | भाव स्रोत |","|---|---|---|---|---:|---|"))
        for r in references:
            lines.append(f'| {r["id"]} | {r["name"]} | {r["rule"]} | {r["pixel"][0]}, {r["pixel"][1]} | ≈ {_fmt(r["price"])} | {r["price_source"]} |')
    if zones:
        lines.extend(("","## Demand–Supply","",
                      "| TF | प्रकार | Proximal | Distal | स्थिती | Role | पुरावा गुणवत्ता |","|---|---|---:|---:|---|---|---|"))
        for z in zones:
            lines.append(f'| {z.get("timeframe") or "—"} | {z["side"]} | ≈ {_fmt(z.get("proximal"))} | ≈ {_fmt(z.get("distal"))} | {z.get("state","—")} | '
                         f'{z.get("role","—")} | {z.get("evidence_quality","—")} |')
    clearance = [p for p in plans if p.get("trade_clearance") or p.get("visual_distance")]
    if clearance:
        lines.extend(("","## Clearance","","| प्लॅन | मोजणी आधार | Opposing zone | अंतर | Trade clearance |","|---|---|---|---:|---|"))
        for p in clearance:
            name = f'{p["category"].title()} {"Buy" if p["direction"]=="LONG" else "Sell"}'
            trade = p.get("trade_clearance") or {}
            vd = p.get("visual_distance")
            if trade.get("status")=="MEASURED":
                lines.append(f'| {name} | {trade.get("basis")} | {_fmt(trade.get("opposing_level"))} | {_fmt(trade.get("value"))} | MEASURED |')
            elif vd:
                lines.append(f'| {name} | visual distance from {vd["from"]} {_fmt(vd["from_price"])} | {vd["to"]} ≈ {_fmt(vd["to_price"])} | ≈ {_fmt(vd["points"])} (visual distance) | PENDING — {trade.get("reason","")} |')
            else:
                lines.append(f'| {name} | — | — | — | PENDING — {trade.get("reason","")} |')
    if settings:
        lines.extend(("","## Settings (स्रोत)","","| Setting | मूल्य | स्रोत |","|---|---|---|"))
        for tf,values in settings.get("zone_policy",{}).items():
            shown = ", ".join(f"{k}={v}" for k,v in values.items() if k!="source")
            source = "तुमचे setting" if values.get("source")=="USER" else "plugin convention (पुस्तकाचा नियम नाही)"
            lines.append(f"| Zone policy {tf} | {shown} | {source} |")
        unset = {"minimum_reward_risk":"सेट केलेले नाही: R:R फक्त दाखवला, filter नाही",
                 "minimum_clearance":"सेट केलेले नाही: A1 confirmation WAIT राहते",
                 "structure_model_expiry_bars":"सेट केलेले नाही: expiry नाही, invalidation पर्यंत"}
        for key,text in unset.items():
            value = settings.get(key)
            lines.append(f'| {key} | {text if value=="NOT_SET" else value} | '
                         f'{"—" if value=="NOT_SET" else "तुमचे setting"} |')
        lookback = settings.get("structure_model_lookback_bars")
        if lookback:
            lines.append(f'| structure_model_lookback_bars | {lookback["value"]} | '
                         f'{"तुमचे setting" if lookback["source"]=="USER" else "plugin convention (पुस्तकाचा नियम नाही)"} |')
    lines.extend(("","## पुष्टीचे नियम",""))
    for p in plans:
        lines.append(f'- **{p["category"].title()} {"Buy" if p["direction"]=="LONG" else "Sell"}** · {p["confirmation_rule"]}')
    return "\n".join(lines)+"\n"
