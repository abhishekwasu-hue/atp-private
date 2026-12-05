"""Prompt 12, T1 (render half): any OHLC list -> a synthetic chart screenshot with exact pixel truth.

render(bars, style) -> (PIL image, truth). The structure generator (synth_gen.py) builds the bars; this module only
draws them the way charting platforms do, with the objects that confuse a digitizer: header text in the candle colours,
a legend, High / Low tags touching the axis, a last-price label and its dotted line, drawn annotation lines and buttons.
Everything is deterministic from style["seed"]. Nothing here reads a real chart; the expected values come from the
generator (owner order T1: never from a person).

style keys (all optional):
  seed      int (default 0)              theme   "dark" | "light"         kind   "candles" | "ohlc"
  width     image width px (600-2400; default 1200)        height  image height px (default round(width * .5))
  header    instrument line + coloured change text          legend  indicator legend lines under the header
  tags      High / Low tags at the axis                     last_label  last-price label on the axis + dotted line
  lines     drawn annotation lines (two diagonals, one horizontal) in non-candle colours
  buttons   a rounded button with an icon and a notification dot, top-left in the pane
  jpeg      re-encode as JPEG (quality `jpeg_quality`, default 85) to blur thin candles like a phone screenshot

truth: {"plot" [x0, y0, x1, y1] (the price pane: candles only, no axis), "axis_box", "price_axis" [[price, y]] (>= 3
anchors, ascending price), "scale" "linear", "pitch" px per bar, "bars" [{"i", "x", "high", "low", "open", "close",
"y_high", "y_low"}], "price_resolution" (price per px), "last_price", "high_tag", "low_tag" (None when not drawn),
"colours" [bull, bear], "objects" [{"kind", "box"}] (every non-candle object drawn inside the pane), "style"}.
"""
from __future__ import annotations

import random

THEMES = {
    "dark": {"bg": (19, 23, 34), "bull": (8, 153, 129), "bear": (242, 54, 69), "text": (178, 181, 190),
             "grid": (32, 36, 48), "tag": (24, 48, 112), "tag_text": (255, 255, 255), "button": (54, 58, 69)},
    "light": {"bg": (255, 255, 255), "bull": (38, 166, 154), "bear": (239, 83, 80), "text": (19, 23, 34),
              "grid": (240, 243, 250), "tag": (41, 98, 255), "tag_text": (255, 255, 255), "button": (200, 204, 214)},
}
LINE_COLOURS = [(41, 98, 255), (255, 152, 0), (156, 39, 176)]      # blue, orange, violet annotation lines


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                     # Pillow < 10.1: fixed bitmap font
        return ImageFont.load_default()


def _text_box(draw, xy, text, font):
    box = draw.textbbox(xy, text, font=font)
    return [int(box[0]), int(box[1]), int(box[2]), int(box[3])]


