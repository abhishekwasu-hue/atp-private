"""Model input per timeframe: the bars shown (closed bars plus the forming bar marked live), the OHLC text table and a clean
bar-numbered candle chart. Bar 0 is the first bar shown. No dates anywhere in the model input."""
from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

TF_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440, "1w": 10080}
ORDER = ("1w", "1d", "4h", "1h", "30m", "15m", "5m", "1m")      # highest first
ALIASES = {"1H": "1h", "H": "1h", "4H": "4h", "1D": "1d", "D": "1d", "1W": "1w", "W": "1w", "60m": "1h", "1M": "1m"}
LONG_SIDE = 2400                                                     # pixels (<= 2576)
SHORT_SIDE = 1350


def norm_tf(tf: str) -> str | None:
    t = str(tf).strip()
    t = ALIASES.get(t, t).lower()
    return t if t in TF_MINUTES else None


@dataclass
class Frame:
    tf: str
    bars: list[dict]          # {"bar", "open", "high", "low", "close", "t"(datetime, never sent), "rsi"?}
    live: bool                # the last bar is still forming
    rsi_period: int | None

    def row(self, n: int) -> dict | None:
        return self.bars[n] if 0 <= n < len(self.bars) else None


def _ts(x) -> datetime:
    if isinstance(x, datetime):
        return x if x.tzinfo else x.replace(tzinfo=UTC)
    if isinstance(x, (int, float)):
        return datetime.fromtimestamp(float(x), UTC)
    return datetime.fromisoformat(str(x))


def wilder_rsi(closes: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if period < 1 or len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    ag, al = gains / period, losses / period

    def val(g, lo):
        return 100.0 if lo == 0 else 100.0 - 100.0 / (1.0 + g / lo)

    out[period] = val(ag, al)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (period - 1) + max(d, 0.0)) / period
        al = (al * (period - 1) + max(-d, 0.0)) / period
        out[i] = val(ag, al)
    return out


def build(tf: str, candles: list[dict], as_of, count: int, *, rsi_period: int | None = None,
          close_at: datetime | None = None) -> Frame:
    """The last `count` bars that started at or before as_of. The last one is live when it has not closed by as_of
    (its end = start + timeframe, or the given close_at of the market when that comes first)."""
    now = _ts(as_of)
    rows = sorted(({**c, "t": _ts(c.get("t", c.get("timestamp")))} for c in candles), key=lambda r: r["t"])
    rows = [r for r in rows if r["t"] <= now]
    closes = [float(r["close"]) for r in rows]
    rsi = wilder_rsi(closes, rsi_period) if rsi_period else [None] * len(rows)
    for r, v in zip(rows, rsi, strict=True):
        r["rsi"] = v
    rows = rows[-count:] if count > 0 else rows
    bars = [{"bar": i, "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]),
             "close": float(r["close"]), "t": r["t"], "rsi": r["rsi"]} for i, r in enumerate(rows)]
    live = False
    if bars:
        end = bars[-1]["t"] + timedelta(minutes=TF_MINUTES[tf])
        if close_at is not None and bars[-1]["t"] < close_at < end:
            end = close_at
        live = now < end
    return Frame(tf, bars, live, rsi_period)


def _fmt(x: float) -> str:
    return f"{x:.2f}"


def gap_bars(frame: Frame) -> set[int]:
    """Order 15 data 2: bars with open = high = low = close (zero range) are feed gaps, flagged, never sent as real bars."""
    return {b["bar"] for b in frame.bars if b["open"] == b["high"] == b["low"] == b["close"]}


def table(frame: Frame, instrument: str) -> str:
    rsi = frame.rsi_period is not None
    head = f"OHLC table: {instrument} {frame.tf} (bars 0-{len(frame.bars) - 1}"
    head += f"; bar {len(frame.bars) - 1} is live, still forming)" if frame.live else "; all bars closed)"
    gaps = gap_bars(frame)
    if gaps:
        head += (f"; {len(gaps)} bar(s) marked gap = O=H=L=C, zero range: a feed gap, not a real bar; do not read "
                 "structure or prices from them")
    cols = "bar,open,high,low,close" + (f",rsi{frame.rsi_period}" if rsi else "") + ",flag"
    lines = [head, cols]
    for b in frame.bars:
        cells = [str(b["bar"]), _fmt(b["open"]), _fmt(b["high"]), _fmt(b["low"]), _fmt(b["close"])]
        if rsi:
            cells.append("" if b["rsi"] is None else f"{b['rsi']:.1f}")
        cells.append("gap" if b["bar"] in gaps else "")
        lines.append(",".join(cells))
    return "\n".join(lines)


# ---------------------------------------------------------------- clean chart
BG, FG, GRID, UP, DOWN, LIVE = "#0b0e14", "#c9d1d9", "#1c2230", "#26a69a", "#ef5350", "#4fc3f7"


def candles(ax, bars: list[dict], live: bool, *, width: float = 0.6) -> None:
    for b in bars:
        up = b["close"] >= b["open"]
        col = UP if up else DOWN
        ax.vlines(b["bar"], b["low"], b["high"], color=col, linewidth=1.0, zorder=2)
        lo, hi = sorted((b["open"], b["close"]))
        if hi - lo <= 0:
            ax.hlines(lo, b["bar"] - width / 2, b["bar"] + width / 2, color=col, linewidth=1.2, zorder=3)
        else:
            ax.bar(b["bar"], hi - lo, width, lo, color=col, edgecolor=col, linewidth=0.6, zorder=3)
    if live and bars:
        b = bars[-1]
        ax.annotate("live", (b["bar"], b["high"]), xytext=(0, 12), textcoords="offset points", ha="center",
                    color=LIVE, fontsize=12, fontweight="bold")


def style(ax, fig) -> None:
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.tick_params(colors=FG, labelsize=12)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.yaxis.tick_right()
    ax.yaxis.set_major_formatter(_price_fmt())


def _price_fmt():
    from matplotlib.ticker import FuncFormatter
    return FuncFormatter(lambda v, _p: f"{v:,.2f}")


def bar_ticks(ax, n: int, step: int = 10) -> None:
    from matplotlib.ticker import MultipleLocator
    ax.xaxis.set_major_locator(MultipleLocator(step))
    ax.xaxis.set_major_formatter(_int_fmt())
    for t in ax.get_xticklabels():
        t.set_rotation(90 if n > 150 else 0)


def _int_fmt():
    from matplotlib.ticker import FuncFormatter
    return FuncFormatter(lambda v, _p: f"{round(v)}")


def clean_png(frame: Frame, instrument: str) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dpi = 100
    fig, ax = plt.subplots(figsize=(LONG_SIDE / dpi, SHORT_SIDE / dpi), dpi=dpi)
    try:
        style(ax, fig)
        candles(ax, frame.bars, frame.live)
        n = len(frame.bars)
        ax.set_xlim(-1, n + 2)
        lo = min(b["low"] for b in frame.bars)
        hi = max(b["high"] for b in frame.bars)
        pad = (hi - lo) * 0.04 or 1.0
        ax.set_ylim(lo - pad, hi + pad)
        bar_ticks(ax, n)
        ax.set_xlabel("bar number", color=FG, fontsize=12)
        ax.set_title(f"{instrument} {frame.tf}", color=FG, fontsize=16, fontweight="bold", loc="left")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, facecolor=BG)
        return buf.getvalue()
    finally:
        plt.close(fig)
