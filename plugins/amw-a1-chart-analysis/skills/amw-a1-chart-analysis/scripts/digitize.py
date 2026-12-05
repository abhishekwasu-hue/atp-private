"""Read candles from a chart image: approximate OHLC per candle, from pixels only.

The caller (Claude) reads 2-3 price-axis values off the image and gives the price pane box; everything
else is automatic: the candle colours (the two most frequent saturated colours in the pane), the candle
columns, wicks and bodies. Prices are screenshot estimates (one pixel is the resolution); candle times
are unknown, so candles are numbered in order. Nothing here trades or decides; it only measures.
"""
from collections import Counter

from overlay import price_mapping


def _saturated(rgb, minimum=60):
    return max(rgb)-min(rgb) >= minimum


_GREEN_HUES, _RED_HUES = (90, 200), (330, 20)     # degrees: green to teal; red to crimson (wraps through 0)


def _hue_colour(bins, lo, hi, *, min_sat=.35, min_val=.25):
    """The most frequent binned colour whose hue lies in [lo, hi] degrees (wrapping when lo > hi), or None."""
    import colorsys
    for colour,_ in bins.most_common():
        h,s,v = colorsys.rgb_to_hsv(*(c/255 for c in colour))
        h *= 360
        if (lo <= h <= hi if lo <= hi else (h >= lo or h <= hi)) and s >= min_sat and v >= min_val:
            return colour
    return None


