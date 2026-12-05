"""Prompt 10/11 GT3: bars from a printed book chart (OHLC bar chart or line chart), from pixels only.

Book charts differ from platform screenshots (digitize.py): black / grey ink on white, about 400-550 px wide, a dense or
dotted grid, printed labels / arrows / boxes / projected paths, and arithmetic or semilog price axes. Steps:

1. OCR (tesseract, when installed) gives word boxes; the numeric words stacked in one column are the price-axis ticks.
2. The axis is fitted in price (arithmetic) and in log price (semilog); the scale with the clearly smaller residual is
   taken; a residual above Policy.golden_axis_residual px fails the extraction (EXTRACTION_FAILED, never guessed).
3. Annotations are masked before bars are read: coloured ink, OCR word boxes, and thin grid lines (a row / column whose
   ink covers Policy.golden_grid_share of the plot loses its one-pixel-thin ink; a crossing curve keeps its pixels).
4. OHLC bars: one bar = one group of ink columns between blank columns, with a vertical stem (high / low) and the left
   (open) / right (close) ticks. A line chart is sampled every Policy.golden_line_step_px px along its longest continuous
   trace (a dashed projected path or a stray annotation is not part of it).
5. Quality: bars found, the share of the traced width with no price (masked / blank: left empty, never filled in), the
   axis residual. Below Policy.golden_min_bars bars or above Policy.golden_max_gap_share gaps -> EXTRACTION_FAILED.

A shape diagram (no axis) is read with `shape=True`: prices are the normalised height (0 = bottom, 1 = top).
Nothing here trades or decides; it only measures. No bar is ever invented: a missing open is the previous close (the
HLC-bar convention, flagged), a missing close is flagged `close_estimated` and counts against the quality.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ew_types import Policy

OK = "OK"
FAILED = "EXTRACTION_FAILED"
_NUM = re.compile(r"^\$?(-?\d[\d,]*\.?\d*|-?\.\d+)$")
_STROKES = set("|lI1i!:;.,'`-_[](){}/\\")


# ---- pixels -------------------------------------------------------------------------------------------------------

class Pixels:
    """Grey level and colour spread per pixel (pure Pillow, no numpy)."""

    def __init__(self, image):
        rgb = image.convert("RGB")
        self.w, self.h = rgb.size
        data = list(rgb.getdata())
        self.grey = [(r * 299 + g * 587 + b * 114) // 1000 for r, g, b in data]
        self.spread = [max(p) - min(p) for p in data]

    def at(self, x, y):
        return self.grey[y * self.w + x]

    def colour(self, x, y):
        return self.spread[y * self.w + x]


def load(path):
    """RGB on a white page: transparency is composited onto white (a transparent PNG is not a black print) and a
    print whose median grey is dark is a negative (inverted)."""
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            page = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            rgb = Image.alpha_composite(page, rgba).convert("RGB")
        else:
            rgb = im.convert("RGB")
    grey = sorted(rgb.convert("L").getdata())
    if grey[len(grey) // 2] < 128:
        rgb = ImageOps.invert(rgb)
    return rgb


# ---- OCR ----------------------------------------------------------------------------------------------------------

def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_words(image, scale: float = 3, psm: int = 11, whitelist: str | None = None,
              max_px: int = 1800) -> list[dict] | None:
    """Word boxes from tesseract (TSV), in the original image's pixels. None when tesseract is not installed.
    `whitelist`: the characters tesseract may read (the axis pass reads digits only)."""
    if not ocr_available():
        return None
    from PIL import Image

    scale = max(1.0, min(float(scale), max_px / max(1, image.width)))
    big = image.convert("L").resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.png"
        big.save(src)
        extra = ["-c", f"tessedit_char_whitelist={whitelist}"] if whitelist else []
        got = subprocess.run(["tesseract", str(src), "stdout", "--psm", str(psm), *extra, "tsv"],
                             capture_output=True, text=True, timeout=120,
                             env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    words = []
    for line in got.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or not parts[11].strip():
            continue
        left, top, width, height = (int(v) / scale for v in parts[6:10])
        words.append({"text": parts[11].strip(), "conf": float(parts[10]),
                      "box": (left, top, left + width, top + height)})
    return words


def _value(text: str) -> float | None:
    t = text.strip().rstrip(".,")
    if not _NUM.match(t):
        return None
    # "89,00": a comma followed by other than three digits is a decimal comma ("1,250" stays a thousands separator).
    if "," in t and "." not in t and not re.search(r",\d{3}$", t):
        t = t.replace(",", ".")
    try:
        return float(t.lstrip("$").replace(",", ""))
    except ValueError:
        return None


# ---- axis ---------------------------------------------------------------------------------------------------------

def _fit(points, transform):
    """Least-squares y = a + b * transform(value); returns (a, b, max residual px)."""
    xs = [transform(v) for v, _ in points]
    ys = [y for _, y in points]
    n = len(points)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    return a, b, max(abs(a + b * x - y) for x, y in zip(xs, ys))


def _monotone(points):
    """Longest run of ticks whose value rises as y falls (an OCR misread breaks the order and is dropped)."""
    pts = sorted(points, key=lambda p: p[1])                    # top to bottom: values must fall
    best = [[p] for p in pts]
    for i in range(len(pts)):
        for j in range(i):
            if pts[j][0] > pts[i][0] and pts[j][1] < pts[i][1] and len(best[j]) + 1 > len(best[i]):
                best[i] = best[j] + [pts[i]]
    return max(best, key=len) if best else []


def axis_groups(words: list[dict]) -> list[list[dict]]:
    """Numeric words stacked in one column (x-centres within one character height of each other, distinct rows)."""
    nums = []
    for w in words:
        v = _value(w["text"])
        if v is None:
            continue
        x0, y0, x1, y1 = w["box"]
        nums.append(dict(w, value=v, xc=(x0 + x1) / 2, yc=(y0 + y1) / 2, xr=x1, xl=x0, hgt=max(1.0, y1 - y0)))
    groups = []
    for w in sorted(nums, key=lambda n: n["xr"]):
        for g in groups:
            ref = g[0]
            if abs(w["xr"] - ref["xr"]) <= 1.5 * ref["hgt"] or abs(w["xl"] - ref["xl"]) <= 1.5 * ref["hgt"]:
                g.append(w)
                break
        else:
            groups.append([w])
    out = []
    for g in groups:
        rows = {}
        for w in g:                                          # one tick per row
            rows.setdefault(round(w["yc"] / max(1.0, w["hgt"] * .8)), w)
        g = list(rows.values())
        if len(g) >= 3:
            out.append(sorted(g, key=lambda w: w["yc"]))
    return sorted(out, key=len, reverse=True)


def _consensus(points, transform, tol):
    """The largest set of ticks one mapping explains within `tol` px (every pair of ticks proposes a mapping; an OCR
    misread is outside the consensus), refitted by least squares. Returns (fit, ticks) or (None, [])."""
    best, best_fit = [], None
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            (va, ya), (vb, yb) = points[i], points[j]
            if transform(va) == transform(vb):
                continue
            b = (yb - ya) / (transform(vb) - transform(va))
            a = ya - b * transform(va)
            inl = [p for p in points if abs(a + b * transform(p[0]) - p[1]) <= tol]
            if len(inl) < 3:
                continue
            fit = _fit(inl, transform)
            if fit and (len(inl) > len(best) or (len(inl) == len(best) and fit[2] < best_fit[2])):
                best, best_fit = inl, fit
    return best_fit, best


def fit_axis(ticks: list[tuple[float, float]], policy: Policy) -> dict:
    """Ticks (value, y) -> the price mapping. Each scale keeps the largest tick set it explains within
    Policy.golden_axis_residual px. Log (semilog print) is taken when it explains more ticks, or as many with a residual
    below Policy.golden_semilog_ratio x the linear one; else arithmetic. At least three ticks must agree."""
    pts = _monotone([(float(v), float(y)) for v, y in ticks])
    if len(pts) < 3:
        return {"ok": False, "reason": "fewer than three readable price ticks", "ticks": pts}
    tol = policy.golden_axis_residual
    lin, lpts = _consensus(pts, float, tol)
    log_fit, gpts = _consensus(pts, math.log, tol) if all(v > 0 for v, _ in pts) else (None, [])
    if not lin and not log_fit:
        return {"ok": False, "reason": "no three price ticks fit one scale", "ticks": pts}
    scale, fit, used = ("linear", lin, lpts) if lin else ("log", log_fit, gpts)
    if lin and log_fit and (len(gpts) > len(lpts) or
                            (len(gpts) == len(lpts) and log_fit[2] < policy.golden_semilog_ratio * lin[2])):
        scale, fit, used = "log", log_fit, gpts
    a, b, residual = fit
    ok = residual <= tol and b < 0
    transform, inverse = (math.log, math.exp) if scale == "log" else (float, float)
    return {"ok": ok, "scale": scale, "a": a, "b": b, "residual": round(residual, 3), "ticks": sorted(used),
            "dropped": len(ticks) - len(used),
            "reason": None if ok else f"axis residual {residual:.2f} px above the limit",
            "price": (lambda y: inverse((y - a) / b)) if ok else None,
            "pixel": (lambda p: a + b * transform(p)) if ok else None}


# ---- plot box and masks ------------------------------------------------------------------------------------------

def _ink(px: Pixels, policy: Policy, x, y) -> bool:
    return px.at(x, y) <= policy.golden_ink_level and px.colour(x, y) < policy.golden_colour_spread


def plot_box(px: Pixels, axis_words: list[dict] | None, policy: Policy) -> tuple[int, int, int, int]:
    """The price pane: from the price-axis label column to the far image edge (trimmed to the outermost long frame
    line on that side), and between the outermost long frame rows (else half a tick spacing beyond the end ticks)."""
    w, h = px.w, px.h
    if not axis_words:
        return 0, 0, w - 1, h - 1
    left = min(t["box"][0] for t in axis_words)
    right = max(t["box"][2] for t in axis_words)
    top_tick = min(t["yc"] for t in axis_words)
    bottom_tick = max(t["yc"] for t in axis_words)
    spacing = (bottom_tick - top_tick) / max(1, len(axis_words) - 1)
    on_right = (left + right) / 2 > w / 2
    x0, x1 = (0, int(left) - 2) if on_right else (int(right) + 2, w - 1)
    ya, yb = max(0, int(top_tick - spacing)), min(h - 1, int(bottom_tick + spacing))

    def col_share(x):
        return sum(1 for y in range(ya, yb + 1) if px.at(x, y) <= policy.golden_ink_level) / (yb - ya + 1)

    def row_share(y):
        return sum(1 for x in range(x0, x1 + 1) if px.at(x, y) <= policy.golden_ink_level) / (x1 - x0 + 1)

    long_cols = [x for x in range(x0, x1 + 1) if col_share(x) >= .8]
    if long_cols:                                            # the frame line at the axis side and at the far side
        near = [x for x in long_cols if (x >= x1 - 6 if on_right else x <= x0 + 6)]
        far = [x for x in long_cols if (x <= x0 + (x1 - x0) // 6 if on_right else x >= x1 - (x1 - x0) // 6)]
        if near:                                             # the frame line next to the labels
            x1, x0 = (max(near) - 1, x0) if on_right else (x1, min(near) + 1)
        if far:                                              # the outermost frame line on the far side
            x0, x1 = (min(far) + 1, x1) if on_right else (x0, max(far) - 1)
    rows = [y for y in range(0, h) if row_share(y) >= .8]
    above = [y for y in rows if y < top_tick]
    below = [y for y in rows if y > bottom_tick]
    y0 = max(above) + 1 if above else max(0, int(top_tick - spacing / 2))
    y1 = min(below) - 1 if below else min(h - 1, int(bottom_tick + spacing / 2))
    return int(x0), int(y0), int(x1), int(y1)


def ink_mask(px: Pixels, box, words: list[dict] | None, policy: Policy, tick_rows=()) -> dict:
    """Ink pixels of the plot after the annotation masks. Returns {"ink": set((x, y)), "masked_cols": set(x), ...}.
    Candidate ink = any non-paper, non-coloured pixel (grey <= Policy.golden_ink_level). Grid lines are found on the raw
    print: a row / column whose candidate ink covers Policy.golden_grid_share of the plot. A pixel on a grid row is kept
    only when the pixel above or below it is ink that is not on a grid row (a bar or a curve crossing the line); the
    same across for grid columns."""
    x0, y0, x1, y1 = box
    dark = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if _ink(px, policy, x, y)}
    masked = set()
    for y in range(y0, y1 + 1):                              # coloured annotations: not ink; their columns are masked
        for x in range(x0, x1 + 1):
            if px.colour(x, y) >= policy.golden_colour_spread and px.at(x, y) < 235:
                masked.add(x)
    width, height = x1 - x0 + 1, y1 - y0 + 1
    row_n, col_n = {}, {}
    for x, y in dark:
        row_n[y] = row_n.get(y, 0) + 1
        col_n[x] = col_n.get(x, 0) + 1
    grid_rows = {y for y, n in row_n.items() if n >= policy.golden_grid_share * width}
    grid_rows |= {int(round(t)) + d for t in tick_rows for d in (-1, 0, 1)}   # a printed line at a tick is the grid
    grid_cols = {x for x, n in col_n.items() if n >= policy.golden_grid_share * height}
    ink = set()
    for x, y in dark:
        on_row, on_col = y in grid_rows, x in grid_cols
        if on_row and not any((x, yy) in dark and yy not in grid_rows for yy in (y - 1, y + 1)):
            continue
        if on_col and not any((xx, y) in dark and xx not in grid_cols for xx in (x - 1, x + 1)):
            continue
        ink.add((x, y))
    # OCR word boxes inside the plot (printed labels, text). A thin vertical stroke read as "|" / "l" / "1" is a bar.
    for wd in words or []:
        text = wd["text"]
        bx0, by0, bx1, by1 = wd["box"]
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        if wd["conf"] < policy.golden_ocr_conf or set(text) <= _STROKES or (bx1 - bx0) < .5 * (by1 - by0) \
                or (bx1 - bx0) > .5 * width:
            continue
        for x in range(int(bx0) - 1, int(bx1) + 2):
            for y in range(int(by0) - 1, int(by1) + 2):
                ink.discard((x, y))
    ink, specks = drop_specks(ink, policy.golden_speck_px)
    return {"ink": ink, "masked_cols": masked, "grid_rows": len(grid_rows), "grid_cols": len(grid_cols),
            "specks": specks}


def drop_specks(ink: set, size: int) -> tuple[set, int]:
    """Remove 8-connected components of at most `size` pixels (dots of a dotted grid, print noise)."""
    seen, keep, dropped = set(), set(), 0
    for start in ink:
        if start in seen:
            continue
        comp, stack = [], [start]
        seen.add(start)
        while stack:
            x, y = stack.pop()
            comp.append((x, y))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in ink and q not in seen:
                        seen.add(q)
                        stack.append(q)
        if len(comp) <= size:
            dropped += 1
        else:
            keep.update(comp)
    return keep, dropped


def strip_thin_lines(ink: set, max_len: int) -> tuple[set, int]:
    """Bar charts only: remove printed trend / channel / level lines. A thin pixel has a vertical run of at most 2 px in
    its column; an 8-connected chain of thin pixels spanning more than `max_len` px across is a line (an open / close
    tick spans less). A bar's stem is not thin, so a line crossing a bar is cut there and the stem stays."""
    thin = set()
    for x, y in ink:
        up = (x, y - 1) in ink
        down = (x, y + 1) in ink
        if not (up and down) and not ((x, y - 2) in ink and up) and not ((x, y + 2) in ink and down):
            thin.add((x, y))
    seen, drop, lines = set(), set(), 0
    for start in thin:
        if start in seen:
            continue
        comp, stack = [], [start]
        seen.add(start)
        while stack:
            x, y = stack.pop()
            comp.append((x, y))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in thin and q not in seen:
                        seen.add(q)
                        stack.append(q)
        xs = [x for x, _ in comp]
        if max(xs) - min(xs) + 1 > max_len:
            drop.update(comp)
            lines += 1
    return ink - drop, lines


