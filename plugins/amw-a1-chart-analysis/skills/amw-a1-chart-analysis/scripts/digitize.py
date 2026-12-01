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


def digitize(image_path, plot, price_axis, *, scale="linear", colours=None, bull=None, tolerance=70):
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
    columns = []
    for x in range(x0,x1+1):
        ink = [(y,c) for y in range(y0,y1+1) if (c:=_classify(image.getpixel((x,y)),colours,tolerance)) is not None]
        columns.append((x,ink))
    groups, current = [], []
    for x,ink in columns:
        if ink:
            current.append((x,ink))
        elif current:
            groups.append(current); current = []
    if current:
        groups.append(current)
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
                        "rising":rising})
    if len(candles) < 10:
        raise ValueError(f"Only {len(candles)} candles found; check the pane box and the candle colours")
    widths = sorted(c["x_range"][1]-c["x_range"][0]+1 for c in candles)
    return {"candles":candles,"colours":[list(c) for c in colours],"bull_colour":bull,
            "median_width":widths[len(widths)//2],"price_resolution":abs(price(y0)-price(y0+1)),
            "note":"Screenshot estimates: one pixel is the price resolution; candle times are not read."}
