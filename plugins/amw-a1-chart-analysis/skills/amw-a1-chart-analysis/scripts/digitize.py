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
