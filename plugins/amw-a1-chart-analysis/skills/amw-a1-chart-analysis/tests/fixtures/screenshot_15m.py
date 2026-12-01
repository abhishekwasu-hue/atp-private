"""Deterministic 15m screenshot fixture: a synthetic candle chart with exact pixel geometry.

Linear scale: y = 640 - (price - 21900). Candle i is centred at x = 65 + 10*i.
Structure: Start high -> A low -> B high -> internal low/high -> C low (in progress).
"""
import json
from pathlib import Path

PLOT = [60, 40, 1060, 640]
GREEN, RED = (38, 166, 154), (239, 83, 80)
WAYPOINTS = [(0, 22350), (15, 22450), (40, 22150), (60, 22370), (75, 22200), (82, 22260), (95, 22100), (99, 22120)]
PIVOTS = {15: ("Start", "high"), 40: ("A", "low"), 60: ("B", "high"), 75: ("S2", "low"), 82: ("LH", "high"), 95: ("C", "low")}


def y_of(price):
    return round(640 - (price - 21900))


def x_of(i):
    return 65 + 10 * i


def candles():
    path = []
    for (i0, p0), (i1, p1) in zip(WAYPOINTS, WAYPOINTS[1:]):
        for i in range(i0, i1):
            path.append(p0 + (p1 - p0) * (i - i0) / (i1 - i0))
    path.append(WAYPOINTS[-1][1])
    rows = []
    for i, close in enumerate(path):
        open_ = path[i - 1] if i else close + 4
        wobble = 6 + (i * 7) % 5
        rows.append({"open": open_, "close": close + (3 if i % 2 else -3),
                     "high": max(open_, close) + wobble, "low": min(open_, close) - wobble})
    # Pivot candles carry the exact swing extremes; neighbours stay inside them.
    for i, (_, side) in PIVOTS.items():
        extreme = dict(WAYPOINTS)[i]
        for j in range(max(0, i - 3), min(len(rows), i + 4)):
            r = rows[j]
            if side == "high":
                r["high"] = min(r["high"], extreme - 3)
                r["open"], r["close"] = min(r["open"], extreme - 8), min(r["close"], extreme - 8)
            else:
                r["low"] = max(r["low"], extreme + 3)
                r["open"], r["close"] = max(r["open"], extreme + 8), max(r["close"], extreme + 8)
        rows[i]["high" if side == "high" else "low"] = extreme
    # Demand base after A (small bodies) and departure; Supply base at B and departure.
    for j in (41, 42):
        rows[j].update(open=22162, close=22166, high=22170, low=22156)
    rows[43].update(open=22166, close=22205, high=22208, low=22164)
    for j in (61, 62):
        rows[j].update(open=22352, close=22348, high=22358, low=22344)
    rows[63].update(open=22348, close=22312, high=22350, low=22309)
    for r in rows:
        r["high"] = max(r["high"], r["open"], r["close"])
        r["low"] = min(r["low"], r["open"], r["close"])
    return rows


def build(directory):
    from PIL import Image, ImageDraw

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1200, 700), "white")
    draw = ImageDraw.Draw(image)
    for price in (22000, 22100, 22200, 22300, 22400, 22500):
        draw.line((PLOT[0], y_of(price), 1150, y_of(price)), fill=(236, 236, 236))
        draw.text((1155, y_of(price) - 6), f"{price}", fill=(90, 90, 90))
    rows = candles()
    for i, r in enumerate(rows):
        x = x_of(i)
        ink = GREEN if r["close"] >= r["open"] else RED
        draw.line((x, y_of(r["high"]), x, y_of(r["low"])), fill=ink)
        top, bottom = sorted((y_of(r["open"]), y_of(r["close"])))
        draw.rectangle((x - 3, top, x + 3, max(bottom, top + 1)), fill=ink)
    source = directory / "NIFTY_15m_fixture.png"
    image.save(source)
    anchors = [{"label": label, "pixel": [x_of(i), y_of(rows[i]["high" if side == "high" else "low"])], "side": side}
               for i, (label, side) in sorted(PIVOTS.items())]
    config = {
        "source": str(source), "instrument": "NIFTY (synthetic fixture)", "exchange": "NSE",
        "timeframes": ["15m"], "file_prefix": "NIFTY_15m",
        "screenshot": {
            "plot": PLOT, "price_axis": [[22000, 540], [22200, 340], [22400, 140]], "scale": "linear",
            "clean_source": True, "candle_colors": [list(GREEN), list(RED)], "view_right": 1150,
            "sections": [{"x": [60, 393], "observation": "Rise into the Start high"},
                         {"x": [394, 727], "observation": "A decline, demand base, B rally to supply"},
                         {"x": [728, 1060], "observation": "Decline from B through the A low; C in progress"}],
            "anchors": anchors, "wave_order": ["Start", "A", "B", "C"], "preferred_pattern": "zigzag",
            "alternate_wave_order": ["B", "S2", "LH", "C"], "alternate_pattern": "zigzag",
            "parent_context": "Possible higher-degree Wave 4",
            "structure_labels": ["S2", "LH"],
            "last_price": 22120,
            "visual_zones": [
                {"side": "Demand", "base_pixels": [x_of(41) - 3, y_of(22170), x_of(42) + 3, y_of(22156)],
                 "departure_pixel": [x_of(43), y_of(22200)]},
                {"side": "Supply", "base_pixels": [x_of(61) - 3, y_of(22358), x_of(62) + 3, y_of(22344)],
                 "departure_pixel": [x_of(63), y_of(22320)]}],
        },
    }
    (directory / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


if __name__ == "__main__":
    import sys
    build(sys.argv[1])
