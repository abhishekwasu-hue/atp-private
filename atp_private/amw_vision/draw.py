"""Draw exactly what the model returned, in the reference style (order 14 V4): bold coloured labels without boxes, lines
between wave pivots, translucent zones, short dashed levels, a last-price tag. Vision live fix 1 (owner 9 Dec): no text panel -
ONE line under the chart (decision · area · SL · T1); the empty space right of the last bar is at most 8 % of the shown bars;
the level tags sit in the right gutter beside the price axis (never over candles or the price tag); the daily image shows its
last 120 bars and an intraday image starts a few bars before its earliest label (settings); labels never overlap; tags are cut
to 3 words + price. Collisions: move vertically first, then horizontally."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field

from . import frames as F

WIDTH = 1080                     # portrait-friendly: readable when a phone shows it 412 px wide
CHART_H = 900
LINE_H = 40
DPI = 100
LABEL_PT = 17
LEVEL_PT = 13
LEVEL_MIN_PT = 9
PANEL_PT = 14
FOOT_PT = 15
FOOT_H = 64
WRAP = 78
AX_LEFT, AX_WIDTH = 0.085, 0.70             # the price axis on the left; the right gutter (0.785-1.0) holds the tags
TAG_WORDS = 3
LAST_LAYOUT: dict = {}


@dataclass
class View:
    """Fix 1: what part of a frame the drawn chart shows (run.Settings carries the owner's values)."""
    image_bars: dict = field(default_factory=lambda: {"1d": 120})
    lead_bars: int = 6
    margin_pct: float = 8.0
    zoom_tfs: tuple = ("5m",)          # addendum 6: start at the plan area / REZ base (the last impulse's origin)

    @classmethod
    def of(cls, s) -> View:
        d = cls()
        return cls(dict(getattr(s, "image_bars", d.image_bars) or {}), int(getattr(s, "lead_bars", d.lead_bars)),
                   float(getattr(s, "margin_pct", d.margin_pct)), tuple(getattr(s, "zoom_tfs", d.zoom_tfs) or ()))

YELLOW, VIOLET, LIGHT_BLUE = "#ffd54f", "#ce93d8", "#81d4fa"
GREEN, RED, ORANGE, BLUE, WHITE = "#4caf50", "#ef5350", "#ffa726", "#42a5f5", "#e0e0e0"


CLASSIC = ("trendline", "channel_upper", "channel_lower")     # prompt v2.9 (8f): classic lines (Murphy / ChartSchool)
SR_KINDS = ("support", "resistance")


def classic(line: dict) -> bool:
    return str(line.get("family") or "").lower() in CLASSIC


def tentative(line: dict) -> bool:
    """8f: two touches = TENTATIVE (dashed), three or more = VALID (solid); `valid` false or touches < 3 = tentative."""
    if line.get("valid") is False:
        return True
    t = line.get("touches")
    return isinstance(t, (int, float)) and not isinstance(t, bool) and t < 3


def line_colour(line: dict) -> str:
    """Owner 11 Dec: support / lower line green, resistance / upper line red; a plain trend line by its slope (an up line
    is support); an Elliott line keeps the white wave-line colour."""
    fam = str(line.get("family") or "").lower()
    if fam == "channel_lower":
        return GREEN
    if fam == "channel_upper":
        return RED
    if fam == "trendline":
        return GREEN if float(line["p1"]) >= float(line["p0"]) else RED
    return WHITE


def _n_touches(x: dict) -> int | None:
    t = x.get("touches")
    return int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None


def _also(line: dict) -> str:
    """One line that is both an Elliott and a classic line is drawn once with both names (8f): the Elliott name = its kind
    when that is not a classic word."""
    k = str(line.get("kind") or "").strip()
    return "" if not k or k.lower() in ("line", "trendline", "trend line", "channel", "channel_upper", "channel_lower",
                                          "support", "resistance", "tl") else f" · {short_label(k)}"


def line_tag(line: dict, value: float, tf: str) -> str:
    """Tags (owner 11 Dec): "Channel low 25,640", "Channel high 26,120", "TL 25,700 (3)"; an Elliott line keeps its own tag."""
    fam = str(line.get("family") or "").lower()
    n = _n_touches(line)
    if fam == "channel_lower":
        return f"Channel low {tag_price(value)}{_also(line)}"
    if fam == "channel_upper":
        return f"Channel high {tag_price(value)}{_also(line)}"
    if fam == "trendline":
        return f"TL {tag_price(value)}{f' ({n})' if n else ''}{_also(line)}"
    return short_tag(strip_tf(line.get("text") or line.get("kind") or "line", tf), tag_price(value))


def sr_tag(level: dict) -> str:
    """"S 25,350 (3x)" / "R 26,140 (2x)" (owner 11 Dec)."""
    n = _n_touches(level)
    return f"{'S' if level.get('kind') == 'support' else 'R'} {tag_price(level['price'])}{f' ({n}x)' if n else ''}"


def degree_colour(label: dict) -> str:
    d = str(label.get("degree", "")).strip().lower()
    if d in ("0", "larger", "large", "higher") or d.startswith("larg"):
        return YELLOW
    if d in ("2", "forming", "sub", "minor") or d.startswith("form"):
        return LIGHT_BLUE
    return VIOLET


def level_colour(level: dict, last: float) -> str:
    k = level.get("kind")
    if k in SR_KINDS:                                       # v2.9: support green, resistance red
        return GREEN if k == "support" else RED
    if k == "invalidation":
        return RED
    if k == "deciding":
        return ORANGE
    return GREEN if float(level["price"]) >= last else RED


def rez_demand(zone: dict) -> bool | None:
    """Addendum 6: a REZ is a demand zone (buy plan) or a supply zone (sell plan): by its side, else by its edges (a demand
    zone's proximal line is above its distal line); None when neither tells."""
    s = str(zone.get("side", "")).lower()
    if s.startswith(("buy", "demand", "long")):
        return True
    if s.startswith(("sell", "supply", "short")):
        return False
    try:
        p, d = float(zone["proximal"]), float(zone["distal"])
    except (KeyError, TypeError, ValueError):
        return None
    return None if p == d else p > d


def rez_tag(zone: dict) -> str:
    """Addendum 6: the REZ tag "REZ <proximal>-<distal>" (low-high when the edges are not given)."""
    try:
        a, b = float(zone["proximal"]), float(zone["distal"])
    except (KeyError, TypeError, ValueError):
        a, b = float(zone["low"]), float(zone["high"])
    return f"REZ {tag_price(a)}-{tag_price(b)}"


def zone_colour(zone: dict) -> str:
    """Addendum 2: demand green, supply red; the plan area by its side as before. Addendum 6: a REZ by demand / supply."""
    k = str(zone.get("kind", "")).lower()
    if k in ("demand", "supply"):
        return GREEN if k == "demand" else RED
    if k == "rez":
        d = rez_demand(zone)
        return BLUE if d is None else GREEN if d else RED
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


def _view(frame: F.Frame, el: dict, view: View | None = None) -> tuple[int, int]:
    """(first shown bar, last bar). A timeframe in view.image_bars shows its last N bars; any other starts view.lead_bars
    bars before its earliest label (no label: the last 120 bars)."""
    v = view or View()
    n = len(frame.bars)
    if frame.tf in v.image_bars:
        return max(0, n - int(v.image_bars[frame.tf])), n - 1
    if frame.tf in v.zoom_tfs:                  # addendum 6: from the plan area / REZ base (the last impulse's origin)
        base = [int(z["from_bar"]) for z in el["zones"] if str(z.get("kind", "")).lower() in ("rez", "plan_area")
                and z.get("from_bar") is not None]
        if base:
            return max(0, min(base) - v.lead_bars), n - 1
    refs = [x["bar"] for x in el["labels"]]
    x0 = max(0, min(refs) - v.lead_bars) if refs else max(0, n - 120)
    return x0, n - 1


def margin_bars(span: int, pct: float) -> int:
    """Fix 1 (2): the empty bars right of the last bar - pct % of the shown bars, at least 2."""
    return max(2, math.ceil(span * pct / 100.0))


def in_view(el: dict, x0: int) -> dict:
    """The elements from the first shown bar on: labels before it are left out, a line that starts before it is cut at it
    (its price on the line), a zone starts at it."""
    out = {"labels": [x for x in el["labels"] if x["bar"] >= x0], "levels": list(el["levels"]), "zones": [], "lines": [],
           "expected_open": el.get("expected_open")}                # addendum 4: the GIFT implied-open tag
    for z in el["zones"]:
        out["zones"].append({**z, "from_bar": max(x0, z["from_bar"])} if z.get("from_bar") is not None else z)
    for ln in el["lines"]:
        end = ln.get("extend_to_bar") if ln.get("extend_to_bar") is not None else ln["to_bar"]
        if max(ln["to_bar"], end) < x0 and not classic(ln):     # v2.9: a classic line is extended right - always shown
            continue
        if ln["from_bar"] < x0 and ln["to_bar"] != ln["from_bar"]:
            slope = (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
            ln = {**ln, "from_bar": x0, "p0": ln["p0"] + slope * (x0 - ln["from_bar"])}
        out["lines"].append(ln)
    return out


_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d{3,})(?:\.\d+)?"
_PRICE = re.compile(rf"(?<![\w.])(?<![A-Za-z]-){_NUM}\s*-\s*{_NUM}(?![\w.])|(?<![\w.])(?<![A-Za-z]-){_NUM}(?![\w.])")
_OF = re.compile(r"\(\s*of\b[^)]*\)|\s+of\s+[^)]*(?=\))", re.IGNORECASE)
_SYMBOL = re.compile(r"^[^\w(]+$")


def short_label(text: str) -> str:
    """Fix 1 (4): a wave label without "(of ...)" suffixes ("(iv of 5)" -> "(iv)", "iii (of 5)" -> "iii"), at most 3 words."""
    t = _OF.sub("", str(text))
    t = re.sub(r"\(\s*\)", "", t)
    return " ".join(t.split()[:TAG_WORDS]) or str(text).strip()


def tag_price(v) -> str:
    return f"{float(v):,.0f}"


def short_tag(text: str, price: str) -> str:
    """Fix 1 (4, 5): a level / zone tag = the first 3 words of the model's tag (prices, brackets and "(of ...)" removed; a
    trailing sign dropped) + the price."""
    t = _OF.sub("", str(text))
    t = re.sub(r"\([^)]*\)", "", t)
    t = _PRICE.sub("", t)
    words = [w for w in t.split() if w]
    words = words[:TAG_WORDS]
    while words and _SYMBOL.match(words[-1]):
        words.pop()
    return " ".join(words + [price]).strip()


def _plan_of(obj: dict) -> dict | None:
    plans = [p for p in ((obj.get("q") or {}).get("plans") or []) if isinstance(p, dict)]
    if not plans:
        return None
    if any(p.get("scenario") for p in plans):   # order AMW-SCN S5: a scenario set -> the active scenario's plan
        from .live import plan_levels, scenario_plans
        sid = plan_levels(obj).get("active")
        hit = next((p for x, p, _ in scenario_plans(plans) if x == sid and not p.get("none")), None)
        if hit is not None:
            return hit
    ref = str((obj.get("decision") or {}).get("plan_ref") or "").upper()
    for p in plans:
        if ref and str(p.get("type", "")).upper() and str(p.get("type", "")).upper() in ref.replace("PLAN", " ").split():
            return p
    return next((p for p in plans if str(p.get("type", "")).upper() == "A"), plans[0])


def _side_word(side) -> str:
    s = str(side or "").lower()
    return "Buy" if s.startswith(("buy", "long", "bull", "up")) else "Sell" if s.startswith(("sell", "short", "bear", "down")) else ""


def chart_line(obj: dict) -> tuple[str, str]:
    """Fix 1 (1): (colour, the ONE line under every chart) = decision · area · SL · T1, from the JSON as given. SL = the
    plan's stop (its "stop" / "sl", else the setup invalidation, section 8b); T1 = the plan's first projection."""
    d = obj.get("decision") or {}
    act = str(d.get("action") or "?")
    c = d.get("confidence_pct")
    parts = [act.replace("_", " ") + (f" {c:g}%" if isinstance(c, (int, float)) and not isinstance(c, bool) else "")]
    p = _plan_of(obj)
    a = (p or {}).get("area") if p else (obj.get("q") or {}).get("Q3")
    if isinstance(a, dict) and _num_of(a.get("low")) is not None and _num_of(a.get("high")) is not None:
        lo, hi = sorted((float(a["low"]), float(a["high"])))
        word = _side_word((p or {}).get("side") or a.get("side")) or "Area"
        parts.append(f"{word} {tag_price(lo)}-{tag_price(hi)}")
    if p:
        sl = next((x for x in (_num_of(p.get(k)) for k in ("stop", "sl", "stop_loss", "invalidation")) if x is not None), None)
        if sl is not None:
            parts.append(f"SL {tag_price(sl)}")
        t1 = next((x for x in (_num_of(v) for v in p.get("projections") or []) if x is not None), None)
        if t1 is not None:
            parts.append(f"T1 {tag_price(t1)}")
    return ACTION_COLOUR.get(act, ORANGE), " \u00b7 ".join(parts)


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
        # fix 1 (4): no two labels overlap - further out from the pivot (zones allowed), then sideways, until free
        labels = [i["bb"] for i in self.items if i is not it and i["kind"] == "label"]
        for k in range(1, 25):
            for dx in (0, -size * 1.2, size * 1.2):
                bb = self._put(it, dx, sign * (base + h * (1 + k / 2)))
                if not _overlaps(bb, labels + self.reserved) and ok_x(bb):
                    return t
        self._put(it, 0, sign * base)                                    # nothing free: at the pivot
        return t

    def tag(self, text, price, colour, *, size, width):
        """Fix 1 (2): a level / zone tag in the right gutter beside the price axis (never over the candles), at its price;
        collisions with the price tag or another tag move it along the price axis only. The font shrinks to fit the gutter."""
        t = self.ax.annotate(text, (1.0, price), xycoords=("axes fraction", "data"), xytext=(8, 0),
                             textcoords="offset points", ha="left", va="center", color=colour, fontsize=size,
                             fontweight="bold", zorder=7, annotation_clip=False,
                             bbox={"boxstyle": "square,pad=0.08", "fc": F.BG, "ec": "none", "alpha": 0.9})
        while t.get_window_extent(self.r).width > width and size > LEVEL_MIN_PT:
            size -= 1
            t.set_fontsize(size)
        it = {"t": t, "kind": "tag", "bb": t.get_window_extent(self.r), "dy0": 0, "size": size}
        self.items.append(it)
        dy = 0.0
        for k in range(30):
            dy = (k + 1) // 2 * size * 1.25 * (1 if k % 2 else -1)
            t.set_position((8, dy))
            it["bb"] = t.get_window_extent(self.r)
            if not _overlaps(it["bb"], self.reserved + [i["bb"] for i in self.items if i is not it and i["kind"] == "tag"]):
                return t
        t.set_position((8, 0))
        it["bb"] = t.get_window_extent(self.r)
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


def annotated_png(frame: F.Frame, instrument: str, el: dict, obj: dict, view: View | None = None) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    v = view or View()
    last = frame.bars[-1]["close"]
    height = CHART_H + FOOT_H
    fig = plt.figure(figsize=(WIDTH / DPI, height / DPI), dpi=DPI)
    ax = fig.add_axes((AX_LEFT, (FOOT_H + 0.06 * CHART_H) / height, AX_WIDTH, CHART_H / height * 0.88))
    try:
        F.style(ax, fig)
        ax.yaxis.tick_left()                      # fix 1 (2): the right gutter holds the price tag and the level tags
        x0, xl = _view(frame, el, v)
        el = in_view(el, x0)
        span = xl - x0 + 1
        shown = frame.bars[x0:]
        F.candles(ax, shown, frame.live, width=0.6)      # x = each bar's table number, so a window keeps its bar numbers
        prices = [b["low"] for b in shown] + [b["high"] for b in shown]
        prices += [float(x["price"]) for x in el["levels"]]
        prices += [float(z[k]) for z in el["zones"] for k in ("low", "high")]
        if el.get("expected_open") is not None:
            prices.append(float(el["expected_open"]))
        lo, hi = min(prices), max(prices)
        pad = (hi - lo) * 0.07 or 1.0
        ax.set_ylim(lo - pad, hi + pad)
        right = xl + margin_bars(span, v.margin_pct)
        ax.set_xlim(x0 - 1, right)
        F.bar_ticks(ax, span)
        ax.tick_params(labelsize=12)
        ax.set_title(f"{instrument} {frame.tf} | {obj.get('status', '?')}", color=F.FG, fontsize=18,
                     fontweight="bold", loc="left")
        texts = []                                   # (text, price, colour)
        zone_patches = []
        for z in el["zones"]:
            c = zone_colour(z)
            zx = z["from_bar"] if z.get("from_bar") is not None else x0
            zlo, zhi = sorted((float(z["low"]), float(z["high"])))
            zone_patches.append(ax.add_patch(Rectangle((zx, zlo), right - zx, zhi - zlo, facecolor=c, alpha=0.16,
                                                       edgecolor=c, linewidth=1.0, zorder=1)))
            if str(z.get("kind", "")).lower() == "rez":            # addendum 6: "REZ <proximal>-<distal>"
                texts.append((rez_tag(z), (zlo + zhi) / 2, c))
                continue
            name = strip_tf(z.get("text") or z.get("label") or str(z.get("kind") if str(z.get("kind", "")).lower() in
                                                                   ("demand", "supply") else z.get("side", "area")), frame.tf)
            texts.append((short_tag(name, f"{tag_price(zlo)}-{tag_price(zhi)}"), (zlo + zhi) / 2, c))
        for ln in el["lines"]:
            c = line_colour(ln)
            style = (0, (6, 4)) if classic(ln) and tentative(ln) else "-"     # v2.9: tentative dashed, valid solid
            x1, y1 = ln["to_bar"], ln["p1"]
            if ln["to_bar"] != ln["from_bar"]:              # addendum 2: a wave line runs on to the right margin
                slope = (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
                x1, y1 = right, ln["p0"] + slope * (right - ln["from_bar"])
                at_last = ln["p0"] + slope * (xl - ln["from_bar"])       # from the two anchors, never the model's value
                texts.append((line_tag(ln, at_last, frame.tf), y1, c))
            ax.plot([ln["from_bar"], x1], [ln["p0"], y1], color=c, linewidth=1.6 if classic(ln) else 1.4,
                    linestyle=style, alpha=0.9 if classic(ln) else 0.85, zorder=4)
        for lv in el["levels"]:
            pv, c = float(lv["price"]), level_colour(lv, last)
            if lv.get("kind") in SR_KINDS:                   # v2.9: a horizontal S/R line across the window
                ax.plot([x0, right], [pv, pv], color=c, linewidth=1.3, alpha=0.8, zorder=3)
                texts.append((sr_tag(lv), pv, c))
                continue
            ax.plot([xl + 1, right], [pv, pv], color=c, linewidth=1.6, linestyle=(0, (5, 4)), zorder=4)
            texts.append((short_tag(strip_tf(lv.get("text") or lv["kind"], frame.tf), tag_price(pv)), pv, c))
        if el.get("expected_open") is not None:          # addendum 4: GIFT Nifty's implied open, a tag only (no bar there)
            eo = float(el["expected_open"])
            ax.plot([xl + 1, right], [eo, eo], color=BLUE, linewidth=1.0, linestyle=(0, (1, 3)), zorder=4)
            texts.append((f"Exp. open ~{tag_price(eo)}", eo, BLUE))
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        board = Board(ax, renderer)
        # the last-price tag and the live tag reserve their area; nothing is placed on them
        up = frame.bars[-1]["close"] >= frame.bars[-1]["open"]
        tag = ax.annotate(f"{last:,.2f}", (1.0, last), xycoords=("axes fraction", "data"), xytext=(4, 0),
                          textcoords="offset points", va="center", ha="left", color="#0b0e14", fontsize=13,
                          fontweight="bold", annotation_clip=False,
                          bbox={"boxstyle": "square,pad=0.25", "fc": F.UP if up else F.DOWN, "ec": "none"})
        ax.axhline(last, color=F.UP if up else F.DOWN, linewidth=0.8, linestyle=":", zorder=1)
        board.reserved.append(tag.get_window_extent(renderer))
        board.reserved += [t.get_window_extent(renderer) for t in ax.texts if t.get_text() == "live"]
        board.zones = [zp.get_window_extent(renderer) for zp in zone_patches]
        gutter = WIDTH * (1.0 - AX_LEFT - AX_WIDTH) - 16
        for txt, pv, c in texts:
            board.tag(txt, pv, c, size=LEVEL_PT, width=gutter)
        for lb in el["labels"]:
            board.label(short_label(lb["text"]), (lb["bar"], lb["price"]), degree_colour(lb), up=lb["at"] == "high",
                        size=LABEL_PT, base=8, x_range=(x0, xl))
        col, line = chart_line(obj)
        fig.text(0.02, (FOOT_H / 2) / height, "\u25cf", color=col, fontsize=FOOT_PT + 2, va="center")
        foot = fig.text(0.05, (FOOT_H / 2) / height, line, color=F.FG, fontsize=FOOT_PT, fontweight="bold", va="center")
        size = FOOT_PT
        while foot.get_window_extent(renderer).width > WIDTH * 0.93 and size > 10:
            size -= 1
            foot.set_fontsize(size)
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        LAST_LAYOUT.clear()                      # the placed boxes in pixels (tests and the proof check read them)
        LAST_LAYOUT.update(labels=[i["t"].get_window_extent(r) for i in board.items if i["kind"] == "label"],
                           tags=[i["t"].get_window_extent(r) for i in board.items if i["kind"] == "tag"],
                           price_tag=tag.get_window_extent(r), axes=ax.get_window_extent(r), view=(x0, xl, right),
                           foot=line, label_texts=[i["t"].get_text() for i in board.items if i["kind"] == "label"],
                           tag_texts=[i["t"].get_text() for i in board.items if i["kind"] == "tag"])
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=DPI, facecolor=F.BG)
        return buf.getvalue()
    finally:
        plt.close(fig)

