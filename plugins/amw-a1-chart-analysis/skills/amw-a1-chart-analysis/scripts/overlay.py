"""Non-destructive PNG overlays with explicit, independently verified axis anchors."""
from bisect import bisect_left
from pathlib import Path
from math import exp, log

LAYERS = {"Clean Chart","Elliott Wave","Demand–Supply","Market Structure","Fibonacci",
          "RSI Divergence","Trade Setup","Alternate Wave Count","Combined Analysis",
          "Channels","Triangle Thrust","Setups"}
COLORS = {"Elliott Wave":"#2855dc","Demand":"#168449","Supply":"#bd252b",
          "Alternate Wave Count":"#9153b0","Trade Setup":"#a36708",
          # Broken-zone states (P3b): a dead or broken zone, a swap level after a flip, a spring mark.
          "Broken":"#64748b","Swap":"#7c3aed","Spring":"#0891b2",
          # One colour per concept (owner, 1 Dec: "Use multicolour"; OWNER_RULES D.2: colour by meaning).
          "Bullish swing":"#15803d","Bearish swing":"#b91c1c","Swing":"#475569",
          "BOS":"#0284c7","CHoCH":"#ea580c","MSS":"#c026d3","Sweep":"#ca8a04",
          "Projection C":"#0d9488","Projection C past A":"#65a30d","Projection W5 VG":"#4338ca",
          "Projection W5 Sanden":"#db2777","Projection B":"#92400e",
          "Trigger":"#f97316","Stop":"#dc2626","Target":"#16a34a","Entry":"#ca8a04",
          # v0.9.0 Elliott engine layers (M5 levels and clusters, channels, triangle thrust).
          "Fib level":"#0d9488","Fib cluster":"#f59e0b","Channel":"#0369a1","Thrust":"#be185d",
          "Invalidation":"#e11d48",
          # Prompt 4, Part C: lower-degree sub-waves, stale (crossed) counts, the confirmation level, the status panel.
          "Subwave":"#60a5fa","Stale":"#94a3b8","Confirmation":"#16a34a","Status panel":"#1f2937",
          # Prompt 7 L2: the time box of the corrected wave and of its correction, the time windows (bar counts only).
          "Time box":"#0891b2","Time window":"#a3a3a3"}
LEGEND_NAMES = {"Demand":"Demand zone","Supply":"Supply zone","Broken":"Broken / dead zone","Swap":"Swap level (flip)",
                "Spring":"Spring","Elliott Wave":"Primary count","Alternate Wave Count":"Alternate count",
                "Bullish swing":"HH / HL","Bearish swing":"LH / LL","Swing":"First swing H / L",
                "BOS":"BOS","CHoCH":"CHoCH","MSS":"MSS","Sweep":"Sweep",
                "Projection C":"C projection","Projection C past A":"C past A (VG)","Projection W5 VG":"Wave 5 (VG)",
                "Projection W5 Sanden":"Wave 5 (Sanden)","Projection B":"Expanded-flat B",
                "Trigger":"Trigger","Stop":"Stop loss","Target":"Target","Entry":"A1 entry",
                "Fib level":"Fibonacci level (M5)","Fib cluster":"Fibonacci cluster","Channel":"Wave channel",
                "Thrust":"Triangle thrust","Invalidation":"Count invalidation",
                "Subwave":"Sub-waves (lower degree)","Stale":"Stale count (crossed)","Confirmation":"Count confirmation"}


def concept_style(label):
    """Colour key for a structure label (HH/HL up, LH/LL down, breaks and sweeps by kind)."""
    text = str(label)
    if text in ("HH","HL","EQL"):
        return "Bullish swing"
    if text in ("LH","LL","EQH"):
        return "Bearish swing"
    if text.startswith(("BOS","CHoCH","MSS")):
        return text.split()[0]
    if "sweep" in text.lower():
        return "Sweep"
    return "Swing"


