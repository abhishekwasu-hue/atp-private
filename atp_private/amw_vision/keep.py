"""Owner 10 Dec (DECISIONS "LOCAL read keeps the plan"): after a confirmed break the LOCAL read changes only what the break
affects. The earlier 15m / 5m marking (ATP's stored chart layer: per timeframe the bar start times and the drawn elements) is
moved onto the new OHLC table by bar start time and kept exactly as it was; the model names the ids it removes ("remove") and
draws only new items. Display and watch only - nothing here reads the market or changes a decision.

An earlier item whose bars are no longer in the new table is left out (it is not on the chart); a line keeps its two pivots
and is extended again from them (its old value at the last bar is not carried)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from .frames import Frame

KINDS = (("labels", "L"), ("lines", "N"), ("zones", "Z"), ("levels", "V"))
TFS = ("15m", "5m")


def _times(item: Any) -> list[str]:
    bars = item.get("bars") if isinstance(item, dict) else None
    return [str(b[0]) for b in bars or [] if isinstance(b, list | tuple) and b]


def _index(frame: Frame) -> dict[str, int]:
    out = {}
    for i, b in enumerate(frame.bars):
        t = b["t"]
        out[t.isoformat() if isinstance(t, datetime) else str(t)] = i
    return out


def _bar(old_times: list[str], new_index: dict[str, int], n: Any) -> int | None:
    """The new table's row of the earlier table's bar n (by its start time); None when it is not in the new table."""
    if isinstance(n, bool) or not isinstance(n, int | float) or int(n) != n or not 0 <= int(n) < len(old_times):
        return None
    return new_index.get(old_times[int(n)])


def earlier(previous: dict | None, shown: dict[str, Frame]) -> dict[str, dict[str, list[dict]]]:
    """{tf: {"labels" | "lines" | "zones" | "levels": [item + "id"]}} for 15m / 5m, bars renumbered to the new table."""
    out: dict[str, dict[str, list[dict]]] = {}
    for tf in TFS:
        item = (previous or {}).get(tf)
        if tf not in shown or not isinstance(item, dict):
            continue
        old, new = _times(item), _index(shown[tf])
        got: dict[str, list[dict]] = {k: [] for k, _ in KINDS}
        for key, tag in KINDS:
            for x in item.get(key) or []:
                if not isinstance(x, dict):
                    continue
                y = dict(x)
                if key == "labels":
                    b = _bar(old, new, x.get("bar"))
                    if b is None:
                        continue
                    y["bar"] = b
                elif key == "lines":
                    b0, b1 = _bar(old, new, x.get("from_bar")), _bar(old, new, x.get("to_bar"))
                    if b0 is None or b1 is None or x.get("from_at") not in ("high", "low") or x.get("to_at") not in ("high", "low"):
                        continue
                    y.update(from_bar=b0, to_bar=b1, extend_to_bar=None)
                    y.pop("value_at_last_bar", None)
                elif key == "zones" and x.get("from_bar") is not None:
                    y["from_bar"] = _bar(old, new, x.get("from_bar"))       # an old base off the table: the zone stays, unanchored
                y["id"] = f"{tf}:{tag}{len(got[key]) + 1}"
                got[key].append(y)
        if any(got.values()):
            out[tf] = got
    return out


def _price(x: Any) -> str:
    try:
        return f"{float(x):,.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "-"


def _describe(key: str, x: dict) -> str:
    if key == "labels":
        return f"label {x.get('text')!s} at bar {x['bar']} {x.get('at')} ({x.get('degree') or 'current'})"
    if key == "lines":
        return (f"line {x.get('kind') or 'line'} from bar {x['from_bar']} {x['from_at']} to bar {x['to_bar']} {x['to_at']}"
                + (f" - {x['text']}" if x.get("text") else ""))
    if key == "zones":
        lo, hi = (x.get("distal"), x.get("proximal")) if x.get("proximal") is not None else (x.get("low"), x.get("high"))
        base = f" from bar {x['from_bar']}" if x.get("from_bar") is not None else ""
        return f"zone {x.get('kind') or 'zone'} {x.get('side') or ''} {_price(hi)}-{_price(lo)}{base}".replace("  ", " ")
    return f"level {x.get('kind')} {_price(x.get('price'))}" + (f" ({x['text']})" if x.get("text") else "")


def earlier_text(kept: dict[str, dict[str, list[dict]]]) -> str:
    """The input block: every earlier item with its id, in the new table's bar numbers."""
    rows = [f"{x['id']}: {_describe(key, x)}" for tf in TFS for key, _ in KINDS for x in (kept.get(tf) or {}).get(key, [])]
    if not rows:
        return "Earlier 15m / 5m marking: none."
    return ("Earlier 15m / 5m marking (bar numbers of the tables above). The code keeps each item exactly as it is; list in "
            "\"remove\" the ids the break makes wrong and draw only new items:\n" + "\n".join(rows))


def merged(kept: dict[str, dict[str, list[dict]]], elements: dict[str, dict], remove: Any) -> tuple[dict[str, dict], list[str]]:
    """(elements with the kept earlier items first, the ids removed). Unknown ids in `remove` are ignored."""
    gone = {str(r) for r in remove} if isinstance(remove, list) else set()
    out = {tf: {k: list(v) if isinstance(v, list) else v for k, v in el.items()} for tf, el in elements.items()}
    removed = []
    for tf, got in kept.items():
        if tf not in out:
            continue
        for key, _ in KINDS:
            keep = []
            for x in got.get(key, []):
                if x["id"] in gone:
                    removed.append(x["id"])
                    continue
                keep.append({k: v for k, v in x.items() if k != "id"})
            out[tf][key] = keep + list(out[tf].get(key) or [])
    return out, removed


__all__ = ["KINDS", "TFS", "earlier", "earlier_text", "merged"]
