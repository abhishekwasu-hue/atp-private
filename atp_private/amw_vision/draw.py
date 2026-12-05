"""Draw exactly what the model returned, in the reference style (order 14 V4): bold coloured labels without boxes, lines
between wave pivots, translucent zones, short dashed levels with the price at the right edge, a last-price tag and a bottom
panel with one coloured line per Q1-Q6 element. Collisions: move vertically first, then horizontally."""
from __future__ import annotations

import io
import re

from . import frames as F

WIDTH = 1080                     # portrait-friendly: readable when a phone shows it 412 px wide
CHART_H = 900
LINE_H = 40
DPI = 100
LABEL_PT = 17
LEVEL_PT = 13
PANEL_PT = 14
WRAP = 78

YELLOW, VIOLET, LIGHT_BLUE = "#ffd54f", "#ce93d8", "#81d4fa"
GREEN, RED, ORANGE, BLUE, WHITE = "#4caf50", "#ef5350", "#ffa726", "#42a5f5", "#e0e0e0"


def degree_colour(label: dict) -> str:
    d = str(label.get("degree", "")).strip().lower()
    if d in ("0", "larger", "large", "higher") or d.startswith("larg"):
        return YELLOW
    if d in ("2", "forming", "sub", "minor") or d.startswith("form"):
        return LIGHT_BLUE
    return VIOLET


def level_colour(level: dict, last: float) -> str:
    k = level.get("kind")
    if k == "invalidation":
        return RED
    if k == "deciding":
        return ORANGE
    return GREEN if float(level["price"]) >= last else RED


def zone_colour(zone: dict) -> str:
    s = str(zone.get("side", "")).lower()
    return GREEN if s.startswith("buy") else RED if s.startswith("sell") else BLUE


def _txt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, dict):
        return "; ".join(f"{k} {_txt(x)}" for k, x in v.items() if x not in (None, "", []))
    if isinstance(v, list):
        return ", ".join(_txt(x) for x in v)
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def _p(v) -> str:
    return f"{v:,.2f}" if isinstance(v, (int, float)) and not isinstance(v, bool) else _txt(v)


def panel(obj: dict, last: float) -> list[tuple[str, str]]:
    """(colour, English line) per Q1-Q6 element, taken from the model's q as given."""
    q = obj.get("q") or {}
    rows: list[tuple[str, str]] = []
    reads = obj.get("readings") or []
    if reads:
        r0 = reads[0]
        rows.append((VIOLET, f"{obj.get('status', '?')}: primary {r0.get('name', '?')} ({_p(r0.get('weight_pct'))}%)"
                             + (f" | alternate {reads[1].get('name', '?')} ({_p(reads[1].get('weight_pct'))}%)"
                                if len(reads) > 1 else "")))
    q1 = _txt(q.get("Q1"))
    low = q1.lower()
    rows.append((GREEN if " up" in f" {low}" and " down" not in f" {low}" else RED if " down" in f" {low}" else ORANGE,
                 f"Q1 trend: {q1}"))
    rows.append((ORANGE, f"Q2 position: {_txt(q.get('Q2'))}"))
    a = q.get("Q3")
    if isinstance(a, dict):
        rows.append((BLUE, f"Q3 area: {a.get('side', '')} {_p(a.get('low'))}-{_p(a.get('high'))} ({_txt(a.get('basis'))})"))
    else:
        rows.append((BLUE, f"Q3 area: {_txt(a)}"))
    t = q.get("Q4")
    st = t.get("status") if isinstance(t, dict) else t
    miss = t.get("missing_step") if isinstance(t, dict) else None
    rows.append((GREEN if str(st).upper() == "READY" else ORANGE,
                 f"Q4 trigger: {_txt(st)}" + (f" - missing: {_txt(miss)}" if miss else "")))
    inv = q.get("Q5")
    if isinstance(inv, dict):
        rows.append((RED, f"Q5 invalidation: {_p(inv.get('price'))} ({_txt(inv.get('basis'))})"))
    else:
        rows.append((RED, f"Q5 invalidation: {_txt(inv)}"))
    dec = q.get("deciding")
    if dec:
        rows.append((ORANGE, f"Deciding: {_p(dec.get('price')) if isinstance(dec, dict) else _txt(dec)}"
                             + (f" ({_txt(dec.get('basis'))})" if isinstance(dec, dict) and dec.get("basis") else "")))
    proj = q.get("Q6") or []
    if isinstance(proj, list) and proj:
        first = proj[0].get("price") if isinstance(proj[0], dict) else None
        col = GREEN if isinstance(first, (int, float)) and first >= last else RED
        rows.append((col, "Q6 next: " + " | ".join(
            f"{_p(p.get('price'))} ({_txt(p.get('basis'))})" if isinstance(p, dict) else _txt(p) for p in proj)))
    else:
        rows.append((ORANGE, f"Q6 next: {_txt(proj) if proj else 'none'}"))
    return rows


