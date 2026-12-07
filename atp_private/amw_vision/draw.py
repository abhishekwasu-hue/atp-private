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


def _legs(o: dict) -> tuple[str, str]:
    """('22,600/22,500', 'cr' | 'dr') from the legs (credit = sold premium above bought premium)."""
    legs = o.get("legs") or []
    strikes = "/".join(f"{float(g['strike']):,.0f}" for g in legs if isinstance(g.get("strike"), (int, float)))
    net = sum((1 if str(g.get("action", "")).upper() == "SELL" else -1) * float(g.get("price") or 0) for g in legs
              if isinstance(g.get("price"), (int, float)))
    return strikes, ("cr" if net > 0 else "dr")


def _num_of(v):
    if isinstance(v, dict):
        v = v.get("price")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def plan_line(p: dict) -> str:
    """One compact numeric line per plan (order 15 drawing 6); the prose stays in the Marathi report."""
    a = p.get("area") or {}
    projs = [x for x in (_num_of(v) for v in p.get("projections") or []) if x is not None]
    o = p.get("option") or {}
    strikes, crdr = _legs(o)
    net = _num_of(o.get("net_per_lot")) if not isinstance(o.get("net_per_lot"), str) else None
    opt = f"{_txt(o.get('structure'))} {strikes}" + (f" {crdr} {abs(net):g}" if net is not None else "")
    st = _txt(p.get("Q4_status"))
    miss = p.get("missing_step")
    return " | ".join([
        f"Plan {p.get('type', '?')} {_txt(p.get('side'))} {_txt(p.get('setup_id'))}",
        f"area {_p(a.get('low'))}-{_p(a.get('high'))}",
        f"void {_p(_num_of(p.get('invalidation')))}",
        " > ".join(_p(x) for x in projs[:3]) or "-",
        opt.strip(),
        _txt(p.get("horizon_fit")),
        f"{st}: {_txt(miss)}" if miss else st])


def decision_line(obj: dict) -> str:
    d = obj.get("decision") or {}
    act = str(d.get("action", "?"))
    c = d.get("confidence_pct")
    parts = [f"{act.replace('_', ' ')} " + (f"{c:g}%" if isinstance(c, (int, float)) else f"{_txt(c)}%")]
    if d.get("plan_ref"):
        parts.append(f"plan {_txt(d.get('plan_ref'))}")
    if act == "WAIT" and d.get("ready_condition"):
        parts.append(f"ready: {_txt(d.get('ready_condition'))}")
    if d.get("wrong_if"):
        parts.append(f"wrong if: {_txt(d.get('wrong_if'))}")
    return " | ".join(parts)


ACTION_COLOUR = {"TRADE_NOW": "#4caf50", "WAIT": "#ffa726", "NO_TRADE": "#ef5350"}


def panel(obj: dict, last: float) -> list[tuple[str, str]]:
    """Order 15: the decision first, then one compact line per plan, then status / primary / void / deciding.
    Answers without a decision (order 14) keep the Q1-Q6 rows."""
    if isinstance(obj.get("decision"), dict):
        rows = [(ACTION_COLOUR.get((obj["decision"]).get("action"), ORANGE), decision_line(obj))]
        for p in (obj.get("q") or {}).get("plans") or []:
            side = str(p.get("side", "")).lower()
            rows.append((GREEN if side.startswith(("buy", "long", "bull", "up")) else
                         RED if side.startswith(("sell", "short", "bear", "down")) else BLUE, plan_line(p)))
        q = obj.get("q") or {}
        r0 = (obj.get("readings") or [{}])[0]
        tail = [f"{obj.get('status', '?')}: {r0.get('name', '?')} ({_p(r0.get('weight_pct'))}%)",
                f"Q5 {_p(_num_of(q.get('Q5')))}"]
        if _num_of(q.get("plan_invalidation")) is not None:
            tail.append(f"plan void {_p(_num_of(q.get('plan_invalidation')))}")
        if _num_of(q.get("deciding")) is not None:
            tail.append(f"deciding {_p(_num_of(q.get('deciding')))}")
        rows.append((VIOLET, " | ".join(tail)))
        return rows
    return _panel_q(obj, last)


def _panel_q(obj: dict, last: float) -> list[tuple[str, str]]:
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


def _hit(bb, boxes, pad=2) -> list:
    return [p for p in boxes if bb.x0 - pad < p.x1 and bb.x1 + pad > p.x0 and bb.y0 - pad < p.y1 and bb.y1 + pad > p.y0]


