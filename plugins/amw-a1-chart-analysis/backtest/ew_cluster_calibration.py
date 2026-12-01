"""Cluster-tolerance calibration (owner follow-up 2, item 6). Research only: it sets no live value.

Definition under test (ew_engine.price_clusters): band = tolerance x reference swing, where the reference swing is the
count's full price range; a cluster needs at least 3 levels from at least 2 source swings inside the band.

Part A, book clusters (notes_FibDecks.md B2-B4; Visual Guide K2): for each example, the smallest tolerance whose band
holds 3 of the book's listed levels from 2+ sources. Two-level book clusters cannot meet the 3-level rule; listed.
Part B, one OHLC sample (BANKNIFTY spot 1m -> 15m, closed bars only): walk forward, run the engine at each cutoff,
form clusters at each tolerance from that cutoff's levels, and score every new cluster on the LATER bars only:
  HELD     a closed bar touches the band, and price then closes at least one band width back out on the near side
           before any close beyond the far edge;
  FALSE    a close beyond the far edge first (price went through the band);
  UNTESTED never touched before the data ends.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "skills" / "amw-a1-chart-analysis" / "scripts"))
sys.path.insert(0, str(HERE.parent))

from a1_replay import frames_for, load_1m, sessions_from  # noqa: E402
from ew_engine import run  # noqa: E402

# (name, reference-count anchors, [(level, source swing)], book zone, citation)
BOOK = [
    ("Cocoa wave C target", [1202, 949, 1109],
     [(876, "wave (1)"), (869, "(i)-(iii) of C"), (856, "wave A"), (824, "GS of (iv)")], "856-824", "FibDecks B2"),
    ("SBUX wave 5 end", [22.29, 28.5, 23, 39.88, 28.72],
     [(38.71, "(i)"), (39.59, "waves 1-3"), (40.34, "(i)-(iii)"), (40.86, "GS")], "39.6-40.9", "FibDecks B3"),
    ("EUR/USD iv end", [1.4033, 1.4139, 1.4760, 1.4528],
     [(1.4523, "iii"), (1.4541, "A of iv"), (1.4521, "(1)-(3) of C")], "1.4521-1.4541", "FibDecks B4"),
    ("EUR/USD v target", [1.4033, 1.4139, 1.4760, 1.4528],
     [(1.4977, "i-iii of (v)"), (1.4965, "(i)-(iii)"), (1.5023, "50/50"), (1.4878, "GS")], "1.4878-1.5023",
     "FibDecks B4"),
]
TWO_LEVEL = [("SBUX (iv) end", "35.63 / 36.22", "FibDecks B3"),
             ("Visual Guide K2 target zone", "17.53 / 17.78", "VG K1-K2"),
             ("FibDecks rally low", "3809.7 / 3811.2", "FibDecks A")]


def book_minimum(anchors, levels):
    span = max(anchors) - min(anchors)
    best = None
    for i in range(len(levels)):
        for j in range(i + 1, len(levels)):
            for k in range(j + 1, len(levels)):
                trio = [levels[i], levels[j], levels[k]]
                if len({s for _, s in trio}) < 2:
                    continue
                width = max(p for p, _ in trio) - min(p for p, _ in trio)
                if best is None or width < best[0]:
                    best = (width, trio)
    return best[0] / span, best[1], span


def clusters_at(levels, count, tol):
    from ew_engine import price_clusters
    from ew_types import Policy
    return price_clusters(levels, count, Policy(cluster_tolerance=tol))


def outcome(bars, start, low, high, approach):
    """approach +1: price above the band (support test); -1: below (resistance test)."""
    band = high - low
    touched = False
    for b in bars[start:]:
        if approach > 0:
            if b["close"] < low:
                return "FALSE"
            if b["low"] <= high:
                touched = True
            if touched and b["close"] >= high + band:
                return "HELD"
        else:
            if b["close"] > high:
                return "FALSE"
            if b["high"] >= low:
                touched = True
            if touched and b["close"] <= low - band:
                return "HELD"
    return "TOUCHED_OPEN" if touched else "UNTESTED"


def sample(path, tf, window, every, tolerances):
    rows = load_1m(path)
    sessions = sessions_from(rows)
    bars = frames_for(rows, sessions, [tf])[tf]
    seen = {t: {} for t in tolerances}
    for end in range(window, len(bars), every):
        part = bars[end - window:end]
        out = run(part)                                  # cluster_tolerance unset: levels only
        if not out.get("primary"):
            continue
        levels = out["levels"]
        last = part[-1]["close"]
        for tol in tolerances:
            for c in clusters_at(levels, out["primary"], tol):
                key = (round(c["low"], 1), round(c["high"], 1))
                if key in seen[tol] or c["low"] <= last <= c["high"]:
                    continue
                approach = 1 if last > c["high"] else -1
                seen[tol][key] = {"formed_t": last and part[-1]["t"], "low": c["low"], "high": c["high"],
                                  "members": c["members"], "result": outcome(bars, end, c["low"], c["high"], approach)}
    return bars, seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tf", default="15m")
    ap.add_argument("--window", type=int, default=300)
    ap.add_argument("--every", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    book = []
    for name, anchors, levels, zone, cite in BOOK:
        t, trio, span = book_minimum(anchors, levels)
        book.append({"example": name, "book_zone": zone, "source": cite, "reference_range": round(span, 4),
                     "closest_3": [p for p, _ in trio], "min_tolerance": round(t, 4),
                     "captured_3pct": t <= .03, "captured_5pct": t <= .05})
    smallest = max(b["min_tolerance"] for b in book)
    tolerances = [.03, .05, round(smallest + 5e-5, 4)]
    bars, seen = sample(a.data, a.tf, a.window, a.every, tolerances)
    table = []
    for tol in tolerances:
        res = [c["result"] for c in seen[tol].values()]
        table.append({"tolerance": tol, "book_captured": sum(b["min_tolerance"] <= tol for b in book),
                      "book_total": len(book), "clusters": len(res),
                      **{k: res.count(k) for k in ("HELD", "FALSE", "TOUCHED_OPEN", "UNTESTED")}})
    report = {"definition": __doc__.strip().splitlines()[2:4], "book": book, "two_level_book_clusters": TWO_LEVEL,
              "smallest_tolerance_all_book": smallest, "sample": {"data": Path(a.data).name, "timeframe": a.tf,
              "bars": len(bars), "window": a.window, "every": a.every}, "table": table,
              "clusters": {str(t): list(seen[t].values()) for t in tolerances}}
    (out / "cluster_calibration.json").write_text(json.dumps(report, indent=1, default=str))
    chart(book, table, out / "cluster_calibration.png")
    print(json.dumps({"book": book, "table": table, "smallest": smallest}, indent=1))


def chart(book, table, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (l, r) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=110)
    names = [b["example"] for b in book]
    vals = [b["min_tolerance"] * 100 for b in book]
    l.barh(names, vals, color="#2855dc")
    for x in (3, 5):
        l.axvline(x, color="#64748b", ls="--", lw=1)
        l.text(x, len(names) - .45, f"{x}%", color="#475569", ha="center", fontsize=9)
    for i, v in enumerate(vals):
        l.text(v + .15, i, f"{v:.2f}%", va="center", fontsize=9)
    l.set_xlabel("smallest tolerance that holds 3 book levels (% of reference range)")
    l.set_title("Book clusters (>= 3 levels)")
    l.invert_yaxis()
    labels = [f'{t["tolerance"] * 100:.2f}%' for t in table]
    bottom = [0] * len(table)
    for key, color in (("HELD", "#16a34a"), ("FALSE", "#dc2626"), ("TOUCHED_OPEN", "#f59e0b"), ("UNTESTED", "#94a3b8")):
        vals = [t[key] for t in table]
        r.bar(labels, vals, bottom=bottom, color=color, label=key.replace("_", " ").lower())
        bottom = [a + b for a, b in zip(bottom, vals)]
    for i, t in enumerate(table):
        r.text(i, bottom[i] + .3, f'{t["clusters"]} cluster(s)\nbook {t["book_captured"]}/{t["book_total"]}',
               ha="center", fontsize=9)
    r.set_ylim(0, max(bottom + [1]) * 1.3)
    r.set_title("BANKNIFTY 15m walk-forward: new clusters by outcome")
    r.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    main()