def render(bars, style=None):
    """Draw `bars` (list of {"open", "high", "low", "close"}) in `style`; return (image, truth). See the module doc."""
    from io import BytesIO
    from PIL import Image, ImageDraw

    style = dict(style or {})
    rng = random.Random(style.get("seed", 0))
    theme = THEMES[style.get("theme", "dark")]
    kind = style.get("kind", "candles")
    if kind not in ("candles", "ohlc"):
        raise ValueError("kind must be candles or ohlc")
    width = int(style.get("width", 1200))
    height = int(style.get("height", round(width * .5)))
    if len(bars) < 2:
        raise ValueError("At least two bars are needed")
    unit = max(10, round(width * .011))                         # font size ~1.1% of the width
    font, small = _font(unit), _font(max(8, round(unit * .85)))
    axis_w = round(unit * 6.5)
    x0, x1 = round(width * .02), width - axis_w - 4
    y0, y1 = round(unit * .8), height - round(unit * 2.6)
    plot = [x0, y0, x1, y1]
    right_space = round((x1 - x0) * rng.uniform(.03, .08))     # empty future space after the last bar
    pitch = (x1 - x0 - right_space) / len(bars)
    # Price band: the header / legend / buttons band on top stays above the highest high (as platforms auto-scale).
    band = round(unit * (1.6 if style.get("header") else 0) + unit * (2.6 if style.get("legend") else 0)
                 + (unit * 2.4 if style.get("buttons") else 0)) + round(unit * 1.2)
    top_y, bottom_y = y0 + band, y1 - round(unit * 1.2)
    hi, lo = max(b["high"] for b in bars), min(b["low"] for b in bars)
    if hi <= lo:
        raise ValueError("The bars need a price range")
    span = (hi - lo) / max(1, bottom_y - top_y)

    def y_of(p):
        return top_y + (hi - p) / span

    def price(y):
        return hi - (y - top_y) * span

    image = Image.new("RGB", (width, height), theme["bg"])
    draw = ImageDraw.Draw(image)
    # Grid and axis ticks (round prices).
    raw_step = (hi - lo) / 6
    mag = 10 ** len(str(int(raw_step))) / 10 if raw_step >= 1 else 1
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw_step)
    ticks = []
    p = (int(price(y1) / step) + 1) * step
    while y_of(p) > y0 + unit:
        y = y_of(p)
        if y < y1 - unit:
            draw.line((x0, round(y), x1, round(y)), fill=theme["grid"])
            label = f"{p:,.2f}"
            box = _text_box(draw, (0, 0), label, small)
            draw.text((x1 + 8, round(y) - (box[3] + box[1]) / 2), label, fill=theme["text"], font=small)
            ticks.append([float(p), y])
        p += step
    objects = []
    bull, bear = theme["bull"], theme["bear"]
    out_bars = []
    body = max(1, min(round(pitch * .7), round(pitch) - 1))
    for i, b in enumerate(bars):
        xc = x0 + (i + .5) * pitch
        x = round(xc)
        ink = bull if b["close"] >= b["open"] else bear
        yh, yl = round(y_of(b["high"])), round(y_of(b["low"]))
        yo, yc = round(y_of(b["open"])), round(y_of(b["close"]))
        if kind == "candles":
            draw.line((x, yh, x, yl), fill=ink)
            left = round(xc - body / 2)
            top, bottom = min(yo, yc), max(yo, yc)
            draw.rectangle((left, top, left + body - 1, max(top, bottom)), fill=ink)
        else:
            tick = max(1, round(pitch * .35))
            draw.line((x, yh, x, yl), fill=ink)
            draw.line((x - tick, yo, x - 1, yo), fill=ink)
            draw.line((x + 1, yc, x + tick, yc), fill=ink)
        out_bars.append({"i": i, "x": xc, "open": b["open"], "high": b["high"], "low": b["low"], "close": b["close"],
                         "y_high": yh, "y_low": yl})
    last = bars[-1]["close"]
    last_ink = bull if bars[-1]["close"] >= bars[-1]["open"] else bear
    if style.get("lines"):
        for k in range(2):
            a, c = rng.randrange(len(bars) // 3), rng.randrange(len(bars) // 2, len(bars))
            pa, pc = bars[a]["low" if k else "high"], bars[c]["low" if k else "high"]
            pts = (round(x0 + (a + .5) * pitch), round(y_of(pa)), round(x0 + (c + .5) * pitch), round(y_of(pc)))
            draw.line(pts, fill=LINE_COLOURS[k], width=2)
            objects.append({"kind": "line", "box": [min(pts[0], pts[2]), min(pts[1], pts[3]), max(pts[0], pts[2]),
                                                    max(pts[1], pts[3])]})
        yy = round(y_of(lo + (hi - lo) * rng.uniform(.3, .7)))
        draw.line((x0, yy, x1, yy), fill=LINE_COLOURS[2], width=1)
        objects.append({"kind": "line", "box": [x0, yy, x1, yy]})
    if style.get("last_label"):
        yy = round(y_of(last))
        for xx in range(x0, x1, 6):                                # dotted last-price line in the candle colour
            draw.line((xx, yy, xx + 1, yy), fill=last_ink)
        label = f"{last:,.2f}"
        box = _text_box(draw, (0, 0), label, small)
        h = box[3] - box[1] + 8
        draw.rectangle((x1 + 2, yy - h // 2, width - 2, yy + h // 2), fill=last_ink)
        draw.text((x1 + 8, yy - (box[3] + box[1]) / 2), label, fill=(255, 255, 255), font=small)
        objects.append({"kind": "last_line", "box": [x0, yy, x1, yy]})
    high_tag = low_tag = None
    if style.get("tags"):
        for word, value in (("High", hi), ("Low", lo)):
            yy = round(y_of(value))
            text = f"{word}  {value:,.2f}"
            box = _text_box(draw, (0, 0), text, small)
            w, h = box[2] - box[0] + 12, box[3] - box[1] + 8
            left = width - 2 - w
            draw.rectangle((left, yy - h // 2, width - 2, yy + h // 2), fill=theme["tag"])
            draw.text((left + 6, yy - (box[3] + box[1]) / 2), text, fill=theme["tag_text"], font=small)
            objects.append({"kind": "tag", "box": [left, yy - h // 2, width - 2, yy + h // 2]})
        high_tag, low_tag = hi, lo
    ty = y0 + 4
    if style.get("header"):
        change = last - bars[0]["open"]
        colour = bull if change >= 0 else bear
        name = "SYNTH / INDEX · 1h"
        draw.text((x0 + 6, ty), name, fill=theme["text"], font=font)
        nb = _text_box(draw, (x0 + 6, ty), name, font)
        text = f"{last:,.2f}  {change:+,.2f} ({change / max(abs(bars[0]['open']), 1e-9):+.2%})"
        draw.text((nb[2] + unit, ty), text, fill=colour, font=font)
        objects.append({"kind": "header", "box": _text_box(draw, (nb[2] + unit, ty), text, font)})
        ty += round(unit * 1.6)
    if style.get("legend"):
        for k, (name, colour) in enumerate((("Volume (SMA)  12.5K", bull), ("VWAP (hlc3)  " + f"{last:,.1f}", bear))):
            draw.text((x0 + 6, ty), name, fill=colour, font=small)
            objects.append({"kind": "legend", "box": _text_box(draw, (x0 + 6, ty), name, small)})
            ty += round(unit * 1.3)
    if style.get("buttons"):
        bw = round(unit * 2.4)
        bx, by = x0 + 8, ty + 2
        draw.rounded_rectangle((bx, by, bx + bw, by + bw), radius=4, outline=theme["button"], width=2)
        draw.line((bx + bw // 4, by + bw * 2 // 3, bx + bw // 2, by + bw // 3, bx + bw * 3 // 4, by + bw * 2 // 3),
                  fill=theme["text"], width=2)
        r = max(3, bw // 6)
        draw.ellipse((bx + bw - r, by - r, bx + bw + r, by + r), fill=bear)      # notification dot
        objects.append({"kind": "button", "box": [bx - r, by - r, bx + bw + r, by + bw]})
    if style.get("jpeg"):
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=int(style.get("jpeg_quality", 85)))
        buf.seek(0)
        image = Image.open(buf).convert("RGB")
    ticks = sorted(ticks)
    if len(ticks) < 3:
        ticks = sorted([[float(price(y)), float(y)] for y in (top_y, (top_y + bottom_y) / 2, bottom_y)])
    truth = {"plot": [x0, y0, x1 - 1, y1], "axis_box": [x1 + 2, y0, width - 2, y1], "price_axis": ticks,
             "scale": "linear", "pitch": pitch, "bars": out_bars, "price_resolution": span, "last_price": last,
             "high_tag": high_tag, "low_tag": low_tag, "colours": [list(bull), list(bear)], "objects": objects,
             "style": {**style, "kind": kind, "width": width, "height": height}}
    return image, truth


def random_walk(n, seed=0, start=1000.0, vol=.006):
    """A seeded random-walk OHLC list (for tests until synth_gen supplies structured series)."""
    rng = random.Random(seed)
    out, close = [], start
    for _ in range(n):
        o = close
        c = o * (1 + rng.gauss(0, vol))
        h = max(o, c) * (1 + abs(rng.gauss(0, vol / 2)))
        l = min(o, c) * (1 - abs(rng.gauss(0, vol / 2)))      # noqa: E741
        out.append({"open": o, "high": h, "low": l, "close": c})
        close = c
    return out


def score_extraction(candles, truth, *, tol_px=2.0):
    """T2 scores of extracted candles against the render truth: each truth bar is matched to the extracted candle
    nearest its x within half a pitch. Returns {"truth", "extracted", "count_error" (fraction), "matched",
    "price_ok" (matched bars whose high and low are within tol_px x price resolution), "price_misses",
    "false_candles" (extracted candles matching no truth bar: text / tags / buttons / lines), "last_ok"}."""
    from bisect import bisect_left
    bars = truth["bars"]
    pitch, tol = truth["pitch"], tol_px * truth["price_resolution"]
    xs = [b["x"] for b in bars]
    used, matched, price_ok, misses = set(), 0, 0, []
    false = 0
    for c in candles:
        cx = (c["x_range"][0] + c["x_range"][1] + 1) / 2
        k = bisect_left(xs, cx)
        best = min((j for j in (k - 1, k) if 0 <= j < len(xs)), key=lambda j: abs(xs[j] - cx), default=None)
        if best is None or abs(xs[best] - cx) > max(.5 * pitch, 1.0) or best in used:
            false += 1
            continue
        used.add(best)
        matched += 1
        b = bars[best]
        if abs(c["high"] - b["high"]) <= tol and abs(c["low"] - b["low"]) <= tol:
            price_ok += 1
        elif len(misses) < 10:
            misses.append({"i": best, "high": [round(c["high"], 3), round(b["high"], 3)],
                           "low": [round(c["low"], 3), round(b["low"], 3)]})
    last_ok = False
    if candles:
        c = candles[-1]
        cx = (c["x_range"][0] + c["x_range"][1] + 1) / 2
        lp = truth["last_price"]
        last_ok = abs(cx - xs[-1]) <= max(.5 * pitch, 1.0) and c["low"] - tol <= lp <= c["high"] + tol
    return {"truth": len(bars), "extracted": len(candles), "count_error": abs(len(candles) - len(bars)) / len(bars),
            "matched": matched, "price_ok": price_ok, "price_misses": misses, "false_candles": false,
            "last_ok": last_ok}
