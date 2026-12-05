"""Projected prices and pre-entry plans. Lifecycle uses separately validated events."""
from market import fibonacci
from ew_types import B_BANDS, RATIOS as M5

# Legacy global list (kept for reference only; no projection group reads it since order 1 M5 / INT-b, v0.19.0).
RATIOS = (.382,.5,.618,.786,1,1.272,1.618,2,2.618)
# C projections reported for every count (on-chart or off-chart), from that count's own anchors.
C_RATIOS = (.618,1,1.618)


# Book ratio sets per measurement where the book fixes them: wave 5 from wave 1 (wave 3 extended) is
# 1.0 or .618 x wave 1 from P4 only (VG App. A; ew_types.RATIOS["w5_of_w1_w3_extended"]).
# v0.9.2: the wave-5 group uses the same book set as ew_fib: .382 / .618 x net(1..3) and 1.618 x net(1..3) for an
# extended wave 5 (VG p.272); 1.0 / .618 x wave 1 when wave 3 is extended.
MEASUREMENT_RATIOS = {"EXTENSION_VG_NET_1_3":(.382,.618,1.618),"EXTENSION_SAN_WAVE_1":(1.0,.618)}


def book_ratios(name, role, kind):
    """Order 1 M5 / INT-b: the book's own ratio set per wave role (ew_types.RATIOS, spec sections 4.1-4.3), never a
    global list. Returns [(ratio, condition or None)]. Zigzag B is the book's band by B's form (table 4.2, B_BANDS):
    its edges, each with the forms it bounds, since B's form is not known from the anchors."""
    if kind in MEASUREMENT_RATIOS:
        return [(r,None) for r in MEASUREMENT_RATIOS[kind]]
    sets = {"2":M5["retrace_w2"],"3":M5["w3_of_w1"],"4":M5["retrace_w4"]}
    if role in sets:
        return [(r,None) for r in sets[role]]
    flat = "flat" in name
    if role=="C":
        if name=="zigzag":
            return [(r,None) for r in M5["zigzag_c_of_a"]]
        if flat:
            # regular flat A ~ B ~ C (C = 1.0 x A); expanded flat C = 1.618 x A; a running flat has no book multiple.
            if "running" in name:
                return []
            if "regular" in name:
                return [(1.0,"regular flat")]
            if "expanded" in name:
                return [(r,"expanded flat") for r in M5["flat_c_of_a"]]
            return [(1.0,"regular flat")]+[(r,"expanded flat") for r in M5["flat_c_of_a"]]
        return []
    if role=="B":
        if name=="zigzag":
            edges = {}
            for form,(low,high) in B_BANDS.items():
                for edge in (low,high):
                    edges.setdefault(edge,[]).append(f"{form} {low:g}-{high:g}")
            return [(r,"B band if B is a "+" / ".join(edges[r])) for r in edges]
        if flat:
            return [(1.0,"regular flat B ~ A")]                 # expanded B = 1.236 / 1.382: _book_variants
    return []


def _book_levels(role, points, ratios, timeframe):
    """market.fibonacci's shape and anchor checks, for the given book ratios only."""
    template = fibonacci(role,*points,timeframe=timeframe)[0]
    a,b = points[0],points[1]
    c = points[2] if len(points)==3 else None
    out = []
    for r,condition in sorted(ratios,key=lambda x:x[0]):
        level = dict(template,ratio=r,price=b[1]-r*(b[1]-a[1]) if c is None else c[1]+r*(b[1]-a[1]))
        if condition:
            level["condition"] = condition
        out.append(level)
    return out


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
            ("4","RETRACEMENT",a[2:4],4)):
            if len(a)>=minimum:
                groups.append((role,kind,points))
        if len(a)>=5:
            # Wave 5 by book, never merged (EW-1): VG p.272 r x net distance of waves 1-3 from the
            # end of wave 4; Sanden p31 r x wave 1 from the end of wave 4.
            groups.append(("5","EXTENSION_VG_NET_1_3",(a[0],a[3],a[4])))
            groups.append(("5","EXTENSION_SAN_WAVE_1",(a[0],a[1],a[4])))
    output = []
    impulse = name.startswith(("impulse","extended_","truncated"))
    cap = None
    if len(a)>=5:
        # VG p.32: when wave 3 is shorter than wave 1, wave 5 may not exceed wave 3.
        side = 1 if a[1][1]>a[0][1] else -1
        w1,w3 = side*(a[1][1]-a[0][1]),side*(a[3][1]-a[2][1])
        if w3<w1:
            cap = a[4][1]+side*w3
    for role,kind,points in groups:
        invalidation = count.get("invalidation")
        if invalidation is None and (name=="zigzag" or role=="2"):
            invalidation = a[0][1]
        if invalidation is None and role=="4" and impulse:
            # VG p.262 rule 3: wave 4 never enters wave 1's territory (end of wave 1).
            invalidation = a[1][1]
        # A Zigzag origin is a B-wave constraint. A post-C reversal
        # through it is not a retroactive invalidation of a completed count.
        frozen = bool(count.get("invalidation") is not None)
        eligible_bars = [b for b in observed if b.t>points[-1][0]]
        for level in _book_levels(role,points,book_ratios(name,role,kind),timeframe):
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
                           "wave_5_cap":cap if role=="5" else None,
                           "count_status":count["status"],"count_invalidation":invalidation,
                           "invalidation_scope":"FROZEN_COUNT" if frozen else
                           "WAVE_RULE_REFERENCE" if invalidation is not None else None,
                           "approximate":approximate,
                           "state":"INVALIDATED" if invalidated else "TOUCHED" if hit else "PENDING"})
    output.extend(_book_variants(name,a,count,timeframe,observed,approximate))
    return output


