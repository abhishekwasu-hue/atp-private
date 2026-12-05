"""Mechanical handling of the model's JSON (order 14 V3): a shape check, dropping elements whose bars are not shown, snapping
labels and line ends to the table's high / low, and a log of every difference. Nothing is added, removed for analysis
reasons, recoloured or re-ranked."""
from __future__ import annotations

from .frames import Frame, norm_tf

STATUS = ("OK", "AMBIGUOUS", "UNVERIFIED")
BUDGET = {"labels": 20, "zones": 2, "levels": 6, "lines": 3}
LEVEL_KINDS = ("invalidation", "deciding", "projection")
AT = ("high", "low")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(obj) -> list[str]:
    """Shape errors (empty = usable). Only what drawing and sending need is required."""
    e: list[str] = []
    if not isinstance(obj, dict):
        return ["the output is not a JSON object"]
    if obj.get("status") not in STATUS:
        e.append(f"status must be one of {', '.join(STATUS)}")
    last = obj.get("last")
    if not isinstance(last, dict) or not _num(last.get("bar")) or not _num(last.get("price")):
        e.append("last must be {bar, price, live}")
    if not isinstance(obj.get("readings"), list) or not obj["readings"]:
        e.append("readings must be a non-empty list")
    q = obj.get("q")
    if not isinstance(q, dict) or any(k not in q for k in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")):
        e.append("q must hold Q1-Q6")
    if not isinstance(obj.get("report_mr"), str) or not obj["report_mr"].strip():
        e.append("report_mr must be a non-empty string")
    draw = obj.get("draw")
    if not isinstance(draw, dict):
        e.append("draw must be an object keyed by timeframe")
        return e
    for tf, d in draw.items():
        if not isinstance(d, dict):
            e.append(f"draw.{tf} must be an object")
            continue
        for key in ("labels", "lines", "zones", "levels"):
            if key in d and not isinstance(d[key], list):
                e.append(f"draw.{tf}.{key} must be a list")
        for i, x in enumerate(d.get("labels") or []):
            if not isinstance(x, dict) or not _num(x.get("bar")) or x.get("at") not in AT or not x.get("text"):
                e.append(f"draw.{tf}.labels[{i}] needs bar, at (high|low), text")
        for i, x in enumerate(d.get("lines") or []):
            if not isinstance(x, dict) or not all(_num(x.get(k)) for k in ("from_bar", "to_bar")) or \
                    x.get("from_at") not in AT or x.get("to_at") not in AT:
                e.append(f"draw.{tf}.lines[{i}] needs from_bar, from_at, to_bar, to_at")
        for i, x in enumerate(d.get("zones") or []):
            if not isinstance(x, dict) or not _num(x.get("low")) or not _num(x.get("high")):
                e.append(f"draw.{tf}.zones[{i}] needs low, high")
        for i, x in enumerate(d.get("levels") or []):
            if not isinstance(x, dict) or not _num(x.get("price")) or x.get("kind") not in LEVEL_KINDS:
                e.append(f"draw.{tf}.levels[{i}] needs kind ({'|'.join(LEVEL_KINDS)}) and price")
    return e


def _in(frame: Frame, bar) -> bool:
    return _num(bar) and float(bar).is_integer() and 0 <= int(bar) < len(frame.bars)


def mechanical(obj: dict, frames: dict[str, Frame]) -> tuple[dict[str, dict], list[str]]:
    """Per shown timeframe: the elements to draw (labels and line ends carry the table price) and the log."""
    log: list[str] = []
    out: dict[str, dict] = {tf: {"labels": [], "lines": [], "zones": [], "levels": []} for tf in frames}
    for key, d in (obj.get("draw") or {}).items():
        tf = norm_tf(key)
        if tf not in frames:
            log.append(f"draw.{key}: timeframe not shown, dropped")
            continue
        f = frames[tf]
        for x in d.get("labels") or []:
            if not _in(f, x["bar"]):
                log.append(f"{tf} label {x['text']!r} bar {x['bar']} outside 0-{len(f.bars) - 1}, dropped")
                continue
            row = f.bars[int(x["bar"])]
            price = row[x["at"]]
            if _num(x.get("price")) and abs(float(x["price"]) - price) > 1e-9:
                log.append(f"{tf} label {x['text']!r} bar {x['bar']}: model price {x['price']} vs table {x['at']} {price}")
            out[tf]["labels"].append({**x, "bar": int(x["bar"]), "price": price})
        for x in d.get("lines") or []:
            if not (_in(f, x["from_bar"]) and _in(f, x["to_bar"])):
                log.append(f"{tf} line {x.get('kind')!r} bars {x['from_bar']}-{x['to_bar']} outside the chart, dropped")
                continue
            p0 = f.bars[int(x["from_bar"])][x["from_at"]]
            p1 = f.bars[int(x["to_bar"])][x["to_at"]]
            ext = x.get("extend_to_bar")
            out[tf]["lines"].append({**x, "from_bar": int(x["from_bar"]), "to_bar": int(x["to_bar"]), "p0": p0, "p1": p1,
                                     "extend_to_bar": int(ext) if _num(ext) else None})
        for x in d.get("zones") or []:
            fb = x.get("from_bar")
            if fb is not None and not _in(f, fb):
                log.append(f"{tf} zone {x.get('side')} from bar {fb} outside the chart, drawn from bar 0")
                fb = 0
            out[tf]["zones"].append({**x, "from_bar": int(fb) if fb is not None else None})
        out[tf]["levels"].extend(dict(x) for x in d.get("levels") or [])
        for key2, cap in BUDGET.items():
            n = len(out[tf][key2])
            if n > cap:
                log.append(f"{tf} {key2}: {n} drawn, model budget {cap} (excess {n - cap}, all drawn)")
    last = obj.get("last") or {}
    low = frames[min(frames, key=lambda t: _rank(t))] if frames else None
    if low is not None and low.bars and _num(last.get("price")):
        table = low.bars[-1]["close"]
        if abs(float(last["price"]) - table) > 1e-9:
            log.append(f"last price {last['price']} vs table close {table} ({low.tf})")
    return out, log


def _rank(tf: str) -> int:
    from .frames import TF_MINUTES
    return TF_MINUTES[tf]