def _view(frame: F.Frame, el: dict) -> tuple[int, int]:
    n = len(frame.bars)
    refs = [x["bar"] for x in el["labels"]] + [x["from_bar"] for x in el["lines"]] + \
           [x["from_bar"] for x in el["zones"] if x.get("from_bar") is not None]
    x0 = max(0, min(refs) - 6) if refs else max(0, n - 120)
    return x0, n - 1


def _overlaps(bb, placed, pad=2) -> bool:
    return any(bb.x0 - pad < p.x1 and bb.x1 + pad > p.x0 and bb.y0 - pad < p.y1 and bb.y1 + pad > p.y0 for p in placed)


def _place(ax, renderer, placed, text, xy, colour, *, up: bool, size, ha="center", base=10):
    """Bold text without a box; tried offsets: vertical steps away from the anchor first, then sideways."""
    sign = 1 if up else -1
    tries = [(0, sign * (base + 14 * k)) for k in range(8)]
    tries += [(dx, sign * (base + 14 * k)) for k in range(4) for dx in (-26, 26, -52, 52)]
    t = None
    for dx, dy in tries:
        if t is not None:
            t.remove()
        t = ax.annotate(text, xy, xytext=(dx, dy), textcoords="offset points", ha=ha, va="bottom" if up else "top",
                        color=colour, fontsize=size, fontweight="bold", zorder=6, annotation_clip=False)
        bb = t.get_window_extent(renderer)
        if not _overlaps(bb, placed):
            break
    placed.append(t.get_window_extent(renderer))
    return t


def one_line(text: str, width: int = WRAP) -> str:
    """One panel row per element: whitespace collapsed, cut at `width` with an ellipsis (full text stays in the report)."""
    t = " ".join(str(text).split())
    return t if len(t) <= width else t[: width - 1].rstrip() + "\u2026"


def _digits(s: str) -> str:
    return re.sub(r"[^0-9.]", "", s)


def with_price(name: str, price_text: str, prices: tuple) -> str:
    """Append the price only if the model's own text does not already carry it."""
    flat = _digits(str(name).replace(",", ""))
    for v in prices:
        whole = f"{float(v):.2f}".rstrip("0").rstrip(".")
        if whole.split(".")[0] in flat and len(whole.split(".")[0]) >= 3:
            return str(name)
    return f"{name} {price_text}"