class Board:
    """Every placed text with its pixel box. Reserved boxes (last-price tag, live tag) never move and nothing covers them;
    wave labels may push a level / zone text (the "other text") along its own line, never the reverse."""

    def __init__(self, ax, renderer):
        self.ax, self.r = ax, renderer
        self.reserved: list = []          # boxes
        self.zones: list = []             # zone boxes (labels never move into them)
        self.items: list[dict] = []       # {"t": artist, "bb": box, "kind": "label"|"text", "tries": [...]}

    def boxes(self, skip=None):
        return self.reserved + [i["bb"] for i in self.items if i is not skip]

    def _put(self, it, dx, dy):
        it["t"].set_position((dx, dy))
        it["bb"] = it["t"].get_window_extent(self.r)
        return it["bb"]

    def _fits(self, it, bb, ok_x):
        return not _overlaps(bb, self.boxes(skip=it)) and (it["kind"] != "label" or not _overlaps(bb, self.zones)) \
            and ok_x(bb)

    def label(self, text, xy, colour, *, up: bool, size, base, x_range):
        """Order 15 drawing 3: stays at its pivot; moves at most 1.5 label heights vertically, then a small horizontal
        shift; never into a zone, never beside the candles' range. Still colliding: kept at the pivot and the other
        text is moved."""
        sign = 1 if up else -1
        t = self.ax.annotate(text, xy, xytext=(0, sign * base), textcoords="offset points", ha="center",
                             va="bottom" if up else "top", color=colour, fontsize=size, fontweight="bold", zorder=6,
                             annotation_clip=False)
        it = {"t": t, "kind": "label", "bb": t.get_window_extent(self.r)}
        h = size * 1.5
        steps = [base + h * k / 3 for k in range(4)]                      # 0 .. 1.5 label heights
        tries = [(0, sign * dy) for dy in steps] + [(dx, sign * dy) for dy in steps for dx in (-size * 0.7, size * 0.7)]
        lo, hi = x_range

        def ok_x(bb):
            cx = self.ax.transData.inverted().transform(((bb.x0 + bb.x1) / 2, bb.y0))[0]
            return lo - 0.5 <= cx <= hi + 0.5

        self.items.append(it)
        for dx, dy in tries:
            if self._fits(it, self._put(it, dx, dy), ok_x):
                return t
        self._put(it, 0, sign * base)                                    # keep it at the pivot
        for other in [i for i in self.items if i is not it and i["kind"] == "text" and _hit(it["bb"], [i["bb"]])]:
            self.move_text(other)
        return t

    def text(self, text, xy, colour, *, size, ha="right", va="bottom", dy0=2):
        """Order 15 drawing 4: level / zone text on its own line at the right side (x fixed in the empty right margin);
        collisions move it along the price axis only."""
        t = self.ax.annotate(text, xy, xytext=(0, dy0), textcoords="offset points", ha=ha, va=va, color=colour,
                             fontsize=size, fontweight="bold", zorder=7, annotation_clip=False,
                             bbox={"boxstyle": "square,pad=0.08", "fc": F.BG, "ec": "none", "alpha": 0.9})
        it = {"t": t, "kind": "text", "bb": t.get_window_extent(self.r), "dy0": dy0, "size": size}
        self.items.append(it)
        self.move_text(it)
        return t

    def move_text(self, it):
        dy0, sz = it["dy0"], it["size"]
        for k in range(14):
            dy = dy0 + (k + 1) // 2 * sz * 1.1 * (1 if k % 2 else -1) if k else dy0
            if not _overlaps(self._put(it, 0, dy), self.boxes(skip=it)):
                return
        self._put(it, 0, dy0)


_TF_PREFIX = re.compile(r"^\s*(1d|d|daily|1h|60m|1hr|h|15m|15|5m|5)\b\s*[:\-=]?\s*", re.IGNORECASE)
_TF_ALIASES = {"1d": ("1d", "d", "daily"), "1h": ("1h", "60m", "1hr", "h"), "15m": ("15m", "15"), "5m": ("5m", "5")}


def strip_tf(text: str, tf: str) -> str:
    """Order 15 drawing 6: drop the chart's own timeframe prefix ("15m: ...") from level / zone text."""
    m = _TF_PREFIX.match(str(text))
    if m and m.group(1).lower() in _TF_ALIASES.get(tf, (tf,)):
        rest = str(text)[m.end():]
        return rest or str(text)
    return str(text)