# ---- bars ---------------------------------------------------------------------------------------------------------

def _runs(ys):
    ys = sorted(ys)
    out, cur = [], [ys[0]] if ys else []
    for y in ys[1:]:
        if y - cur[-1] <= 1:
            cur.append(y)
        else:
            out.append((cur[0], cur[-1]))
            cur = [y]
    if cur:
        out.append((cur[0], cur[-1]))
    return out


def chart_kind(ink: set, box, policy: Policy) -> str:
    """OHLC when blank columns split the ink into at least Policy.golden_min_bars narrow groups, else LINE."""
    groups = [g for g in _column_groups(ink, box)
              if max(y for _, ys in g for y in ys) - min(y for _, ys in g for y in ys) >= 3]
    if len(groups) < policy.golden_min_bars:
        return "LINE"
    widths = sorted(len(g) for g in groups)
    return "OHLC" if widths[len(widths) // 2] * policy.golden_min_bars <= box[2] - box[0] + 1 else "LINE"


def _column_groups(ink: set, box):
    x0, _, x1, _ = box
    cols = {}
    for x, y in ink:
        cols.setdefault(x, []).append(y)
    groups, cur = [], []
    for x in range(x0, x1 + 1):
        if x in cols:
            cur.append((x, cols[x]))
        elif cur:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _split_at_stems(group, typical: int):
    """A wide group of touching bars, cut into bars: stems = columns with the longest vertical runs, at least
    0.6 x the typical bar width apart; each column goes to its nearest stem within half a bar width. None when the
    columns are not explained by stems (a label remnant, a steep printed line)."""
    runs = {x: max((r[1] - r[0] for r in _runs(ys)), default=0) for x, ys in group}
    gap = max(2, int(.6 * typical))
    stems = []
    for x in sorted(runs, key=lambda c: -runs[c]):
        if runs[x] < 3:
            break
        if all(abs(x - s) >= gap for s in stems):
            stems.append(x)
    if len(stems) < 2:
        return None
    stems.sort()
    parts = {s: [] for s in stems}
    for x, ys in group:
        s = min(stems, key=lambda c: abs(c - x))
        if abs(s - x) <= typical / 2:
            parts[s].append((x, ys))
    out = [parts[s] for s in stems if parts[s]]
    if sum(len(p) for p in out) < .8 * len(group):
        return None
    return out


def _tick(columns, top, bottom):
    """The y of an open / close tick from its columns' runs (each column: the centre of its run nearest the others),
    or None when there are no tick columns or fewer than half of them agree within 2 px (not a horizontal stroke)."""
    centres = []
    for runs in columns:
        inside = [r for r in runs if top - 1 <= r[0] and r[1] <= bottom + 1]
        if inside:
            centres.append([(r[0] + r[1]) / 2 for r in inside])
    if not centres:
        return None
    flat = sorted(c for cs in centres for c in cs)
    mid = flat[len(flat) // 2]
    agree = [min(cs, key=lambda c: abs(c - mid)) for cs in centres]
    agree = [c for c in agree if abs(c - mid) <= 2]
    return sorted(agree)[len(agree) // 2] if len(agree) * 2 >= len(centres) else None


def ohlc_bars(ink: set, box) -> tuple[list[dict], int]:
    """One bar per column group with a stem. Returns (bars, rejected groups)."""
    groups = [g for g in _column_groups(ink, box) if sum(len(ys) for _, ys in g) >= 4]
    if not groups:
        return [], 0
    widths = sorted(len(g) for g in groups)
    typical = widths[len(widths) // 2]
    bars, rejected = [], 0
    pieces = []
    for g in groups:
        if len(g) > max(3, 2.5 * typical):                    # touching bars: cut at their stems, else not a bar
            cut = _split_at_stems(g, typical)
            if cut:
                pieces.extend(cut)
            else:
                rejected += 1
            continue
        pieces.append(g)
    for g in pieces:
        spans = [(x, _runs(ys)) for x, ys in g]
        stem_x, stem = max(((x, max(r, key=lambda s: s[1] - s[0])) for x, r in spans), key=lambda p: p[1][1] - p[1][0])
        if stem[1] - stem[0] < 2:                             # a dash of a projected path, a speck
            rejected += 1
            continue
        top, bottom = stem
        stemlike = {x for x, r in spans if r and max(s[1] - s[0] for s in r) >= max(2, (bottom - top) / 2)}
        left = _tick([r for x, r in spans if x < min(stemlike)], top, bottom)
        right = _tick([r for x, r in spans if x > max(stemlike)], top, bottom)
        # A tick is a short horizontal stroke; a stroke without any tick (a projected path, an arrow) is not a bar.
        if left is None and right is None:
            rejected += 1
            continue
        bars.append({"x": stem_x, "x_range": [g[0][0], g[-1][0]], "high_y": top, "low_y": bottom,
                     "open_y": left, "close_y": right})
    return bars, rejected


def _join_chains(chains, step):
    """The trace: the longest chain, extended left and right by the next chain whose end meets it within 4 x step px
    in price (a label or a masked annotation interrupts a printed line; the columns between stay a gap)."""
    chains = [c for c in chains if c[-1][0] - c[0][0] >= step]
    if not chains:
        return []
    chains.sort(key=lambda c: c[0][0])
    k = max(range(len(chains)), key=lambda i: chains[i][-1][0] - chains[i][0][0])
    trace = list(chains[k])

    def centre(item):
        return (item[1][0] + item[1][1]) / 2

    for c in chains[k + 1:]:
        if c[0][0] > trace[-1][0] and abs(centre(c[0]) - centre(trace[-1])) <= 4 * step + (c[0][0] - trace[-1][0]):
            trace += c
    for c in reversed(chains[:k]):
        if c[-1][0] < trace[0][0] and abs(centre(c[-1]) - centre(trace[0])) <= 4 * step + (trace[0][0] - c[-1][0]):
            trace = c + trace
    return trace


def line_bars(ink: set, box, step: int) -> list[dict]:
    """The longest continuous trace (column gaps <= step px), sampled into bars of `step` columns."""
    x0, _, x1, _ = box
    cols = {}
    for x, y in ink:
        cols.setdefault(x, []).append(y)
    chains, cur, last = [], [], None
    for x in range(x0, x1 + 1):
        if x not in cols:
            continue
        runs = _runs(cols[x])
        if cur and x - cur[-1][0] > step:
            chains.append(cur)
            cur, last = [], None
        if last is None:
            run = max(runs, key=lambda r: r[1] - r[0])
        else:                                                 # continuity: the run nearest to the previous column
            run = min(runs, key=lambda r: 0 if r[0] - 1 <= last <= r[1] + 1 else min(abs(r[0] - last), abs(r[1] - last)))
            if min(abs(run[0] - last), abs(run[1] - last)) > 4 * step and not (run[0] <= last <= run[1]):
                chains.append(cur)
                cur, last = [], None
                run = max(runs, key=lambda r: r[1] - r[0])
        enter = last if last is not None else (run[0] + run[1]) / 2
        cur.append((x, run, enter))
        last = (run[0] + run[1]) / 2
    if cur:
        chains.append(cur)
    if not chains:
        return []
    chain = _join_chains(chains, step)
    if not chain:
        return []
    bars = []
    start = chain[0][0]
    bucket = []
    for item in chain + [(None, None, None)]:
        x = item[0]
        if x is None or x - start >= step:
            if bucket:
                tops = [r[0] for _, r, _ in bucket]
                bots = [r[1] for _, r, _ in bucket]
                first_run, first_in = bucket[0][1], bucket[0][2]
                o = min(first_run, key=lambda y: abs(y - first_in))
                last_run = bucket[-1][1]
                nxt = item[1]
                c = (min(last_run, key=lambda y: abs(y - (nxt[0] + nxt[1]) / 2)) if nxt
                     else (last_run[0] + last_run[1]) / 2)
                bars.append({"x": round(sum(x_ for x_, _, _ in bucket) / len(bucket)),
                             "x_range": [bucket[0][0], bucket[-1][0]], "high_y": min(tops), "low_y": max(bots),
                             "open_y": o, "close_y": c})
            if x is None:
                break
            start, bucket = x, []
        bucket.append(item)
    return bars


# ---- main ---------------------------------------------------------------------------------------------------------

def extract(path, policy: Policy | None = None, *, shape: bool = False, words: list[dict] | None = None,
            axis_ticks: list | None = None) -> dict:
    """Read one book chart. `words`: OCR words (else tesseract runs); `axis_ticks`: [(price, y)] read by the caller
    instead of OCR. Returns {status, reason(s), kind, scale, bars, box, quality, axis}."""
    policy = policy or Policy()
    image = load(path)
    px = Pixels(image)
    out = {"status": FAILED, "reasons": [], "kind": None, "scale": None, "bars": [], "box": None,
           "image_size": [px.w, px.h], "quality": {}, "axis": None}
    if words is None:                                        # sparse-text and page-layout passes (titles read better)
        words = ocr_words(image, policy.golden_ocr_scale, max_px=policy.golden_ocr_max_px)
        if words is not None:
            words += ocr_words(image, policy.golden_ocr_scale, psm=3, max_px=policy.golden_ocr_max_px) or []
    axis_words = None
    if shape:
        axis = {"ok": True, "scale": "normalised", "residual": 0.0, "ticks": [],
                "price": None, "pixel": None}
    elif axis_ticks:
        axis = fit_axis(axis_ticks, policy)
    else:
        if words is None:
            out["reasons"].append("OCR_UNAVAILABLE: tesseract is not installed")
            return out
        digits = ocr_words(image, policy.golden_ocr_scale, whitelist="0123456789.,$",
                           max_px=policy.golden_ocr_max_px) or []
        groups = axis_groups(digits) + axis_groups(words)
        axis, axis_words = {"ok": False, "reason": "no price-axis tick column found"}, None
        for g in groups:
            got = fit_axis([(w["value"], w["yc"]) for w in g], policy)
            if got["ok"] and (not axis["ok"] or len(got["ticks"]) > len(axis["ticks"])):
                axis, axis_words = got, g
            elif not axis["ok"] and "ticks" in got and not axis.get("ticks"):
                axis = got
    out["axis"] = {k: v for k, v in axis.items() if k not in ("price", "pixel")}
    if not axis["ok"]:
        out["reasons"].append("AXIS: " + str(axis.get("reason")))
        return out
    out["scale"] = axis["scale"]
    box = plot_box(px, axis_words, policy) if not shape else (0, 0, px.w - 1, px.h - 1)
    if not shape and axis_ticks:                              # ticks read by the caller: the whole image is the pane
        box = (2, 2, px.w - 3, px.h - 3)
    if not shape:                                             # stay inside the frame lines
        box = (box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2)
    out["box"] = list(box)
    masks = ink_mask(px, box, words, policy)
    ink = masks["ink"]
    stripped, lines = strip_thin_lines(ink, policy.golden_tick_max_px)
    stripped, _ = drop_specks(stripped, policy.golden_speck_px)
    kind = chart_kind(stripped, box, policy)
    out["kind"] = kind
    if kind == "OHLC":
        raw, rejected = ohlc_bars(stripped, box)
    else:                                                     # a line chart: printed lines at the ticks are grid too
        masks = ink_mask(px, box, words, policy, [y for _, y in axis.get("ticks", [])])
        raw, rejected = line_bars(masks["ink"], box, policy.golden_line_step_px), 0
    if shape:
        y0, y1 = box[1], box[3]
        price = (lambda y: round((y1 - y) / max(1, y1 - y0), 6))
    else:
        price = axis["price"]
    bars, estimated, prev_close = [], 0, None
    for i, b in enumerate(raw):
        hi, lo = price(b["high_y"]), price(b["low_y"])
        close_est = b["close_y"] is None
        estimated += close_est
        c = price(b["close_y"]) if not close_est else (hi + lo) / 2
        o = price(b["open_y"]) if b["open_y"] is not None else (prev_close if prev_close is not None else c)
        bars.append({"t": i, "open": o, "high": max(hi, o, c), "low": min(lo, o, c), "close": c, "x": b["x"],
                     "x_range": b["x_range"], "close_estimated": close_est,
                     "open_from_previous": b["open_y"] is None})
        prev_close = c
    out["bars"] = bars
    span = (bars[-1]["x_range"][1] - bars[0]["x_range"][0] + 1) if bars else 0
    if kind == "LINE" and bars:                              # a printed line spans the plot: the rest is a gap
        covered_line = sum(b["x_range"][1] - b["x_range"][0] + 1 for b in bars)
    covered = sum(b["x_range"][1] - b["x_range"][0] + 1 for b in bars)
    if kind == "OHLC" and bars:
        pitch = span / max(1, len(bars))
        widths = sorted(b["x_range"][1] - b["x_range"][0] + 1 for b in bars)
        covered = sum(1 for k in range(len(bars) - 1) if bars[k + 1]["x"] - bars[k]["x"] <= 2.5 * max(pitch, widths[0]))
        covered = (covered + 1) / max(1, len(bars)) * span
    gap_share = 1 - covered / span if span else 1.0
    if kind == "LINE" and bars:                              # a shape diagram need not fill its image
        gap_share = 1 - covered_line / ((box[2] - box[0] + 1) if not shape else max(1, span))
    out["quality"] = {"bars": len(bars), "gap_share": round(max(0.0, gap_share), 3),
                      "close_estimated": estimated, "rejected_groups": rejected,
                      "masked_columns": len(masks["masked_cols"]), "printed_lines": lines if kind == "OHLC" else 0, "grid_rows": masks["grid_rows"],
                      "grid_cols": masks["grid_cols"], "axis_residual": axis.get("residual")}
    if len(bars) < policy.golden_min_bars:
        out["reasons"].append(f"BARS: {len(bars)} bars, fewer than golden_min_bars")
    if gap_share > policy.golden_max_gap_share:
        out["reasons"].append("GAPS: more of the traced width without a price than golden_max_gap_share")
    if bars and estimated / len(bars) > policy.golden_max_gap_share:
        out["reasons"].append("CLOSES: too many bars without a close tick")
    if not out["reasons"]:
        out["status"] = OK
    return out