def _book_variants(name, a, count, timeframe, observed, approximate):
    """EW-10 conditional levels from VG Appendix A, each with its own formula and page."""
    if not (name=="zigzag" or "flat" in name) or len(a)<3:
        return []
    side = 1 if a[1][1]>a[0][1] else -1
    length_a = side*(a[1][1]-a[0][1])
    rows = [("C","PAST_A",.618,a[1][1]+side*.618*length_a,"A_end + r*(A_end-Start)","VG p.273")]
    if "flat" in name:
        for r in (1.236,1.382):
            # VG p.274: in an expanded flat, B = 1.236 or 1.382 x A (beyond the start of A).
            rows.append(("B","EXPANDED_FLAT_B",r,a[1][1]-side*r*length_a,"A_end - r*(A_end-Start)","VG p.274"))
    output = []
    after = a[2][0]
    supplied = count.get("invalidation")
    for role,kind,ratio,price,formula,source in rows:
        # The zigzag origin is the same B-wave rule reference used for every zigzag level.
        limit = supplied if supplied is not None else a[0][1] if name=="zigzag" else None
        target_index = {"B":2,"C":3}[role]
        endpoint = a[target_index][1] if len(a)>target_index else None
        if approximate and endpoint is not None:
            start = a[target_index-1][1]
            hit = min(start,endpoint)<=price<=max(start,endpoint)
        else:
            hit = any(b.low<=price<=b.high for b in observed if b.t>(after if role=="C" else a[1][0]))
        output.append({"name":f"{role} {kind.lower().replace('_',' ')}","ratio":ratio,"price":price,
                       "formula":formula,"anchors":tuple(a[:3] if role=="C" else a[:2]),"timeframe":timeframe,
                       "swing":(a[0][0],a[1][0]),"wave_role":role,"measurement":kind,"count":name,
                       "wave_5_cap":None,"count_status":count["status"],"count_invalidation":limit,
                       "invalidation_scope":("FROZEN_COUNT" if supplied is not None else
                                             "WAVE_RULE_REFERENCE" if limit is not None else None),
                       "approximate":approximate,"source":source,
                       "state":"TOUCHED" if hit else "PENDING"})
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


def _kind(level):
    return {"RETRACEMENT":"retracement","EXTENSION":"extension","COMPLETION":"C = r × A (B पासून)","PAST_A":"C = .618 × A, A च्या पलीकडे (VG p.273)",
            "EXPANDED_FLAT_B":"Expanded flat B = r × A (VG p.274)",
            "EXTENSION_VG_NET_1_3":"Wave 5 = r × net 1–3 (VG p.272)",
            "EXTENSION_SAN_WAVE_1":"Wave 5 = r × wave 1 (Sanden p31)"}.get(level["measurement"],level["measurement"])


