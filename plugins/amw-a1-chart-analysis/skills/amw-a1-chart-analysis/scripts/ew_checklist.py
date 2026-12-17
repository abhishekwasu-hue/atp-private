"""AMW-CHECK CLI: the engine checklist C1-C28 of every timeframe for a bars dump.

    python ew_checklist.py BARS_DIR_OR_JSON [--cutoff EPOCH_SECONDS] [--json]

BARS_DIR_OR_JSON: a JSON file {timeframe: [{t, open, high, low, close}, ...]} (t = bar close, epoch seconds), or a
folder of <timeframe>.json (a list of such bars) / <timeframe>.csv (columns t,open,high,low,close) files. The read is
the engine's own (ew_chart_reading.readings on closed bars up to the cutoff); nothing is added. Prints per timeframe
each item's state and its evidence, then the plan's decision, plan B, the horizon and the S/R notes.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def load(path: str) -> dict:
    p = Path(path)
    if p.is_file():
        data = json.loads(p.read_text())
        return {str(tf): list(rows) for tf, rows in data.items()}
    out = {}
    for f in sorted(p.iterdir()):
        if f.suffix == ".json":
            out[f.stem] = json.loads(f.read_text())
        elif f.suffix == ".csv":
            with f.open(newline="") as fh:
                out[f.stem] = [{"t": int(float(r["t"])), **{k: float(r[k]) for k in ("open", "high", "low", "close")}}
                               for r in csv.DictReader(fh)]
    return out


def report(read: dict) -> list[str]:
    lines = []
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        plan = r.get("plan") or {}
        lines.append(f"== {tf}: {r.get('status')} | trend {r.get('trend')} | "
                     f"{(plan.get('q4') or {}).get('text') or 'no plan'}")
        for c in r.get("checklist") or []:
            lines.append(f"  {c['id']:>3} {c['state']:<4} {c['text']}")
        if r.get("cannot_read"):
            lines.append(f"  {r['cannot_read']}")
        pb = r.get("plan_b")
        lines.append(f"  plan B: {pb if pb else 'none'}")
        if plan.get("horizon"):
            lines.append(f"  horizon: {plan['horizon']}")
        for x in r.get("sr_levels") or []:
            lines.append(f"  {x['kind']} {x['price']} ({x['touches']}x){' - ' + x['note'] if x.get('note') else ''}")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bars")
    ap.add_argument("--cutoff", type=int, default=None)
    ap.add_argument("--json", action="store_true", help="print the checklist per timeframe as JSON")
    a = ap.parse_args(argv)
    import ew_chart_reading as CR
    read = CR.readings(load(a.bars), {}, a.cutoff)
    if a.json:
        print(json.dumps({tf: r.get("checklist") for tf, r in read.items() if isinstance(r, dict)}, indent=1))
    else:
        print("\n".join(report(read)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