def wrap(text: str, width: int = WRAP) -> list[str]:
    """Order 15 drawing 6: no truncation; a long line continues on the next line."""
    import textwrap
    return textwrap.wrap(" ".join(str(text).split()), width, subsequent_indent="   ") or [""]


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
        wrapped = wrap(text)
        lines.append((col, wrapped[0], True))
        lines.extend((col, w, False) for w in wrapped[1:])
    panel_h = LINE_H * len(lines) + 20
    height = CHART_H + panel_h
    fig = plt.figure(figsize=(WIDTH / DPI, height / DPI), dpi=DPI)
    ax = fig.add_axes((0.02, panel_h / height + 0.03 * CHART_H / height, 0.83, CHART_H / height * 0.90))
    pax = fig.add_axes((0.0, 0.0, 1.0, panel_h / height))
    try:
        F.style(ax, fig)
        x0, xl = _view(frame, el)
        span = xl - x0 + 1
        shown = frame.bars[x0:]
        F.candles(ax, shown, frame.live, width=0.6)
        prices = [b["low"] for b in shown] + [b["high"] for b in shown]
        prices += [float(v["price"]) for v in el["levels"]]
        prices += [float(z[k]) for z in el["zones"] for k in ("low", "high")]
        lo, hi = min(prices), max(prices)
        pad = (hi - lo) * 0.07 or 1.0
        ax.set_ylim(lo - pad, hi + pad)
        texts = []                                   # (kind, text, price, colour, zone or None)
        for z in el["zones"]:
            zlo, zhi = sorted((float(z["low"]), float(z["high"])))
            name = strip_tf(z.get("text") or z.get("label") or str(z.get("side", "area")), frame.tf)
            texts.append(("zone", with_price(name, f"{zlo:,.2f}-{zhi:,.2f}", (zlo, zhi)), zhi, zone_colour(z), z))
        for v in el["levels"]:
            pv = float(v["price"])
            texts.append(("level", with_price(strip_tf(v.get("text") or v["kind"], frame.tf), f"{pv:,.2f}", (pv,)),
                          pv, level_colour(v, last), v))
        # drawing 4: the empty right margin is made wide enough for the widest level / zone text
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        widest = 0.0
        for _k, txt, *_ in texts:
            probe = ax.text(0, 0, txt, fontsize=LEVEL_PT, fontweight="bold")
            widest = max(widest, probe.get_window_extent(renderer).width)
            probe.remove()
        axw = ax.get_window_extent(renderer).width
        n = span + 1
        need = (widest + 16) * n / max(axw - widest - 16, axw * 0.25) if texts else 0
        right = xl + max(8, int(span * 0.22), int(need) + 2)
        ax.set_xlim(x0 - 1, right)
        F.bar_ticks(ax, span)
        ax.tick_params(labelsize=12)
        ax.set_title(f"{instrument} {frame.tf} | {obj.get('status', '?')}", color=F.FG, fontsize=18,
                     fontweight="bold", loc="left")
        zone_patches = []
        for z in el["zones"]:
            c = zone_colour(z)
            zx = z["from_bar"] if z.get("from_bar") is not None else x0
            zlo, zhi = sorted((float(z["low"]), float(z["high"])))
            zone_patches.append(ax.add_patch(Rectangle((zx, zlo), right - zx, zhi - zlo, facecolor=c, alpha=0.16,
                                                       edgecolor=c, linewidth=1.0, zorder=1)))
        for ln in el["lines"]:
            x1, y1 = ln["to_bar"], ln["p1"]
            ext = ln.get("extend_to_bar")
            if ext is not None and ext != ln["from_bar"] and ln["to_bar"] != ln["from_bar"]:
                slope = (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
                x1, y1 = ext, ln["p0"] + slope * (ext - ln["from_bar"])
            ax.plot([ln["from_bar"], x1], [ln["p0"], y1], color=WHITE, linewidth=1.4, alpha=0.85, zorder=4)
        for kind, _t, pv, c, _src in texts:
            if kind == "level":
                ax.plot([xl + 1, right], [pv, pv], color=c, linewidth=1.6, linestyle=(0, (5, 4)), zorder=4)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        board = Board(ax, renderer)
        # drawing 5: the last-price tag and the live tag reserve their area; nothing is placed on them
        up = frame.bars[-1]["close"] >= frame.bars[-1]["open"]
        tag = ax.annotate(f"{last:,.2f}", (1.0, last), xycoords=("axes fraction", "data"), xytext=(4, 0),
                          textcoords="offset points", va="center", ha="left", color="#0b0e14", fontsize=13,
                          fontweight="bold", annotation_clip=False,
                          bbox={"boxstyle": "square,pad=0.25", "fc": F.UP if up else F.DOWN, "ec": "none"})
        ax.axhline(last, color=F.UP if up else F.DOWN, linewidth=0.8, linestyle=":", zorder=1)
        board.reserved.append(tag.get_window_extent(renderer))
        board.reserved += [t.get_window_extent(renderer) for t in ax.texts if t.get_text() == "live"]
        board.zones = [zp.get_window_extent(renderer) for zp in zone_patches]
        for kind, txt, pv, c, _src in texts:
            board.text(txt, (right, pv), c, size=LEVEL_PT, dy0=2 if kind == "level" else 3)
        for lb in el["labels"]:
            board.label(str(lb["text"]), (lb["bar"], lb["price"]), degree_colour(lb), up=lb["at"] == "high",
                        size=LABEL_PT, base=8, x_range=(x0, xl))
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