def price_mapping(axis, scale="linear"):
    if len(axis)<3 or any(a>=b or y<=z for (a,y),(b,z) in zip(axis,axis[1:])):
        raise ValueError("Missing or unreadable price scale")
    if scale not in ("linear","log") or (scale=="log" and axis[0][0]<=0):
        raise ValueError("Unsupported price scale")
    transform, inverse = (log,exp) if scale=="log" else (float,float)
    low,bottom = axis[0]
    high,top = axis[-1]
    span = transform(high)-transform(low)

    def pixel(price):
        return bottom + (transform(price)-transform(low))*(top-bottom)/span

    def price(y):
        return inverse(transform(low)+(y-bottom)*span/(top-bottom))

    if any(abs(pixel(p)-y)>1.5 for p,y in axis):
        raise ValueError(f"Price-axis anchors do not support a {scale} scale")
    return pixel,price


def render(source, destination, spec):
    from PIL import Image, ImageDraw, ImageFont

    if Path(source).resolve()==Path(destination).resolve():
        raise ValueError("Choose a separate PNG destination")
    if Path(destination).suffix.lower() != ".png":
        raise ValueError("Overlay destination must be PNG")
    layer = spec.get("layer","Trade Setup")
    if layer not in LAYERS:
        raise ValueError("Unknown annotation layer")
    with Image.open(source) as original:
        base = original.convert("RGBA")
    if layer=="Clean Chart":
        base.save(destination)
        return []
    x0,y0,x1,y1 = spec["plot"]
    if not (0<=x0<x1<base.width and 0<=y0<y1<base.height):
        raise ValueError("Invalid plot bounds")
    xs = spec["time_axis"]
    ys = spec["price_axis"]
    if (len(xs)<2 or len(ys)<3 or
        any(a[0]>=b[0] or a[1]>=b[1] for a,b in zip(xs,xs[1:])) or
        any(a[0]>=b[0] or a[1]<=b[1] for a,b in zip(ys,ys[1:]))):
        raise ValueError("Missing or unreadable axes")
    if not all(x0<=x<=x1 for _,x in xs) or not all(y0<=y<=y1 for _,y in ys):
        raise ValueError("Axis anchors outside plot")
    price_y,_ = price_mapping(ys,spec.get("scale","linear"))
    times = [t for t,_ in xs]

    def coordinates(t, price):
        i = bisect_left(times,t)
        # Trading sessions are irregular. An explicit candle centre is required.
        if i==len(xs) or times[i]!=t:
            raise ValueError("Missing candle coordinate")
        y = price_y(price)
        if not y0<=y<=y1:
            raise ValueError("Annotation outside price plot")
        return xs[i][1],round(y)

    ink = Image.new("RGBA",base.size)
    draw = ImageDraw.Draw(ink)
    font = ImageFont.load_default(size=max(14,base.width//68))
    small = ImageFont.load_default(size=max(11,base.width//90))
    used = []
    drawn = []
    reserve = int(spec.get("reserve_last_bars") or 0)
    if reserve and len(xs) >= 2:
        # Prompt 4, Part C: labels never cover the last bars (nor the price axis: labels stay inside the plot).
        candles = [x for t,x in xs if not spec.get("right_t") or t != spec["right_t"]]
        if candles:
            left = candles[max(0,len(candles)-reserve)]-6
            used.append((left,y0,x1,y1))

    def label(message, x, y, color, fnt=None):
        fnt = fnt or font
        w = int(draw.textlength(message,font=fnt))+8
        # Above / below first, then beside the marker (right, left), further out each round.
        spots = [(None,dy) for dy in (-18,20,-40,42,-62,64)]
        spots += [(dx,dy) for dy in (-9,-30,12) for dx in (10,-10-w)]
        for dx,dy in spots:
            lx = min(max(x-w//2,x0),x1-w) if dx is None else min(max(x+dx,x0),x1-w)
            ly = y+dy
            box = lx,ly,lx+w,ly+fnt.size+8
            if lx<x0 or ly<y0 or box[3]>y1:
                continue
            if box[0]<=x<=box[2] and box[1]<=y<=box[3]:
                continue                                   # a label never hides its own marker
            if any(box[0]<r[2] and box[2]>r[0] and box[1]<r[3] and box[3]>r[1] for r in used):
                continue
            used.append(box)
            draw.rounded_rectangle(box,radius=3,fill="#ffffffee")
            draw.text((lx+4,ly+2),message,font=fnt,fill=color)
            drawn.append(message)
            return
        if spec.get("omit_crowded_labels"):
            return
        raise ValueError(f"No clear label position for {message!r}; select a narrower layer")

    legend = set()
    concepts = []
    for item in spec.get("items",[]):
        key = item.get("style",item["layer"])
        if layer in (item["layer"],"Combined Analysis") and key in LEGEND_NAMES and key not in concepts:
            concepts.append(key)
    legend_bottom = y0+4
    if concepts and spec.get("legend") == "concepts":
        # A colour key along the top of the pane, drawn first so labels keep clear of it.
        x, y = x0+6, y0+4
        for key in concepts:
            text = LEGEND_NAMES[key]
            w = int(draw.textlength(text,font=font))+26
            if x+w > x1:
                x, y = x0+6, y+font.size+10
            draw.rounded_rectangle((x,y,x+w,y+font.size+8),radius=3,fill="#ffffffee")
            draw.rectangle((x+5,y+5,x+15,y+font.size+3),fill=COLORS.get(key,"#135e73"))
            draw.text((x+20,y+2),text,font=font,fill="#1f2937")
            used.append((x,y,x+w,y+font.size+8))
            legend_bottom = max(legend_bottom,y+font.size+8)
            x += w+6
    pending_labels = []
    panels = []
    marks_px = []
    for item in spec.get("items",[]):
        category = item["layer"]
        if layer not in (category,"Combined Analysis"):
            continue
        color = COLORS.get(item.get("style",category),"#135e73")
        if item.get("shape")=="panel":
            panels.append(item)
            legend.add(category)
            continue
        pts = [coordinates(t,p) for t,p in item["points"]]
        shape = item.get("shape","point")
        width = 1 if item.get("thin") else 2
        for (a,b),(c,d) in zip(pts,pts[1:] or pts):
            marks_px.extend((a+(c-a)*k/8,b+(d-b)*k/8) for k in range(9))
        if shape=="zone":
            (a,b),(c,d) = pts
            draw.rectangle((min(a,c),min(b,d),max(a,c),max(b,d)),fill=color+"29",outline=color,width=2)
        elif shape=="line":
            light = item.get("light_from")
            for seg,((a,b),(c,d)) in enumerate(zip(pts,pts[1:])):
                step = 3 if item.get("projected") else 11 if category=="Alternate Wave Count" else 0
                # Prompt 8 CH-OUT: the projected part of a channel line (beyond the count's last pivot) is lighter.
                ink_color = color+"80" if light is not None and seg>=light and color.startswith("#") and len(color)==7 else color
                if step:
                    distance = max(abs(a-c),abs(b-d),1)
                    for k in range(0,distance,step*2):
                        start,end = k/distance,min(k+step,distance)/distance
                        draw.line((a+(c-a)*start,b+(d-b)*start,a+(c-a)*end,b+(d-b)*end),fill=ink_color,width=width)
                else:
                    draw.line((a,b,c,d),fill=ink_color,width=width)
        else:
            x,y = pts[-1]
            draw.ellipse((x-4,y-4,x+4,y+4),outline=color,width=2,
                         fill=None if item.get("provisional") else color)
        if item.get("label"):
            at = pts[0] if item.get("label_at")=="start" else pts[-1]
            pending_labels.append((item["label"],*at,color,small if item.get("small") else None))
        legend.add(category)
    # The status panel (prompt 4, Part C): top-left of the pane, below the colour key, before the labels.
    for item in panels:
        rows = [str(r) for r in item.get("lines",[]) if r]
        if not rows:
            continue
        width = max(int(draw.textlength(r,font=small)) for r in rows)+12
        height = len(rows)*(small.size+4)+8
        # The corner (top-left below the colour key, or bottom-left) that covers fewer drawn marks.
        boxes = []
        for left in (x0+6,max(x0+6,(x0+x1-width)//2)):
            boxes += [(left,legend_bottom+4,min(x1,left+width),legend_bottom+4+height),
                      (left,y1-4-height,min(x1,left+width),y1-4)]
        box = min(boxes,key=lambda b: sum(b[0]<=x<=b[2] and b[1]<=y<=b[3] for x,y in marks_px))
        draw.rounded_rectangle(box,radius=4,fill="#ffffffe6",outline="#94a3b8")
        for k,r in enumerate(rows):
            draw.text((box[0]+6,box[1]+4+k*(small.size+4)),r,font=small,fill=COLORS["Status panel"])
            drawn.append(r)
        used.append(box)
    # Labels after every shape, so no zone or line is drawn over a label.
    for message,x,y,color,fnt in pending_labels:
        label(message,x,y,color,fnt)
    if legend and spec.get("legend") is True:
        # The bundled font has no en dash glyph; show a plain hyphen in the legend.
        message = " | ".join(sorted(legend)).replace("–","-")
        label(message,(x0+x1)//2,y0+20,"#334155")
    Image.alpha_composite(base,ink).save(destination)
    return drawn


def screenshot_counts(plot, price_axis, candidates, scale="linear"):
    """Measure user-identified visible pixels without assigning missing session dates."""
    from dataclasses import asdict
    from waves import validate

    x0,y0,x1,y1 = plot
    if not all(y0<=y<=y1 for _,y in price_axis):
        raise ValueError("Axis outside price pane")
    _,price = price_mapping(price_axis,scale)
    results = []
    for candidate in candidates:
        points = candidate["pixels"]
        if not all(x0<=x<=x1 and y0<=y<=y1 for x,y in points):
            raise ValueError("Candidate anchor outside plot")
        prices = [price(y) for _,y in points]
        count = validate(candidate["pattern"],prices,complete=False,
                         times=[x for x,_ in points])
        results.append({**asdict(count),"status":count.status,"pixel_anchors":points,
                        "visual_prices":prices,"current_wave":None})
    return results


def evidence_items(result, timeframe, spec):
    """Convert evidence to overlays on an already-rendered OHLC chart."""
    from dataclasses import asdict, is_dataclass

    times = {t for t,_ in spec["time_axis"]}
    if not times:
        return []
    first,last = min(times),max(times)
    price_low,price_high = spec["price_axis"][0][0],spec["price_axis"][-1][0]
    frame = result["evidence"].get(timeframe,{})
    items = []

    def add(layer, points, **attrs):
        if points and all(t in times and price_low<=p<=price_high for t,p in points):
            items.append({"layer":layer,"points":points,**attrs})

    if timeframe==result["wave_timeframe"]:
        for category, name in (("Elliott Wave","primary"),("Alternate Wave Count","alternate")):
            count = result[name]
            if not count:
                continue
            pattern = count["pattern"]
            if pattern.endswith("triangle"):
                labels = "ABCDE"
            elif pattern.startswith(("double_","triple_")):
                labels = "WXYXZ"
            elif "flat" in pattern or pattern=="zigzag":
                labels = "ABC"
            else:
                labels = "12345"
            anchors = [(t,p) for t,p,_ in count["anchors"]]
            add(category,anchors,shape="line")
            provisional = count["status"]!="PASS"
            for label,anchor in zip(labels,anchors[1:]):
                add(category,[anchor],label=label+("?" if provisional else ""),provisional=provisional)
            internal = count.get("internal_waves",[])
            for leg in internal:
                for i,(t,p) in enumerate(leg["observed_internal_pivots"][-4:],1):
                    add(category,[(t,p)],label=f'{leg["label"]}·p{i}',provisional=True)
        for level in result["fibonacci"]:
            # Show a compact selection by default. The JSON evidence carries all ratios.
            if level["ratio"] in (.382,.618,1,1.618):
                name = level["name"]
                # v0.9.0 M5 names: "w5 = r x net(1..3)" (VG p.272), "w5 = r x w1" (wave-1 based), "B = ...".
                style = ("Projection W5 VG" if "VG" in name or "net(1..3)" in name else
                         "Projection W5 Sanden" if "Sanden" in name or name.startswith("w5") else
                         "Projection B" if name.startswith("B") else "Projection C")
                add("Fibonacci",[(max(t for t,_ in level["anchors"]),level["price"]),(last,level["price"])],
                    shape="line",projected=True,label=f'{name} {level["ratio"]:g}',style=style)
    structure = frame.get("internal",{})
    for label,t,p in structure.get("events",[])[-3:]:
        point = asdict(p) if is_dataclass(p) else p
        add("Market Structure",[(t,point["price"])],label=label,style=concept_style(label))
    for label,p in structure.get("swings",[])[-4:]:
        point = asdict(p) if is_dataclass(p) else p
        add("Market Structure",[(point["t"],point["price"])],label=label,style=concept_style(label))
    for label,p in frame.get("external",{}).get("swings",[])[-2:]:
        point = asdict(p) if is_dataclass(p) else p
        add("Market Structure",[(point["t"],point["price"])],label=f"External {label}")
    for sweep in frame.get("liquidity",{}).get("sweeps",[])[-2:]:
        add("Market Structure",[(sweep["at"],sweep["extreme"])],label="Wick sweep",style="Sweep")
    for region in result.get("reversal_areas",[]):
        if region["timeframe"]==timeframe:
            lo,hi = region["range"]
            if lo<hi:
                add("Fibonacci",[(first,lo),(last,hi)],shape="zone",label="Potential reversal")
    for area in [a for a in frame.get("zones",[]) if a["active"]][-3:]:
        z = area["zone"]
        start = max(first,z["confirmed"])
        add("Demand–Supply",[(start,z["low"]),(last,z["high"])],
            shape="zone",style="Demand" if z["side"]==1 else "Supply",label=f'{z["pattern"]} {area["state"]}')
        for boundary,level in zip(("Distal","Proximal"),(z["low"],z["high"]) if z["side"]==1 else (z["high"],z["low"])):
            add("Demand–Supply",[(start,level),(last,level)],shape="line",label=boundary)
    if timeframe==result["profile"][-1]:
        for key,label in (("support","Pullback zone"),("nearest_opposing","Opposing zone")):
            z = result[key]
            if z:
                # HTF close timestamps need not occupy a trigger candle. Draw the
                # area only if its confirmation is covered by the chart mapping.
                add("Trade Setup",[(max(first,z["confirmed"]),z["low"]),(last,z["high"])],
                    shape="zone",style="Demand" if z["side"]==1 else "Supply",label=label)
        if result["invalidation"] is not None and result.get("setup_visit") is not None:
            price = result["invalidation"]
            add("Trade Setup",[(max(first,result["setup_visit"]),price),(last,price)],
                shape="line",label="Structural invalidation",style="Stop")
        trade = result.get("trade_plan") or {}
        if result.get("setup_visit") and trade:
            start = max(first,result["setup_visit"])
            if trade.get("trigger") is not None:
                level = trade["trigger"]
                add("Trade Setup",[(start,level),(last,level)],shape="line",label="Trigger / retest",style="Trigger")
            for i,target in enumerate(trade.get("targets",[]),1):
                level = target["price"]
                add("Trade Setup",[(start,level),(last,level)],shape="line",projected=True,
                    label=f'T{i} {target["reward_risk"]:.1f}R',style="Target")
        if result.get("signal_at") and result["entry_price"] is not None:
            add("Trade Setup",[(result["signal_at"],result["entry_price"])],label="A1 confirmed",style="Entry")
    return items