def _formula(level):
    a = level["anchors"]
    r = f'{level["ratio"]:g}'
    if level["measurement"]=="PAST_A":
        return f'{level["formula"]} = {_fmt(a[1][1])} + {r}×({_fmt(a[1][1])} − {_fmt(a[0][1])})'
    if level["measurement"]=="EXPANDED_FLAT_B":
        return f'{level["formula"]} = {_fmt(a[1][1])} − {r}×({_fmt(a[1][1])} − {_fmt(a[0][1])})'
    if len(a)==3:
        return f'{level["formula"]} = {_fmt(a[2][1])} + {r}×({_fmt(a[1][1])} − {_fmt(a[0][1])})'
    return f'{level["formula"]} = {_fmt(a[1][1])} − {r}×({_fmt(a[1][1])} − {_fmt(a[0][1])})'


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
    guidelines = count.get("guidelines") or {}
    if guidelines:
        lines.append("- Guidelines (नियम नाहीत; पुस्तकात 'usually / almost always'): "+
                     ", ".join(f"{k} = {v}" for k,v in guidelines.items()))
    rows = [l for l in levels if l.get("count_id")==count["count_id"] and
            ((l["wave_role"]=="C" and (l["measurement"]!="COMPLETION" or l["ratio"] in C_RATIOS))
             or l["measurement"]=="EXPANDED_FLAT_B")]
    if rows:
        lines.extend(("","| Wave | प्रकार | Ratio | Formula | भाव | Chart | स्थिती |","|---|---|---:|---|---:|---|---|"))
        for l in rows:
            where = {"ON_CHART":"chart वर","ABOVE_CHART":"chart बाहेर ↑","BELOW_CHART":"chart बाहेर ↓"}.get(l.get("chart_position"),"—")
            lines.append(f'| {l["wave_role"]} | {_kind(l)} | {l["ratio"]:g} | {_formula(l)} | '
                         f'{"≈ " if approximate else ""}{_fmt(l["price"])} | {where} | {l["state"]} |')
    return lines+[""]


def engine_lines(plan, engine):
    """v0.9.0 Elliott engine (book M3-M7): primary / alternate with guide score, invalidation, setup levels,
    clusters and flags. Structural context only; no order, size or R:R."""
    if not engine or not engine.get("primary"):
        return []
    def name(c):
        return str(c.get("subtype") or c["pattern"]).replace("flat_family_subtype_provisional","flat (subtype provisional)")
    lines = [f"### Elliott engine · {plan}","","| Count | Pattern | नियम स्थिती | Guide score | Anchors | Invalidation |",
             "|---|---|---|---:|---|---:|"]
    for key, title in (("primary","Primary"),("alternate","Alternate")):
        c = engine.get(key)
        if c:
            inv = (c.get("invalidation") or {}).get("price")
            lines.append(f'| {title} | {name(c)} | {c["status"]} | {c.get("score",0):g} ({(c.get("score_detail") or {}).get("text","—")}) | '
                         f'{" → ".join(_fmt(a[1]) for a in c["anchors"])} | {_fmt(inv)} |')
    agreement = {"AGREE":"दोन्ही counts एकाच दिशेला","OPPOSE":"counts विरुद्ध दिशेला: dual plan (OCO)"}.get(engine.get("agreement"))
    if agreement:
        lines.append(f"- Agreement: {agreement}")
    # Prompt 4, B4: every relabel event (old count -> new count, trigger, crossed level, price, bar) and the stale counts
    # (grey on the chart, never live targets).
    for e in (engine.get("relabels") or [])[-3:]:
        trig = e.get("trigger") or {}
        lines.append(f'- Wave count बदलला (relabel): {(e.get("old") or {}).get("label","—")} → {(e.get("new") or {}).get("label","—")} '
                     f'(कारण: {str(trig.get("kind","")).lower()}'
                     + (f', पातळी {_fmt(trig["level"])}' if trig.get("level") is not None else "")
                     + (f', भाव {_fmt(trig["price"])}' if trig.get("price") is not None else "")
                     + (f', bar {trig["bar_index"]}' if trig.get("bar_index") is not None else "") + ")")
    for st in (engine.get("stale") or [])[-2:]:
        lines.append(f'- Stale count (जुना, फक्त राखाडी; target नाही): {" → ".join(_fmt(a[1]) for a in st["anchors"])}')
    for lim in (engine.get("primary") or {}).get("live_limits",[]):
        lines.append(f'- Live limit: {_fmt(lim["price"])} ({lim["reason"]})')
    setups = engine.get("setups") or []
    if setups:
        lines.extend(("","| Setup | बाजू | शैली | Trigger | Invalidation | स्थिती |","|---|---|---|---:|---:|---|"))
        for x in setups:
            lines.append(f'| {x["id"]} | {x["side"]} | {x["style"]} | {_fmt(x.get("trigger_level"))} | '
                         f'{_fmt(x.get("invalidation_level"))} | {x["state"]} |')
    for c in engine.get("clusters",[])[:3]:
        lines.append(f'- Fibonacci cluster: {_fmt(c["low"])}–{_fmt(c["high"])} ({c["count"]} स्वतंत्र मोजमापे)')
    if not engine.get("clusters"):
        tol = (engine.get("policy") or {}).get("cluster_tolerance")
        lines.append("- Fibonacci cluster: cluster_tolerance सेट नाही, म्हणून cluster मोजले नाहीत." if tol is None else
                     f"- Fibonacci cluster: cluster_tolerance {tol:.0%} वर एकही cluster नाही (किमान 3 पातळ्या, 2 स्वतंत्र swings).")
    for w in engine.get("warnings",[]):
        lines.append(f"- Flag: {w}")
    for tag in engine.get("confirmations",[]):
        if tag.get("pair"):
            period = (f' · RSI period {tag["rsi_period"]}' + (" (input)" if tag.get("rsi_period_source")=="INPUT"
                      else " (code default; dashboard value input मध्ये नाही)")) if tag.get("rsi_period") else ""
            lines.append(f'- RSI {tag["pair"]} ({tag["count"]}): {tag.get("type")}{period}')
    lines.append("")
    return lines


