"""Prompt 10/11 RG: regression gate over the whole golden set (GT + RP), run locally with the private data.

    AMW_GOLDEN_DIR=<trade-data>/fixtures/ew_book_golden python scripts/golden_gate.py [--out DIR] [--baseline JSON]
        [--no-png] [--no-replay] [--limit N]

Writes to DIR (default: <trade-data>/research/amw_a1/golden_scoreboard/): scoreboard.json, SCOREBOARD.md,
REPORT_mr.md, png/<case>.png, replay.json, REPLAY.md, DELTA.md, and appends one row to HISTORY.md (engine version,
run date, totals). The baseline is the previous scoreboard.json in DIR unless --baseline is given.

Gate: the share of PRIMARY_MATCH + ALT_MATCH cases (overall and per pattern type with at least one baseline case)
may not drop by more than Policy.regression_tol; a drop prints BLOCK and exits with status 1 (the PR must explain it
as a general, book-backed change). Without the private data the script stops with status 2.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import golden_board as GB  # noqa: E402
import golden_cases as GC  # noqa: E402
import golden_replay as GR  # noqa: E402
from ew_types import Policy  # noqa: E402
from signals import STRATEGY_VERSION  # noqa: E402


def _share(block: dict) -> float | None:
    n = block.get("cases") or 0
    return None if not n else (block.get("PRIMARY_MATCH", 0) + block.get("ALT_MATCH", 0)) / n


def delta(new: dict, old: dict | None, policy: Policy) -> dict:
    """Overall and per-pattern change of the matched share; `blocked` lists every drop beyond Policy.regression_tol."""
    if not old:
        return {"baseline": None, "rows": [], "blocked": []}
    rows, blocked = [], []
    pairs = [("overall", new["totals"]["overall"], old["totals"]["overall"])]
    for pat, b in old["totals"].get("pattern", {}).items():
        pairs.append((f"pattern {pat}", new["totals"]["pattern"].get(pat, {"cases": 0}), b))
    for name, n, o in pairs:
        sn, so = _share(n), _share(o)
        if so is None:
            continue
        change = None if sn is None else round(sn - so, 4)
        rows.append({"item": name, "before": round(so, 4), "after": None if sn is None else round(sn, 4),
                     "change": change, "cases_before": o.get("cases"), "cases_after": n.get("cases")})
        if change is not None and change < -policy.regression_tol:
            blocked.append(name)
    return {"baseline": old.get("version"), "rows": rows, "blocked": blocked}


def delta_markdown(d: dict, policy: Policy) -> str:
    lines = [f'# Golden scoreboard delta (baseline {d["baseline"]}, tolerance {policy.regression_tol})', "",
             "| item | matched share before | after | change | cases before / after |", "|---|---|---|---|---|"]
    lines += [f'| {r["item"]} | {r["before"]} | {r["after"]} | {r["change"]} | {r["cases_before"]} / {r["cases_after"]} |'
              for r in d["rows"]]
    lines += ["", "BLOCK: " + ", ".join(d["blocked"]) if d["blocked"] else "PASS"]
    return "\n".join(lines) + "\n"


def history_row(board: dict, replay: dict | None, d: dict, run_date: str) -> str:
    o = board["totals"]["overall"]
    rt = (replay or {}).get("totals") or {}
    return (f'| {board["version"]} | {run_date} | {o["cases"]} | {o["extraction_ok"]} | {o["extraction_failed"]} | '
            f'{o["PRIMARY_MATCH"]} | {o["ALT_MATCH"]} | {o["MISS"]} | {o["label_pct_mean"]} | '
            f'{rt.get("match_pct")} | {rt.get("relabels_agree")}/{rt.get("book_relabels")} | '
            f'{"BLOCK " + ",".join(d["blocked"]) if d["blocked"] else "PASS" if d["baseline"] else "first run"} |')


HISTORY_HEAD = ("# AMW A1 golden-set history (regression gate RG)\n\n"
                "| engine version | run date | cases | extraction OK | failed | PRIMARY | ALT | MISS | label % | "
                "replay match % | relabels agree | gate |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")


def append_history(path: Path, row: str) -> None:
    text = path.read_text(encoding="utf-8") if path.is_file() else HISTORY_HEAD
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + row + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--baseline")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--no-replay", action="store_true")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    base = GC.golden_dir()
    if base is None:
        print("No golden data: set AMW_GOLDEN_DIR (fixtures/ew_book_golden) or AMW_TRADE_DATA.")
        return 2
    td = GC.trade_data_dir()
    out = Path(args.out) if args.out else (td / "research" / "amw_a1" / "golden_scoreboard")
    policy = Policy()
    cases = GC.load_cases(base)
    sel = GC.select(cases)
    run = [c for c in sel["scored"] + sel["shape"] if (base / "expected" / f'{c["stem"]}.yaml').is_file()]
    if args.limit:
        run = run[:args.limit]
    cache = {}

    def runner(case):
        if case["stem"] not in cache:
            t0 = time.time()
            cache[case["stem"]] = res = GB.run_case(case, policy, base)
            print(f'{case["stem"]} {res["extraction"]["status"]} {(res["score"] or {}).get("form", "-")} '
                  f'{time.time() - t0:.1f}s', file=sys.stderr, flush=True)
        return cache[case["stem"]]

    results = [runner(c) for c in run]
    board = GB.build(results, STRATEGY_VERSION)
    board["selection"] = {k: len(v) for k, v in sel.items()}
    board["expected_files"] = len(run)
    replay = None
    if not args.no_replay:
        seqs = GC.trade_sequences(cases)
        replay = GR.replay_all(seqs, policy, runner=runner)
    baseline = None
    bpath = Path(args.baseline) if args.baseline else out / "scoreboard.json"
    if bpath.is_file():
        baseline = json.loads(bpath.read_text(encoding="utf-8"))
    d = delta(board, baseline, policy)
    written = GB.write(board, out, results, replay, pngs=not args.no_png)
    if replay is not None:
        (out / "replay.json").write_text(json.dumps(replay, indent=1, default=str), encoding="utf-8")
        (out / "REPLAY.md").write_text(GR.markdown(replay), encoding="utf-8")
    (out / "DELTA.md").write_text(delta_markdown(d, policy), encoding="utf-8")
    (out / "cp1_part_b.json").write_text(json.dumps(part_b(board, replay), indent=1, default=str), encoding="utf-8")
    (out / "SELECTION.md").write_text(_selection_md(sel), encoding="utf-8")
    append_history(out / "HISTORY.md", history_row(board, replay, d, datetime.date.today().isoformat()))
    o = board["totals"]["overall"]
    print(json.dumps({"overall": o, "replay": (replay or {}).get("totals"), "pngs": written["pngs"],
                      "gate": d["blocked"] or "PASS", "out": str(out)}, default=str))
    return 1 if d["blocked"] else 0


def part_b(board: dict, replay: dict | None) -> list[dict]:
    """CP1 (b): every ALTERNATE / DEGREE / ENGINE non-match of GT4 and every replay step whose engine form differs from
    the book's, as pair candidates {source, case, form_a (book), form_b (engine), reason, deciding_level}. The deciding
    features and the confirmed form are added by the reviewer from the book notes (never guessed here)."""
    out = []
    for r in board["cases"]:
        if r["scored"] and r["reason"] in ("ALTERNATE", "DEGREE", "ENGINE") and r["engine_primary"]:
            out.append({"source": "GT4", "case": r["stem"], "form_a": r["pattern"], "form_b": r["engine_primary"],
                        "engine_alternate": r["engine_alternate"], "reason": r["reason"],
                        "deciding_level": r["deciding_level"]})
    for c in (replay or {}).get("cases", []):
        for st in c["steps"]:
            if st["match"] is False:
                out.append({"source": "RP", "case": f'{c["case"]} / {st["figure"]}', "form_a": st["book"],
                            "form_b": st["engine"], "reason": "ENGINE",
                            "deciding_level": (st["deciding_level"] or {}).get("price")})
    return out


def _selection_md(sel: dict) -> str:
    lines = ["# GT1 case selection", "", "| selection | cases |", "|---|---|"]
    lines += [f"| {k} | {len(v)} |" for k, v in sel.items()] + [""]
    for k, v in sel.items():
        lines += [f"## {k}", "", ", ".join(f'{c["book"]} {c["figure"]}' for c in v), ""]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