def annotated_png(frame: F.Frame, instrument: str, el: dict, obj: dict) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    last = frame.bars[-1]["close"]
    rows = panel(obj, last)
    lines = []
    for col, text in rows:
        lines.append((col, one_line(text), True))
    panel_h = LINE_H * len(lines) + 20
    height = CHART_H + panel_h
    fig = plt.figure(figsize=(WIDTH / DPI, height / DPI), dpi=DPI)
    ax = fig.add_axes((0.02, panel_h / height + 0.03 * CHART_H / height, 0.83, CHART_H / height * 0.90))
    pax = fig.add_axes((0.0, 0.0, 1.0, panel_h / height))
    try:
        F.style(ax, fig)
        x0, xl = _view(frame, el)
        span = xl - x0 + 1
        right = xl + max(8, int(span * 0.22))
        shown = frame.bars[x0:]
        F.candles(ax, shown, frame.live, width=0.6)
        prices = [b["low"] for b in shown] + [b["high"] for b in shown]
        prices += [float(v["price"]) for v in el["levels"]]
        prices += [float(z[k]) for z in el["zones"] for k in ("low", "high")]
        lo, hi = min(prices), max(prices)
        pad = (hi - lo) * 0.07 or 1.0
        ax.set_xlim(x0 - 1, right)
        ax.set_ylim(lo - pad, hi + pad)
        F.bar_ticks(ax, span)
        ax.tick_params(labelsize=12)
        ax.set_title(f"{instrument} {frame.tf} | {obj.get('status', '?')}", color=F.FG, fontsize=18,
                     fontweight="bold", loc="left")
        for z in el["zones"]:
            c = zone_colour(z)
            zx = z["from_bar"] if z.get("from_bar") is not None else x0
            zlo, zhi = sorted((float(z["low"]), float(z["high"])))
            ax.add_patch(Rectangle((zx, zlo), right - zx, zhi - zlo, facecolor=c, alpha=0.16, edgecolor=c,
                                   linewidth=1.0, zorder=1))
        for ln in el["lines"]:
            x1, y1 = ln["to_bar"], ln["p1"]
            ext = ln.get("extend_to_bar")
            if ext is not None and ext != ln["from_bar"] and ln["to_bar"] != ln["from_bar"]:
                slope = (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
                x1, y1 = ext, ln["p0"] + slope * (ext - ln["from_bar"])
            ax.plot([ln["from_bar"], x1], [ln["p0"], y1], color=WHITE, linewidth=1.4, alpha=0.85, zorder=4)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        placed = []
        # the last-price tag first: nothing may cover it
        up = frame.bars[-1]["close"] >= frame.bars[-1]["open"]
        tag = ax.annotate(f"{last:,.2f}", (1.0, last), xycoords=("axes fraction", "data"), xytext=(4, 0),
                          textcoords="offset points", va="center", ha="left", color="#0b0e14", fontsize=13,
                          fontweight="bold", annotation_clip=False,
                          bbox={"boxstyle": "square,pad=0.25", "fc": F.UP if up else F.DOWN, "ec": "none"})
        ax.axhline(last, color=F.UP if up else F.DOWN, linewidth=0.8, linestyle=":", zorder=1)
        placed.append(tag.get_window_extent(renderer))
        for z in el["zones"]:
            c = zone_colour(z)
            zx = z["from_bar"] if z.get("from_bar") is not None else x0
            zlo, zhi = sorted((float(z["low"]), float(z["high"])))
            name = z.get("text") or z.get("label") or str(z.get("side", "area"))
            _place(ax, renderer, placed, with_price(name, f"{zlo:,.2f}-{zhi:,.2f}", (zlo, zhi)), (zx, zlo), c, up=False, size=LEVEL_PT,
                   ha="left", base=3)
        for v in el["levels"]:
            c = level_colour(v, last)
            p = float(v["price"])
            ax.plot([xl + 1, right], [p, p], color=c, linewidth=1.6, linestyle=(0, (5, 4)), zorder=4)
            _place(ax, renderer, placed, with_price(v.get("text") or v["kind"], f"{p:,.2f}", (p,)), (right, p), c, up=True,
                   size=LEVEL_PT, ha="right", base=2)
        for lb in el["labels"]:
            _place(ax, renderer, placed, str(lb["text"]), (lb["bar"], lb["price"]), degree_colour(lb),
                   up=lb["at"] == "high", size=LABEL_PT)
        pax.set_facecolor("#05070b")
        pax.set_xlim(0, 1)
        pax.set_ylim(0, len(lines) + 0.5)
        pax.axis("off")
        for i, (col, text, first) in enumerate(lines):
            y = len(lines) - i - 0.3
            if first:
                pax.text(0.018, y, "●", color=col, fontsize=PANEL_PT + 2, va="center")
            pax.text(0.045, y, text, color=F.FG, fontsize=PANEL_PT, fontweight="bold", va="center")
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=DPI, facecolor=F.BG)
        return buf.getvalue()
    finally:
        plt.close(fig)