def marathi_report(instrument, levels, plans, *, approximate=True, counts=None, parent_context=None,
                   rejected_alternates=(), references=(), zones=(), screenshot_timeframe=None, definitions=(),
                   settings=None, engines=None):
    lines = [f"# {instrument} · AMW A1 आगाऊ ट्रेड प्लॅन","",
             "आगाऊ पातळ्या निरीक्षणासाठी आहेत. Pullback, बंद break आणि त्यानंतरचा बंद directional retest आवश्यक आहे. Broker execution बंद आहे.",
             ("स्क्रीनशॉटचे भाव अंदाजे आहेत. TOUCHED म्हणजे दिसलेल्या wave-leg च्या किंमत पट्ट्यात पातळी येते." if approximate else "पातळ्या बंद OHLC bars वरून मोजल्या आहेत."),"",
             "## Elliott Wave",""]
    if counts:
        for count in counts:
            lines.extend(_count_lines(count,levels,approximate,definitions))
    else:
        lines.extend(("| Count | Wave | प्रकार | Ratio | Formula | Anchors | भाव | स्थिती | Invalidation / cap |","|---|---|---|---:|---|---|---:|---|---:|"))
        for p in levels:
            if (p["ratio"] in (.618,1,1.618) or p["measurement"] in ("PAST_A","EXPANDED_FLAT_B")
                    or (p["wave_role"]=="5" and p["ratio"]==.382)):
                anchors = " → ".join(_fmt(a[1]) for a in p["anchors"])
                limit = _fmt(p.get("count_invalidation"))+(f' / cap {_fmt(p["wave_5_cap"])}' if p.get("wave_5_cap") is not None else "")
                lines.append(f'| {p.get("hypothesis","").title()} {p["count"]} | {p["wave_role"]} | {_kind(p)} | {p["ratio"]:g} | {p["formula"]} | {anchors} | '
                             f'{_fmt(p["price"])} | {p["state"]} | {limit} |')
        lines.append("")
    for name, engine in (engines or {}).items():
        lines.extend(engine_lines(name, engine))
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
            shown = ", ".join(f"{k}={v}" for k,v in values.items() if k not in ("source","owner_decision_keys"))
            source = "तुमचे setting" if values.get("source")=="USER" else "plugin convention (पुस्तकाचा नियम नाही)"
            if values.get("owner_decision_keys"):
                source += "; " + ", ".join(values["owner_decision_keys"]) + ": तुमचा निर्णय (1 Dec)"
            lines.append(f"| Zone policy {tf} | {shown} | {source} |")
        unset = {"minimum_reward_risk":"सेट केलेले नाही: R:R फक्त दाखवला, filter नाही",
                 "minimum_clearance":"सेट केलेले नाही: A1 confirmation WAIT राहते",
                 "structure_model_expiry_bars":"सेट केलेले नाही: expiry नाही, invalidation पर्यंत"}
        for key,text in unset.items():
            value = settings.get(key)
            lines.append(f'| {key} | {text if value=="NOT_SET" else value} | '
                         f'{"—" if value=="NOT_SET" else "तुमचे setting"} |')
        no_target = settings.get("no_target_reward_risk")
        if no_target:
            lines.append(f'| no_target_reward_risk | 1:{no_target["value"]:g} (opposing zone नसताना target) | '
                         f'{"तुमचे setting" if no_target["source"]=="USER" else "तुमचा निर्णय (1 Dec)"} |')
        lookback = settings.get("structure_model_lookback_bars")
        if lookback:
            lines.append(f'| structure_model_lookback_bars | {lookback["value"]} | '
                         f'{"तुमचे setting" if lookback["source"]=="USER" else "plugin convention (पुस्तकाचा नियम नाही)"} |')
    lines.extend(("","## पुष्टीचे नियम",""))
    for p in plans:
        lines.append(f'- **{p["category"].title()} {"Buy" if p["direction"]=="LONG" else "Sell"}** · {p["confirmation_rule"]}')
    return "\n".join(lines)+"\n"