def candle_colours(image, plot, count=2):
    """The two most frequent saturated colours inside the pane (bull and bear candles), coarsely binned."""
    x0,y0,x1,y1 = plot
    bins = Counter()
    for y in range(y0,y1+1,2):
        for x in range(x0,x1+1,2):
            rgb = image.getpixel((x,y))[:3]
            if _saturated(rgb):
                bins[tuple(v//16*16+8 for v in rgb)] += 1
    # Prompt 4, E1: charts are often annotated (blue / purple wave lines); candles are green and red on almost every
    # platform, so the most frequent green-dominant and red-dominant colours are taken first.
    green = next((c for c,_ in bins.most_common() if c[1] > c[0]+40 and c[1] > c[2]+20), None)
    red = next((c for c,_ in bins.most_common() if c[0] > c[1]+60 and c[0] > c[2]+60), None)
    if count == 2 and green and red:
        return [green, red]
    if count == 2:
        # Prompt 12, X1.2: teal / dark-green candles (a JPEG darkens thin candles) miss the RGB test above, and the
        # frequency fallback below then takes a navy tag or the header text as a candle colour. Hue ranges first.
        green = green or _hue_colour(bins,*_GREEN_HUES)
        red = red or _hue_colour(bins,*_RED_HUES)
        if green and red:
            return [green, red]
    found = []
    for colour,_ in bins.most_common():
        if all(sum((a-b)**2 for a,b in zip(colour,c)) > 60**2 for c in found):
            found.append(colour)
        if len(found) == count:
            break
    if len(found) < count:
        raise ValueError("Could not find two candle colours in the price pane")
    return found


def _classify(rgb, colours, tolerance):
    best = min(range(len(colours)),key=lambda i:sum((a-b)**2 for a,b in zip(rgb,colours[i])))
    return best if sum((a-b)**2 for a,b in zip(rgb,colours[best])) <= tolerance**2 else None


def refine_axis(image_path, axis_box, ticks, *, window=14, brightness=500):
    """Prompt 4, E1: snap each read tick label (price, approximate y) to the vertical centre of its text in the axis
    strip `axis_box` [x0, y0, x1, y1]. The caller reads the tick values (at least three); this only measures where they
    sit, so the price mapping's residual check (overlay.price_mapping) runs on exact pixels."""
    from PIL import Image

    with Image.open(image_path) as source:
        image = source.convert("RGB")
    ax0,ay0,ax1,ay1 = axis_box
    out = []
    for value,y in ticks:
        rows = [yy for yy in range(max(ay0,int(y)-window),min(ay1,int(y)+window)+1)
                if any(sum(image.getpixel((x,yy)))>brightness for x in range(ax0,ax1+1))]
        out.append((float(value),(rows[0]+rows[-1])/2 if rows else float(y)))
    if len(out) < 3:
        raise ValueError("At least three readable price-axis ticks are needed")
    return sorted(out)                                  # ascending price, as price_mapping expects


def last_price_label(image_path, axis_box, colours, *, tolerance=70, min_fill=.6, height_px=(8, 40)):
    """Prompt 4, B7: the chart's last-price label read from pixels. Charting platforms mark the last price with a box on
    the price axis filled in the last candle's colour. Rows of the axis strip `axis_box` [x0, y0, x1, y1] whose pixels
    match a candle colour over at least `min_fill` of the strip width are grouped into boxes; a box whose height lies in
    `height_px` is a label. Returns the pixel y of its centre and its colour index, or None when there is no such box or
    more than one (ambiguous: nothing is assumed)."""
    from PIL import Image

    with Image.open(image_path) as source:
        image = source.convert("RGB")
    ax0,ay0,ax1,ay1 = (int(v) for v in axis_box)
    ax1,ay1 = min(ax1,image.width-1),min(ay1,image.height-1)
    width = ax1-ax0+1
    rows = []
    for y in range(max(0,ay0),ay1+1):
        hits = Counter(_classify(image.getpixel((x,y)),colours,tolerance) for x in range(ax0,ax1+1))
        hits.pop(None,None)
        if hits and hits.most_common(1)[0][1] >= min_fill*width:
            rows.append((y,hits.most_common(1)[0][0]))
    boxes = []
    for y,c in rows:
        if boxes and y == boxes[-1]["y1"]+1 and c == boxes[-1]["colour"]:
            boxes[-1]["y1"] = y
        else:
            boxes.append({"y0":y,"y1":y,"colour":c})
    found = [b for b in boxes if height_px[0] <= b["y1"]-b["y0"]+1 <= height_px[1]]
    if len(found) != 1:
        return None
    b = found[0]
    return {"y":(b["y0"]+b["y1"])/2,"colour":b["colour"],"box":[ax0,b["y0"],ax1,b["y1"]]}


def _strip_lines(ink_map, width, height, *, max_thickness=3, min_run=8, dash_thickness=6, row_share=.25):
    """Drop horizontal price lines, dashed lines and label edges (a candle's wick is vertical):
    - a solid line: ink whose vertical run is at most `max_thickness` px and whose same-colour horizontal run is at
      least `min_run` px;
    - a dashed line: in a row where thin ink (vertical run <= `dash_thickness` px) covers at least `row_share` of the
      pane width, that thin ink is a line, not candles."""
    vrun = {}
    for (x,y),c in ink_map.items():
        if (x,y) in vrun or ink_map.get((x,y-1)) == c:
            continue
        end = y
        while ink_map.get((x,end+1)) == c:
            end += 1
        for yy in range(y,end+1):
            vrun[(x,yy)] = end-y+1
    rows = {}
    for (x,y),n in vrun.items():
        if n <= dash_thickness:
            rows[y] = rows.get(y,0)+1
    dashed = {y for y,n in rows.items() if n >= row_share*width}
    keep = {}
    edges = []                                   # long thin horizontal runs: (y, x_start, x_end)
    for (x,y),c in ink_map.items():
        n = vrun.get((x,y),1)
        if y in dashed and n <= dash_thickness:
            continue
        if n <= max_thickness:
            left = right = 0
            while ink_map.get((x-left-1,y))==c and left < min_run:
                left += 1
            while ink_map.get((x+right+1,y))==c and right < min_run:
                right += 1
            if left+right+1 >= min_run:
                if ink_map.get((x-1,y)) != c:
                    end = x
                    while ink_map.get((end+1,y)) == c:
                        end += 1
                    edges.append((y,x,end))
                continue
        keep[(x,y)] = c
    # A label box: two parallel thin horizontal edges over the same span, at most `box_height` apart. Its text and
    # side edges go too.
    box_height = 48
    edges.sort()
    boxes = []
    for i,(ya,xa,xb) in enumerate(edges):
        for yb,xc,xd in edges[i+1:]:
            if yb-ya > box_height:
                break
            if yb-ya > max_thickness+2 and abs(xa-xc) <= 3 and abs(xb-xd) <= 3:
                boxes.append((min(xa,xc),ya,max(xb,xd),yb))
    if boxes:
        keep = {(x,y):c for (x,y),c in keep.items()
                if not any(bx0-2 <= x <= bx1+2 and by0-2 <= y <= by1+2 for bx0,by0,bx1,by1 in boxes)}
    return keep


def _main_segment(group, gap=2):
    """One candle is one vertical segment (wick + body). Ink of the group split into vertical segments (gaps <= `gap`
    px joined); the segment holding the most ink is the candle, the rest (a label, a box edge) is dropped."""
    rows = sorted({y for _,ink in group for y,_ in ink})
    if not rows:
        return group
    segments, cur = [], [rows[0]]
    for y in rows[1:]:
        if y-cur[-1] <= gap+1:
            cur.append(y)
        else:
            segments.append(cur); cur = [y]
    segments.append(cur)
    if len(segments) == 1:
        return group
    weight = lambda seg: sum(1 for _,ink in group for y,_ in ink if seg[0] <= y <= seg[-1])   # noqa: E731
    best = max(segments,key=weight)
    out = [(x,[(y,c) for y,c in ink if best[0] <= y <= best[-1]]) for x,ink in group]
    return [(x,ink) for x,ink in out if ink]


def digitize(image_path, plot, price_axis, *, scale="linear", colours=None, bull=None, tolerance=70,
             strip_lines=True, max_candle_width=None):
    """Return candles (left to right) with pixel geometry and estimated prices.

    colours: optional [[r,g,b] bull, [r,g,b] bear]; if absent they are detected and `bull` (index of the
    rising colour) must be given or is taken as the greener of the two.
    """
    from PIL import Image

    with Image.open(image_path) as source:
        image = source.convert("RGB")
    x0,y0,x1,y1 = plot
    if not (0 <= x0 < x1 < image.width and 0 <= y0 < y1 < image.height):
        raise ValueError("Invalid price pane box")
    _,price = price_mapping(price_axis,scale)
    if colours is None:
        colours = candle_colours(image,plot)
        if bull is None:
            bull = 0 if colours[0][1]-colours[0][0] >= colours[1][1]-colours[1][0] else 1
    elif bull is None:
        bull = 0
    colours = [tuple(c) for c in colours]
    ink_map = {}
    for x in range(x0,x1+1):
        for y in range(y0,y1+1):
            c = _classify(image.getpixel((x,y)),colours,tolerance)
            if c is not None:
                ink_map[(x,y)] = c
    if strip_lines:
        ink_map = _strip_lines(ink_map,x1-x0+1,y1-y0+1)
    columns = []
    for x in range(x0,x1+1):
        ink = [(y,ink_map[(x,y)]) for y in range(y0,y1+1) if (x,y) in ink_map]
        columns.append((x,ink))
    groups, current = [], []
    for x,ink in columns:
        if ink:
            current.append((x,ink))
        elif current:
            groups.append(current); current = []
    if current:
        groups.append(current)
    # Specks (a few pixels of text or a line end) are not candles.
    groups = [g for g in groups if sum(len(ink) for _,ink in g) >= 6]
    # Touching candles (no blank column between them) are split at the column with the least ink, so one bar is one
    # candle: a group wider than `max_candle_width` (default: twice the median group width) is cut there.
    tall = [g for g in groups if (lambda ys: max(ys)-min(ys))([y for _,ink in g for y,_ in ink]) >= 8]
    widths0 = sorted(len(g) for g in (tall or groups)) or [1]
    limit = max_candle_width or max(3,2*widths0[len(widths0)//2])
    split = []
    cut_x = set()                                # prompt 7 T0: columns of candles whose boundary had to be estimated
    for g in groups:
        was_cut = False
        while len(g) > limit:
            inner = range(max(1,limit//3),len(g)-max(1,limit//3))
            cut = min(inner,key=lambda k: len(g[k][1])) if len(inner) else limit
            split.append(g[:cut])
            cut_x.add(g[0][0])
            g = g[cut+1:]
            was_cut = True
        if g:
            split.append(g)
            if was_cut:
                cut_x.add(g[0][0])
    groups = [(_main_segment(g),g[0][0] in cut_x) for g in split if g]
    estimated = {id(g) for g,c in groups if c}
    groups = [g for g,_ in groups]
    groups = [g for g in groups if g and sum(len(ink) for _,ink in g) >= 6]
    # A candle has a body row as wide as about half a candle; a group that is only a thin vertical stroke (a box side,
    # a crosshair tick, a letter) is not a candle.
    typical = sorted(len(g) for g in groups)[len(groups)//2] if groups else 1
    if typical >= 4:
        groups = [g for g in groups if len(g) >= max(2,typical//2)]
    candles = []
    for group in groups:
        ys = [y for _,ink in group for y,_ in ink]
        votes = Counter(c for _,ink in group for _,c in ink)
        colour = votes.most_common(1)[0][0]
        widths = Counter(y for _,ink in group for y,_ in ink)
        full = max(widths.values())
        body = sorted(y for y,n in widths.items() if n >= max(2,full*.6)) or [min(ys)]
        top,bottom = min(ys),max(ys)
        body_top,body_bottom = body[0],body[-1]
        rising = colour == bull
        open_y,close_y = (body_bottom,body_top) if rising else (body_top,body_bottom)
        xs = [x for x,_ in group]
        candles.append({"x":round(sum(xs)/len(xs)),"x_range":[xs[0],xs[-1]],
                        "pixels":{"high":top,"low":bottom,"open":open_y,"close":close_y},
                        "open":price(open_y),"high":price(top),"low":price(bottom),"close":price(close_y),
                        "rising":rising,"approximate":True,"split":id(group) in estimated})
    if len(candles) < 10:
        raise ValueError(f"Only {len(candles)} candles found; check the pane box and the candle colours")
    widths = sorted(c["x_range"][1]-c["x_range"][0]+1 for c in candles)
    return {"candles":candles,"colours":[list(c) for c in colours],"bull_colour":bull,
            "median_width":widths[len(widths)//2],"price_resolution":abs(price(y0)-price(y0+1)),
            "note":"Screenshot estimates: one pixel is the price resolution; candle times are not read."}


# ---- Prompt 12, PART X1: candle extraction (bar pitch, object rejection, sanity checks, proof image) -------------------

def _hue_of(rgb):
    import colorsys
    return colorsys.rgb_to_hsv(*(v/255 for v in rgb))[0]*360


def core_colours(image, plot):
    """X1.2: the bull and bear candle colours for extraction. In each hue range (green-teal, red) the binned colours
    holding at least a tenth of that range's most frequent bin are kept, then those with at least 60 % of the most
    saturated one's chroma; the most frequent of these is the candle colour. A JPEG / anti-aliasing blend (darker or
    greyer than the candle) is frequent but not saturated, so it is not taken. Falls back to candle_colours()."""
    x0,y0,x1,y1 = plot
    bins = Counter()
    for y in range(y0,y1+1,2):
        for x in range(x0,x1+1,2):
            rgb = image.getpixel((x,y))[:3]
            if _saturated(rgb):
                bins[tuple(v//16*16+8 for v in rgb)] += 1
    out = []
    for lo,hi in (_GREEN_HUES,_RED_HUES):
        group = []
        for colour,n in bins.items():
            h = _hue_of(colour)
            if lo <= h <= hi if lo <= hi else (h >= lo or h <= hi):
                group.append((n,colour))
        if not group:
            return candle_colours(image,plot)
        top = max(n for n,_ in group)
        group = [(n,c) for n,c in group if n >= .1*top]
        best_chroma = max(max(c)-min(c) for _,c in group)
        group = [(n,c) for n,c in group if max(c)-min(c) >= .6*best_chroma]
        out.append(max(group)[1])
    return out


def _ink_map(image, plot, colours, tolerance, *, chroma_share=.4, hue_diff=45):
    """{(x, y): colour index} of the pane pixels within `tolerance` of a candle colour (cached per RGB value).
    X1.2 colour consistency: a pixel also needs at least `chroma_share` of its candle colour's chroma (max - min channel)
    and, when that colour is saturated, a hue within `hue_diff` degrees: grey text and icons near a dark candle colour
    are not candle ink."""
    x0,y0,x1,y1 = plot
    pixels = image.load()
    cache, ink, limit = {}, {}, tolerance**2
    chroma = [max(c)-min(c) for c in colours]
    hues = [_hue_of(c) for c in colours]
    for y in range(y0,y1+1):
        for x in range(x0,x1+1):
            rgb = pixels[x,y][:3]
            c = cache.get(rgb,-1)
            if c == -1:
                d = [sum((a-b)**2 for a,b in zip(rgb,col)) for col in colours]
                k = min(range(len(colours)),key=d.__getitem__)
                own = max(rgb)-min(rgb)
                ok = d[k] <= limit and own >= chroma_share*chroma[k]
                if ok and chroma[k] >= 40 and own >= 20:
                    dh = abs(_hue_of(rgb)-hues[k])
                    ok = min(dh,360-dh) <= hue_diff
                c = cache[rgb] = k if ok else None
            if c is not None:
                ink[(x,y)] = c
    return ink


def _components(ink):
    """8-connected components of the ink pixels, as lists of (x, y), in a deterministic order (by first pixel)."""
    seen, out = set(), []
    for start in sorted(ink):
        if start in seen:
            continue
        seen.add(start)
        stack, comp = [start], []
        while stack:
            x,y = stack.pop()
            comp.append((x,y))
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    n = (x+dx,y+dy)
                    if n in ink and n not in seen:
                        seen.add(n)
                        stack.append(n)
        out.append(comp)
    return out


def _power(signal, period):
    """Periodogram power of `signal` (mean removed) at `period` (fractional pixels), by complex Horner summation."""
    import cmath
    z = cmath.exp(-2j*cmath.pi/period)
    acc = 0j
    for v in reversed(signal):
        acc = acc*z+v
    return abs(acc)**2


def bar_pitch(ink, plot, policy=None):
    """X1.1: the bar pitch (px from one candle to the next, fractional) read from the image.

    Signal: per pane column, the square root of the number of rows where ink starts (ink in this column, none in the
    column to its left): the left edges of candle bodies and wicks, which repeat once per bar whether candles touch or
    not. The periodogram (the Fourier form of the autocorrelation) is searched over `extract_min_pitch_px` ..
    `extract_max_pitch_px` (at most a sixth of the inked span) and refined around the peak. An edge train also has power
    at pitch / 2, pitch / 3 (a body edge and a wick edge half a bar apart make pitch / 2 strong), and on whole columns a
    period P under 2 px shows at its alias P / (P - 1); so the largest k x peak (k = 2..4, also from the peak's alias)
    whose power is >= `extract_harmonic_share` x the peak's is the pitch (a true pitch has almost no power at 2 x itself).
    Returns {"pitch", "power_share", "strength", "method"} or None (fewer than 8 inked columns)."""
    from ew_types import Policy
    policy = policy or Policy()
    xs = sorted({x for x,_ in ink})
    if len(xs) < 8:
        return None
    xa,xb = xs[0],xs[-1]
    rows = {}
    for (x,y) in ink:
        if (x-1,y) not in ink:
            rows[x] = rows.get(x,0)+1
    signal = [rows.get(x,0)**.5 for x in range(xa,xb+1)]
    mean = sum(signal)/len(signal)
    signal = [v-mean for v in signal]
    span = xb-xa+1
    lo = policy.extract_min_pitch_px
    hi = min(policy.extract_max_pitch_px,max(lo+1,span/6))
    steps = 600
    coarse = [(_power(signal,p),p) for p in (1/(1/hi+(1/lo-1/hi)*i/steps) for i in range(steps+1))]

    def refine(period, width=.08, n=120):
        cands = [p for p in (period*(1-width+2*width*i/n) for i in range(n+1)) if p >= lo]
        return max(((_power(signal,p),p) for p in cands),default=(0.0,period))

    best_power,best = refine(max(coarse)[1])
    pitch,share = best,1.0
    bases = [best]+([best/(best-1)] if best < 3 else [])
    for k in (2,3,4,5,6):
        for b in bases:
            if k*b > hi*1.02 or k*b < lo:
                continue
            pw,p = refine(k*b,width=.04,n=60)
            if pw >= policy.extract_harmonic_share*best_power and p > pitch:
                pitch,share = p,pw/best_power
    total = sum(v*v for v in signal) or 1.0
    return {"pitch":round(pitch,3),"power_share":round(share,3),"strength":round(best_power/(total*len(signal)),4),
            "method":"periodogram of the column edge signal (autocorrelation equivalent)"}


def _runs(ys, gap=1):
    """Vertical runs of sorted ys: [[top, bottom]]; rows more than `gap` px apart start a new run."""
    out = []
    for y in ys:
        if out and y-out[-1][1] <= gap:
            out[-1][1] = y
        else:
            out.append([y,y])
    return out


def _bbox(pixels):
    xs = [p[0] for p in pixels]
    ys = [p[1] for p in pixels]
    return [min(xs),min(ys),max(xs),max(ys)]


def _classify_component(comp, plot, pitch, policy):
    """X1.2 shape tests of one 8-connected component: None (may hold candles) or (kind, reason)."""
    x0,y0,x1,y1 = _bbox(comp)
    w,h = x1-x0+1,y1-y0+1
    if len(comp) < policy.extract_speck_px:
        return ("speck",f"{len(comp)} px, below {policy.extract_speck_px}")
    fill = len(comp)/(w*h)
    touches = x0 <= plot[0]+1 or x1 >= plot[2]-1
    if touches and w >= 2*pitch and fill >= policy.extract_tag_fill:
        return ("tag",f"filled box {w}x{h} px touching the pane side (price / High / Low / last-price tag)")
    cols, rows = {}, {}
    for x,y in comp:
        cols.setdefault(x,[]).append(y)
        rows.setdefault(y,[]).append(x)
    if w >= 3*pitch and h >= 5:
        top = sum(1 for x in cols if min(cols[x]) == y0)
        bottom = sum(1 for x in cols if max(cols[x]) == y1)
        left = sum(1 for y in rows if min(rows[y]) == x0)
        right = sum(1 for y in rows if max(rows[y]) == x1)
        if min(top,bottom) >= .9*w and min(left,right) >= .9*h:
            return ("box",f"rectangle {w}x{h} px with four straight edges (button / label box)")
    gap = max(3,round(.25*h))
    split_cols = sum(1 for ys in cols.values() if len(_runs(sorted(ys),gap)) >= 2)
    if split_cols >= 2 and split_cols >= policy.extract_glyph_share*len(cols):
        return ("glyph",f"{split_cols} of {len(cols)} columns hold two separate strokes (text / icon)")
    return None


def _measure(columns, ink, bull, price):
    """One candle from its columns [(x, sorted ys)]: geometry, colour (majority) and prices, as digitize() reads them."""
    ys = [y for _,c in columns for y in c]
    votes = Counter(ink[(x,y)] for x,c in columns for y in c)
    colour = votes.most_common(1)[0][0]
    widths = Counter(ys)
    full = max(widths.values())
    body = sorted(y for y,n in widths.items() if n >= max(2,full*.6)) or [min(ys)]
    top,bottom = min(ys),max(ys)
    rising = colour == bull
    open_y,close_y = (body[-1],body[0]) if rising else (body[0],body[-1])
    xs = [x for x,_ in columns]
    return {"x":round(sum(xs)/len(xs)),"x_range":[xs[0],xs[-1]],
            "pixels":{"high":top,"low":bottom,"open":open_y,"close":close_y},
            "open":price(open_y),"high":price(top),"low":price(bottom),"close":price(close_y),
            "rising":rising,"approximate":True,"split":False,"_xc":sum(xs)/len(xs),"_n":len(ys),"_cols":columns}


def _group_widths(comp):
    """Widths of the runs of consecutive inked columns of one component."""
    xs = sorted({x for x,_ in comp})
    out, run = [], 1
    for a,b in zip(xs,xs[1:]):
        if b == a+1:
            run += 1
        else:
            out.append(run)
            run = 1
    out.append(run)
    return out


def _split_component(comp, pitch, policy, single=None):
    """X1.1: a component's column groups, cut into single candles wherever a group is wider than
    max_candle_width_pitch x pitch. A run of k touching candles is k x pitch less one blank gap wide (gap = pitch -
    `single`, the typical single-candle width, negative when blur widens candles), so k = round((width + gap) / pitch)
    (round(width / pitch) without `single`); k < 2 is one (blurred) candle. The cuts lie midway between the wick
    columns (the tallest column near each even centre). Returns [(columns, was_split)], columns = [(x, sorted ys)]."""
    cols = {}
    for x,y in comp:
        cols.setdefault(x,[]).append(y)
    xs = sorted(cols)
    groups, cur = [], [xs[0]]
    for x in xs[1:]:
        if x == cur[-1]+1:
            cur.append(x)
        else:
            groups.append(cur)
            cur = [x]
    groups.append(cur)
    out = []
    for g in groups:
        w = len(g)
        if w <= policy.max_candle_width_pitch*pitch:
            out.append(([(x,sorted(cols[x])) for x in g],False))
            continue
        k = round((w+pitch-single)/pitch) if single else round(w/pitch)
        if k < 2:
            out.append(([(x,sorted(cols[x])) for x in g],False))
            continue
        # Wick columns: near each even centre, the column with the tallest ink (a candle's wick, an OHLC bar's stem);
        # the cut lies midway between neighbouring wick columns.
        reach = max(1,int(pitch/3))
        extent = [max(cols[x])-min(cols[x])+1 for x in g]
        centres = []
        for i in range(k):
            ideal = (i+.5)*w/k
            lo_j = max(centres[-1]+1 if centres else 0,int(ideal-reach))
            window = list(range(lo_j,min(w,int(ideal+reach)+1))) or [min(w-1,max(0,round(ideal)))]
            centres.append(max(window,key=lambda j:(extent[j],-abs(j-ideal))))
        cuts = sorted({min(w-1,max(1,(a+b+1)//2)) for a,b in zip(centres,centres[1:])})
        bounds = [0,*cuts,w]
        for a,b in zip(bounds,bounds[1:]):
            if b > a:
                out.append(([(x,sorted(cols[x])) for x in g[a:b]],True))
    return out


def _join_pieces(cands, ink, bull, price, policy):
    """X1.2: a drawn line or a dotted price line crossing a candle cuts it into pieces stacked in one time column. Pieces
    whose columns overlap (by at least half the narrower) and whose vertical gap is at most extract_join_gap_px are one
    candle again (vertical only: two candles side by side are never merged)."""
    cands = sorted(cands,key=lambda c:(c["x_range"][0],c["pixels"]["high"]))
    changed = True
    while changed:
        changed = False
        for i,a in enumerate(cands):
            for j in range(i+1,len(cands)):
                b = cands[j]
                if b["x_range"][0] > a["x_range"][1]:
                    break
                overlap = min(a["x_range"][1],b["x_range"][1])-max(a["x_range"][0],b["x_range"][0])+1
                narrow = min(a["x_range"][1]-a["x_range"][0],b["x_range"][1]-b["x_range"][0])+1
                gap = max(a["pixels"]["high"],b["pixels"]["high"])-min(a["pixels"]["low"],b["pixels"]["low"])-1
                if overlap*2 >= narrow and gap <= policy.extract_join_gap_px:
                    cols = {}
                    for x,ys in a["_cols"]+b["_cols"]:
                        cols.setdefault(x,set()).update(ys)
                    merged = _measure([(x,sorted(cols[x])) for x in sorted(cols)],ink,bull,price)
                    merged["split"] = a["split"] or b["split"]
                    if a.get("_fragment") and b.get("_fragment"):
                        merged["_fragment"] = True
                    cands[i] = merged
                    del cands[j]
                    changed = True
                    break
            if changed:
                break
    return cands


def _near(sorted_xs, x, distance):
    """True when a value of `sorted_xs` lies within `distance` of x (strictly)."""
    from bisect import bisect_left
    k = bisect_left(sorted_xs,x)
    return any(0 <= j < len(sorted_xs) and abs(sorted_xs[j]-x) < distance for j in (k-1,k))


def _series(cands, pitch, policy):
    """X1.2 continuity in time and price. Candidates are linked when they are 0.5 .. extract_link_bars pitches apart and
    their price ranges lie within extract_link_gap_ranges x the median candle height (at least header_gap px). The
    series is the best linked path through time (one candidate per time column, see below). Another linked run joins
    only with >= extract_min_chain candles, in time columns the series leaves free, either before / after the series
    starting near its end price, or in a hole of the series meeting its price; a run wholly above / below the series by
    more than header_gap is header / footer. One time column holds one candle. Returns (kept indices sorted by x,
    {index: (kind, reason)})."""
    n = len(cands)
    heights = sorted(c["pixels"]["low"]-c["pixels"]["high"]+1 for c in cands)
    gap_px = max(policy.header_gap,policy.extract_link_gap_ranges*heights[len(heights)//2])
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(n),key=lambda i:(cands[i]["_xc"],cands[i]["pixels"]["high"]))
    for pos,a in enumerate(order):
        for b in order[pos+1:]:
            dx = (cands[b]["_xc"]-cands[a]["_xc"])/pitch
            if dx > policy.extract_link_bars:
                break
            if dx < .5:
                continue
            ta,ba = cands[a]["pixels"]["high"],cands[a]["pixels"]["low"]
            tb,bb = cands[b]["pixels"]["high"],cands[b]["pixels"]["low"]
            if max(ta,tb)-min(ba,bb) <= gap_px:
                parent[find(a)] = find(b)
    # The series: the best path through time (dynamic programming over the candidates in x order). A step goes to a
    # candidate 0.5 .. extract_link_bars pitches later whose price range is within the link gap; the score counts the time
    # columns covered, less half a point per link-gap of price jump and per skipped column. Text, legends and tags
    # beside the series add candidates but not time columns, so the path stays on the candles.
    score, prev = {}, {}

    def vgap(a, b):
        return max(0,max(cands[a]["pixels"]["high"],cands[b]["pixels"]["high"])
                   -min(cands[a]["pixels"]["low"],cands[b]["pixels"]["low"]))

    for pos,b in enumerate(order):
        score[b],prev[b] = 1.0,None
        for a in reversed(order[:pos]):
            dx = (cands[b]["_xc"]-cands[a]["_xc"])/pitch
            if dx > policy.extract_link_bars:
                break
            if dx < .5 or vgap(a,b) > gap_px:
                continue
            s = score[a]+1-.5*vgap(a,b)/gap_px-.5*max(0,round(dx)-1)
            if s > score[b]:
                score[b],prev[b] = s,a
    end = max(order,key=lambda i:(score[i],-cands[i]["_xc"]))
    main = []
    while end is not None:
        main.append(end)
        end = prev[end]
    on_path = set(main)
    chains = {}
    for i in order:
        if i not in on_path:
            chains.setdefault(find(i),[]).append(i)
    ranked = [None]+sorted(chains.values(),key=lambda ch:(-len(ch),cands[ch[0]]["_xc"]))
    rejected = {}

    def extent(ch):
        return (min(cands[i]["pixels"]["high"] for i in ch),max(cands[i]["pixels"]["low"] for i in ch),
                min(cands[i]["_xc"] for i in ch),max(cands[i]["_xc"] for i in ch))

    reach = policy.extract_link_bars+.5
    pending = ranked[1:]
    while True:                  # a run that continues the series joins; repeat while the series grows
        joined, left_over, verdicts = False, [], {}
        for ch in pending:
            top,bottom,left,right = extent(main)
            ctop,cbottom,cleft,cright = extent(ch)
            slots = sorted(cands[j]["_xc"] for j in main)
            taken = sum(1 for i in ch if _near(slots,cands[i]["_xc"],.5*pitch))
            at_end = cleft > right or cright < left
            if at_end:
                # A run before / after the series (after a price gap, or past bars hidden by a panel: the bar count check
                # then sees the hole) must start within 4 x the link gap of the series' end candle in price: header
                # text beside the first candle is not a continuation.
                a,b = (max(main,key=lambda j:cands[j]["_xc"]),min(ch,key=lambda j:cands[j]["_xc"])) if cleft > right \
                    else (min(main,key=lambda j:cands[j]["_xc"]),max(ch,key=lambda j:cands[j]["_xc"]))
                jump = max(cands[a]["pixels"]["high"],cands[b]["pixels"]["high"]) \
                    - min(cands[a]["pixels"]["low"],cands[b]["pixels"]["low"])
                at_end = jump <= 4*gap_px
            inside = cleft > left and cright < right
            if inside:
                # A run in a hole of the series (bars hidden by a button) must meet the series' price near the hole.
                width = max(reach,len(ch))*pitch
                near = [j for j in main if cleft-width <= cands[j]["_xc"] <= cright+width]
                ntop = min((cands[j]["pixels"]["high"] for j in near),default=top)
                nbottom = max((cands[j]["pixels"]["low"] for j in near),default=bottom)
                continuous = max(ctop,ntop)-min(cbottom,nbottom) <= gap_px
            if len(ch) < policy.extract_min_chain:
                why = ("isolated","not continuous in time and price with the candle series")
            elif taken*2 >= len(ch):
                why = ("off_series","a second object in time columns the candle series already fills")
            elif cbottom < top-policy.header_gap and not at_end:
                why = ("header",f"wholly above the series' highest high by more than {policy.header_gap} px")
            elif ctop > bottom+policy.header_gap and not at_end:
                why = ("footer",f"wholly below the series' lowest low by more than {policy.header_gap} px")
            elif not at_end and not (inside and continuous):
                why = ("isolated","separated from the candle series in time or price")
            else:
                main.extend(ch)
                joined = True
                continue
            verdicts[id(ch)] = why
            left_over.append(ch)
        pending = left_over
        if not joined:
            break
    for ch in pending:
        for i in ch:
            rejected[i] = verdicts[id(ch)]
    # One time column = one candle: two kept candidates under half a pitch apart -> keep the one nearer its neighbours.
    main.sort(key=lambda i:(cands[i]["_xc"],cands[i]["pixels"]["high"]))
    keep = []
    for i in main:
        if keep and cands[i]["_xc"]-cands[keep[-1]]["_xc"] < .5*pitch:
            j = keep[-1]
            others = [k for k in main if k not in (i,j) and abs(cands[k]["_xc"]-cands[i]["_xc"]) <= 3*pitch]
            if others:
                mid = sum((cands[k]["pixels"]["high"]+cands[k]["pixels"]["low"])/2 for k in others)/len(others)

                def dist(k):
                    return abs((cands[k]["pixels"]["high"]+cands[k]["pixels"]["low"])/2-mid)
            else:
                def dist(k):
                    return -cands[k]["_n"]
            loser = i if dist(i) > dist(j) else j
            rejected[loser] = ("off_series","a second object in one candle's time column")
            if loser == j:
                keep[-1] = i
            continue
        keep.append(i)
    return keep,rejected


def read_chart_tags(image, plot, *, axis_box=None, policy=None, words=None):
    """X1.3: the chart's own High / Low tags read by OCR (tesseract) near the price axis.

    A tag is a word ending in "high" / "low" (at most 6 letters, so an icon glued to the word still reads) with a number
    on the same line to its right. `words`: OCR words [{"text", "conf", "box"}] in image pixels (tests); else tesseract
    runs on the right fifth of the image beside the pane. Returns {"ocr": bool, "high": {...} | None, "low": ...}, each
    tag {"price", "text", "y" (the number's centre row), "box"}; ocr False = tesseract is not installed."""
    import re
    from golden_extract import _value, ocr_available, ocr_words
    from ew_types import Policy
    policy = policy or Policy()
    out = {"ocr":False,"high":None,"low":None}
    x0,y0,x1,y1 = plot
    if words is None:
        if not ocr_available():
            return out
        right_edge = x1 if axis_box is None else min(axis_box[0],x1)
        left = int(max(x0,right_edge-.2*image.width))
        top,bottom = max(0,y0-10),min(image.height,y1+11)
        crop = image.crop((left,top,image.width,bottom))
        got = ocr_words(crop,scale=policy.golden_ocr_scale,psm=11,max_px=policy.golden_ocr_max_px) or []
        words = [{**w,"box":(w["box"][0]+left,w["box"][1]+top,w["box"][2]+left,w["box"][3]+top)} for w in got]
    out["ocr"] = True
    numbers = [(w,_value(w["text"])) for w in words]
    numbers = [(w,v) for w,v in numbers if v is not None]
    for w in words:
        text = w["text"].strip()
        m = re.search(r"(high|low)$",text.lower())
        if not m or len(text) > 6 or out[m.group(1)] is not None:
            continue
        bx0,by0,bx1,by1 = w["box"]
        cy,hgt = (by0+by1)/2,by1-by0
        right = [(n["box"][0]-bx1,n["box"][0],n,v) for n,v in numbers
                 if n["box"][0] >= bx0 and abs((n["box"][1]+n["box"][3])/2-cy) <= max(4,.6*hgt)]
        if right:
            _,_,n,v = min(right,key=lambda r:(r[0],r[1]))
            out[m.group(1)] = {"price":v,"text":n["text"],"y":(n["box"][1]+n["box"][3])/2,
                               "box":[round(bx0),round(min(by0,n["box"][1])),round(n["box"][2]),
                                      round(max(by1,n["box"][3]))]}
    return out


def _dash_components(boxes, policy):
    """X1.2: indices of the components of drawn horizontal dashed lines - at least Policy.extract_dash_min components
    with the same top and bottom pixel rows (+-1 px) and the same width (+-1 px), each wider than tall; real candles do
    not repeat one box."""
    drop = set()
    for i,(x0,y0,x1,y1) in enumerate(boxes):
        if x1-x0 < 1 or y1-y0 > x1-x0:
            continue                                         # a dash is wider than tall (a wick piece is not)
        near = [j for j,(a0,b0,a1,b1) in enumerate(boxes)
                if abs(b0-y0) <= 1 and abs(b1-y1) <= 1 and abs((a1-a0)-(x1-x0)) <= 1]
        if len(near) >= int(policy.extract_dash_min):
            drop |= set(near)
    return drop


def extract_candles(image_path, plot, price_axis, *, scale="linear", colours=None, bull=None, tolerance=70,
                    policy=None, axis_box=None, last_price=None, latest_shown=None, tags=None, ocr=True, words=None):
    """Prompt 12, PART X1: candles read from a screenshot with the bar pitch, object rejection and sanity checks.

    Inputs as digitize() (pane box `plot`, >= 3 `price_axis` anchors, `scale`, optional `colours` / `bull`), plus:
      axis_box      [x0, y0, x1, y1] of the price-axis strip: the last-price label is read there (last_price_label)
      last_price    the last-price label value read by the caller (else the pixel reading in axis_box)
      latest_shown  True when the chart shows the latest bar (no scroll-to-latest control); None = not known
      tags          {"high": price, "low": price} read by the caller; else OCR (when `ocr` and tesseract is installed;
                    `words` = OCR words given by a test instead of running tesseract)

    Result (a superset of digitize()'s keys, so a digitize() caller can use it unchanged when status is OK):
      status        "OK" | "FAILED"; FAILED = no wave count may be made from these candles, `reasons` say why
      reasons       [str], one per failed check
      candles       [{x, x_range, pixels{high,low,open,close}, open, high, low, close, rising, approximate, split}]
      colours, bull_colour, median_width, price_resolution, note      (as digitize())
      pitch         {"pitch" px per bar, "power_share", "strength", "method"} or None
      bars          {"extracted", "expected_from_span", "pane_width_bars", "max_width_pitch", "hidden_behind_objects"}
      checks        [{"id", "status" PASS | FAIL | NOT_CHECKED, "expected", "found", "tolerance", "detail"}], ids
                    X1-PITCH, X1-MIN-CANDLES, X1-BARS, X1-HIGH-TAG, X1-LOW-TAG, X1-LAST-IN-RANGE, X1-LAST-CANDLE
      rejected      [{"kind" line | speck | tag | box | glyph | header | footer | isolated | off_series, "box", "reason"}]
      tags          {"high", "low", "last", "ocr"}: the chart labels the checks used (with their source)
      edges         {"top_clipped", "bottom_clipped", "left_edge", "right_edge"}: candles touching the pane's edges
                    (price or time cut off by the chart: an origin there cannot be verified)
    A poor image gives a FAILED result, not an exception (only an invalid pane box / axis raises). Prices are pixel
    readings (APPROXIMATE). Deterministic: the same image and inputs give the same result."""
    from PIL import Image
    from ew_types import Policy
    policy = policy or Policy()
    with Image.open(image_path) as source:
        image = source.convert("RGB")
    x0,y0,x1,y1 = (int(v) for v in plot)
    if not (0 <= x0 < x1 < image.width and 0 <= y0 < y1 < image.height):
        raise ValueError("Invalid price pane box")
    plot = (x0,y0,x1,y1)
    _,price = price_mapping(price_axis,scale)
    resolution = abs(price(y0)-price(y0+1))
    if colours is None:
        colours = core_colours(image,plot)
        if bull is None:
            bull = 0 if colours[0][1]-colours[0][0] >= colours[1][1]-colours[1][0] else 1
    elif bull is None:
        bull = 0
    colours = [tuple(c) for c in colours]
    raw = _ink_map(image,plot,colours,tolerance,chroma_share=policy.extract_chroma_share,hue_diff=policy.extract_hue_diff)
    # A dashed / dotted price line is at most 3 px thick; short candles crossing its rows (vertical runs of 4+ px) stay.
    ink = _strip_lines(raw,x1-x0+1,y1-y0+1,dash_thickness=3)
    rejected = []
    for comp in _components({p:c for p,c in raw.items() if p not in ink}):
        if len(comp) >= policy.extract_speck_px:
            rejected.append({"kind":"line","box":_bbox(comp),"reason":"thin horizontal / dashed line or label edge"})
    checks = []

    def check(cid, status, detail, expected=None, found=None, tol=None):
        checks.append({"id":cid,"status":status,"expected":expected,"found":found,"tolerance":tol,"detail":detail})

    # The pitch is read from components of at least 2 x extract_speck_px pixels (anti-aliased text leaves 1-2 px specks
    # that would add an edge pattern of their own).
    all_comps = _components(ink)
    boxes = [_bbox(c) for c in all_comps]
    dashes = _dash_components(boxes,policy)
    if dashes:
        gone = [boxes[i] for i in sorted(dashes)]
        rejected.append({"kind":"line","box":[min(b[0] for b in gone),min(b[1] for b in gone),max(b[2] for b in gone),
                                              max(b[3] for b in gone)],
                         "reason":f"{len(gone)} dashes of a drawn horizontal line (same rows and width)"})
        for i in dashes:
            for q in all_comps[i]:
                ink.pop(q,None)
        all_comps = [c for i,c in enumerate(all_comps) if i not in dashes]
    solid = 2*policy.extract_speck_px
    est = bar_pitch({p:ink[p] for comp in all_comps if len(comp) >= solid for p in comp},plot,policy)
    cands, specks = [], 0
    if est:
        survivors, fragments = [], []
        for comp in all_comps:
            why = _classify_component(comp,plot,est["pitch"],policy)
            if why is None:
                survivors.append(comp)
            elif why[0] == "speck":
                fragments.append(comp)      # may be the end of a wick cut off by a drawn line: joined below or dropped
            else:
                rejected.append({"kind":why[0],"box":_bbox(comp),"reason":why[1]})
        # Ink inside a rejected tag / box (its text, an icon in it) belongs to that object.
        frames = [r["box"] for r in rejected if r["kind"] in ("tag","box")]

        def framed(comp):
            a,b,c,d = _bbox(comp)
            return next((f for f in frames if f[0]-2 <= a and c <= f[2]+2 and f[1]-2 <= b and d <= f[3]+2),None)

        kept = []
        for comp in survivors:
            f = framed(comp)
            if f is None:
                kept.append(comp)
            else:
                rejected.append({"kind":"tag","box":_bbox(comp),"reason":f"inside the rejected tag / box {f}"})
        survivors = kept
        # The pitch again without the rejected objects (text and tags add edges of their own).
        est = bar_pitch({p:ink[p] for comp in survivors if len(comp) >= solid for p in comp},plot,policy) or est
        # The typical single-candle width: the median width of the column groups no wider than a pitch + 1 px.
        singles = sorted(w for comp in survivors if len(comp) >= solid for w in _group_widths(comp)
                         if w <= est["pitch"]+1)
        single = singles[len(singles)//2] if len(singles) >= 8 else None
        for comp in survivors:
            for columns,was_split in _split_component(comp,est["pitch"],policy,single):
                c = _measure(columns,ink,bull,price)
                c["split"] = was_split
                cands.append(c)
        for comp in fragments:
            cols = {}
            for x,y in comp:
                cols.setdefault(x,[]).append(y)
            c = _measure([(x,sorted(cols[x])) for x in sorted(cols)],ink,bull,price)
            c["_fragment"] = True
            cands.append(c)
        cands = _join_pieces(cands,ink,bull,price,policy)
        specks = sum(1 for c in cands if c.get("_fragment"))
        cands = [c for c in cands if not c.get("_fragment")]
    if specks:
        rejected.append({"kind":"speck","box":None,"reason":f"{specks} specks under {policy.extract_speck_px} px"})
    candles, xs = [], []
    if cands:
        keep,why = _series(cands,est["pitch"],policy)
        for i,(kind,reason) in sorted(why.items()):
            c = cands[i]
            rejected.append({"kind":kind,"box":[c["x_range"][0],c["pixels"]["high"],c["x_range"][1],c["pixels"]["low"]],
                             "reason":reason})
        candles = [cands[i] for i in keep]
        xs = [c["_xc"] for c in candles]
        for c in cands:
            c.pop("_xc",None)
            c.pop("_n",None)
            c.pop("_cols",None)
    # ---- X1.3 sanity checks ----
    tol = policy.extract_price_tolerance_px*resolution
    if est is None:
        check("X1-PITCH","FAIL","no bar pitch: fewer than 8 inked columns in the pane")
    else:
        check("X1-PITCH","PASS",f"bar pitch {est['pitch']:.2f} px ({est['method']})",found=est["pitch"])
    n = len(candles)
    check("X1-MIN-CANDLES","PASS" if n >= policy.extract_min_candles else "FAIL",
          f"{n} candles extracted (at least {policy.extract_min_candles} needed)",
          expected=policy.extract_min_candles,found=n)
    bars = {"extracted":n,"expected_from_span":None,"pane_width_bars":None,"max_width_pitch":None}
    if est and n >= 2:
        pitch = est["pitch"]
        expected = (xs[-1]-xs[0])/pitch+1
        # Bars hidden behind a rejected object (legend / header text, an icon, a tag) are not visible, not missing: a
        # gap between two candles that such an object's columns overlap is taken out of the expected count.
        covers = [r["box"] for r in rejected if r.get("box") and r["kind"] in ("tag","box","glyph","header")]
        hidden = 0.0
        for a,b in zip(xs,xs[1:]):
            if b-a > 1.5*pitch and any(bx[0] <= b and bx[2] >= a for bx in covers):
                hidden += (b-a)/pitch-1
        expected -= hidden
        widths = [c["x_range"][1]-c["x_range"][0]+1 for c in candles]
        bars.update(expected_from_span=round(expected,1),pane_width_bars=round((x1-x0+1)/pitch,1),
                    max_width_pitch=round(max(widths)/pitch,2),hidden_behind_objects=round(hidden,1))
        dev = abs(n-expected)/expected
        check("X1-BARS","PASS" if dev <= policy.extract_bar_count_tolerance else "FAIL",
              f"{n} candles vs {expected:.1f} expected from their span / pitch ({dev:.1%} apart, limit "
              f"{policy.extract_bar_count_tolerance:.0%}; {hidden:.0f} bars hidden behind chart text / icons)",
              expected=round(expected,1),found=n,tol=policy.extract_bar_count_tolerance)
    else:
        check("X1-BARS","NOT_CHECKED","no pitch or fewer than two candles")
    # The chart's own labels.
    labels = {"high":None,"low":None,"last":None,"ocr":None}
    if tags:
        for k in ("high","low"):
            if tags.get(k) is not None:
                labels[k] = {"price":float(tags[k]),"source":"CALLER"}
        labels["ocr"] = "CALLER"
    elif ocr:
        got = read_chart_tags(image,plot,axis_box=axis_box,policy=policy,words=words)
        labels["ocr"] = got["ocr"]
        for k in ("high","low"):
            t = got.get(k)
            if t is None:
                continue
            # A tag is drawn at its own price level: the OCR value must agree with the number's pixel row (a misread
            # digit moves the value by far more than the tag's height).
            at = price(t["y"])
            height = max(8,t["box"][3]-t["box"][1])
            if abs(at-t["price"]) <= height*resolution:
                labels[k] = {**t,"source":"OCR","price_at_row":round(at,2)}
            else:
                rejected.append({"kind":"tag","box":t["box"],
                                 "reason":f"{k} tag read as {t['text']} but drawn at {at:,.2f}: OCR misread, not used"})
    if last_price is not None:
        labels["last"] = {"price":float(last_price),"source":"CALLER"}
    elif axis_box:
        got = last_price_label(image_path,axis_box,colours,min_fill=policy.price_label_min_fill,
                               height_px=policy.price_label_height_px)
        if got:
            labels["last"] = {"price":price(got["y"]),"y":got["y"],"box":got["box"],"source":"PIXELS"}
    hi = max((c["high"] for c in candles),default=None)
    lo = min((c["low"] for c in candles),default=None)
    for k,cid,found in (("high","X1-HIGH-TAG",hi),("low","X1-LOW-TAG",lo)):
        t = labels[k]
        if t is None:
            why = ("tesseract is not installed" if labels["ocr"] is False else
                   "OCR switched off and no caller value" if labels["ocr"] is None else "no readable tag on the chart")
            check(cid,"NOT_CHECKED",f"chart {k.title()} tag not read: {why}")
        elif found is None:
            check(cid,"FAIL",f"no candles to compare with the chart's {k.title()} tag",expected=t["price"])
        else:
            ok = abs(found-t["price"]) <= tol
            check(cid,"PASS" if ok else "FAIL",f"extracted {'max' if k == 'high' else 'min'} {found:,.2f} vs the "
                  f"chart's {k.title()} tag {t['price']:,.2f} (limit {tol:,.2f})",expected=t["price"],
                  found=round(found,2),tol=tol)
    t = labels["last"]
    if t is None or not candles:
        why = "no last-price label (give axis_box or last_price)" if t is None else "no candles"
        check("X1-LAST-IN-RANGE","NOT_CHECKED",why)
        check("X1-LAST-CANDLE","NOT_CHECKED",why)
    else:
        v = t["price"]
        ok = lo-tol <= v <= hi+tol
        check("X1-LAST-IN-RANGE","PASS" if ok else "FAIL",f"last-price label {v:,.2f} vs the extracted range "
              f"{lo:,.2f}-{hi:,.2f}",expected=v,found=[round(lo,2),round(hi,2)],tol=tol)
        if latest_shown:
            # As screenshot_integrity (B7): the label must lie on the last candle (its low-high range +- tolerance).
            last = candles[-1]
            ok = last["low"]-tol <= v <= last["high"]+tol
            check("X1-LAST-CANDLE","PASS" if ok else "FAIL",f"last-price label {v:,.2f} vs the last candle "
                  f"{last['low']:,.2f}-{last['high']:,.2f} (close read {last['close']:,.2f}; limit {tol:,.2f})",
                  expected=v,found=[round(last["low"],2),round(last["high"],2)],tol=tol)
        else:
            check("X1-LAST-CANDLE","NOT_CHECKED","the latest bar is not known to be on screen" if latest_shown is None
                  else "the chart does not show the latest bar")
    reasons = [f"{c['id']}: {c['detail']}" for c in checks if c["status"] == "FAIL"]
    # Where the candles meet the pane's edges (for K-X3 / prompt 6 N5: an origin cut off by the chart is UNVERIFIED).
    # Rejected candle-coloured objects touching the pane top count too: candles running under a header at the edge.
    hidden_top = [r for r in rejected if r.get("box") and r["kind"] in ("header","off_series","isolated")
                  and r["box"][1] <= y0+1]
    edges = {"top_clipped":any(c["pixels"]["high"] <= y0+1 for c in candles) or bool(hidden_top),
             "bottom_clipped":any(c["pixels"]["low"] >= y1-1 for c in candles),
             "left_edge":bool(candles) and candles[0]["x_range"][0] <= x0+1,
             "right_edge":bool(candles) and candles[-1]["x_range"][1] >= x1-1}
    widths = sorted(c["x_range"][1]-c["x_range"][0]+1 for c in candles) or [0]
    return {"status":"FAILED" if reasons else "OK","reasons":reasons,"candles":candles,
            "colours":[list(c) for c in colours],"bull_colour":bull,"median_width":widths[len(widths)//2],
            "price_resolution":resolution,"pitch":est,"bars":bars,"checks":checks,"rejected":rejected,"tags":labels,
            "edges":edges,"note":"Screenshot estimates: one pixel is the price resolution; candle times are not read."}


def extraction_proof(image_path, result, destination, *, min_width=1600):
    """X1.4 test artifact (never shown to the user): every extracted candle outlined (1 px, gold) on the original image,
    rejected objects outlined in magenta, and a caption strip below with the status, pitch and checks. The image is
    scaled up by a whole factor (nearest neighbour) to at least `min_width` px so thin outlines stay readable."""
    from math import ceil
    from PIL import Image, ImageDraw
    with Image.open(image_path) as source:
        base = source.convert("RGB")
    f = max(1,ceil(min_width/base.width))
    big = base.resize((base.width*f,base.height*f),Image.NEAREST)
    lines = [f"status {result['status']}  candles {len(result['candles'])}  pitch "
             f"{(result.get('pitch') or {}).get('pitch','-')} px  rejected objects {len(result['rejected'])}"]
    lines += [f"{c['id']}: {c['status']} - {c['detail']}" for c in result["checks"]]
    strip = 16*len(lines)+10
    canvas = Image.new("RGB",(big.width,big.height+strip),(255,255,255))
    canvas.paste(big,(0,0))
    draw = ImageDraw.Draw(canvas)
    for r in result["rejected"]:
        if r.get("box"):
            a,b,c,d = r["box"]
            draw.rectangle((a*f-1,b*f-1,(c+1)*f,(d+1)*f),outline=(255,0,255),width=1)
    for c in result["candles"]:
        draw.rectangle((c["x_range"][0]*f,c["pixels"]["high"]*f,(c["x_range"][1]+1)*f-1,(c["pixels"]["low"]+1)*f-1),
                       outline=(255,215,0),width=1)
    for i,text in enumerate(lines):
        draw.text((6,big.height+5+16*i),text,fill=(170,0,0) if ": FAIL" in text or "FAILED" in text else (0,0,0))
    canvas.save(destination)
    return {"file":str(destination),"scale":f}
