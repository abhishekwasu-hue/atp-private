"""Verify screenshot review coverage and wick evidence before annotation."""
import argparse
import json
from pathlib import Path


def review(image, spec):
    from PIL import Image

    with Image.open(image) as original:
        pixels = original.convert("RGB")
    x0, y0, x1, y1 = spec["plot"]
    if not (0 <= x0 < x1 < pixels.width and 0 <= y0 < y1 < pixels.height):
        raise ValueError("Invalid price pane bounds")
    width = x1 - x0 + 1
    sections = spec["sections"]
    if len(sections) < 3:
        raise ValueError("Cover early, middle and recent price action")
    previous = x0
    for section in sections:
        start, end = section["x"]
        if start != previous or end - start < width * .12 or not section["observation"].strip():
            raise ValueError("Use contiguous, substantive sections across the price pane")
        previous = end + 1
    if previous != x1 + 1:
        raise ValueError("Coverage must reach the last visible candle, excluding future space")

    # Sample actual candle ink from the clean input image. A dark grid line or
    # a previous annotation cannot substitute for identifying the candle.
    colors = [tuple(rgb) for rgb in spec.get("candle_colors", [])]

    def matches(x, y):
        color = pixels.getpixel((x,y))
        return any(sum((a-b)**2 for a,b in zip(color,ink)) <= 28**2 for ink in colors)

    checked = []
    for mark in spec.get("anchors", []):
        x, y = mark["pixel"]
        side = mark["side"]
        if not (x0 <= x <= x1 and y0 <= y <= y1) or side not in ("high","low"):
            raise ValueError("Anchor outside the price pane or unknown side")
        direction = 1 if side == "high" else -1
        inside = [(x,y+direction*i) for i in range(4) if y0 <= y+direction*i <= y1]
        beyond = y-direction
        wick_matches = len(inside) == 4 and sum(matches(a,b) for a,b in inside) >= 3
        tip = y0 <= beyond <= y1 and not matches(x,beyond)
        verified = wick_matches and tip and spec.get("clean_source") is True
        checked.append({**mark,"status":"WICK_PIXEL_MATCH" if verified else "ANCHOR_UNVERIFIED"})
    return {"coverage_sections":len(sections),"anchors":checked,
            "allow_exact_wave_measurements":False,
            "annotation_eligible":[m["label"] for m in checked if m["status"]=="WICK_PIXEL_MATCH"]}


def wick_verified(pixels, x, y, side, colours, plot, *, tolerance=28):
    """Prompt 4, E3: the same wick test as review(): at least 3 of the 4 pixels from the anchor into the candle match a
    candle colour and the pixel just beyond the tip does not. `pixels` is an RGB PIL image."""
    x0, y0, x1, y1 = plot
    direction = 1 if side == "high" else -1

    def matches(px, py):
        colour = pixels.getpixel((px, py))[:3]
        return any(sum((a-b)**2 for a, b in zip(colour, ink)) <= tolerance**2 for ink in colours)

    inside = [(x, y+direction*i) for i in range(4) if y0 <= y+direction*i <= y1]
    beyond = y-direction
    return (len(inside) == 4 and sum(matches(a, b) for a, b in inside) >= 3
            and y0 <= beyond <= y1 and not matches(x, beyond))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image",type=Path)
    parser.add_argument("evidence",type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.image,json.loads(args.evidence.read_text())),ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
