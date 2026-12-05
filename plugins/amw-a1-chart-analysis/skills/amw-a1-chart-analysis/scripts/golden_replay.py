"""Prompt 10/11 RP: real-time replay of the Gorman trade cases.

Each trade case (an INDEX.md section-B heading) is a time sequence of figures. The engine reads every figure
separately: only the closed bars printed on that figure (projected paths are masked by the extraction, golden_extract),
so a step never sees a later bar. Per step: does the engine count match the book count (when the step has an expected
file); does the engine relabel at the same step as the book and in the same direction; were the engine's invalidation
levels crossed before the book's relabel step; the deciding level (CP2) shown at the step. Replay score: match %,
relabel-step agreement, early / late relabels. `reproduced` = running a step again gives the same decision (the replay
reproduces earlier decisions).
"""
from __future__ import annotations

import golden_board as GB
import golden_score as GS
from ew_types import Policy


def _family(name):
    from ew_engine import base_pattern

    return base_pattern(name) if name else None


def book_signature(expected: dict | None):
    """(first pattern key, main-group label bases) of a step's expected file; None when the step has none."""
    if not expected:
        return None
    grp = [lb for lb in expected["labels"] if lb["degree"] == GS.main_group(expected)]
    key = next((p["key"] for p in expected["patterns"] if p["key"]), None)
    return key, tuple(lb["base"] for lb in grp)


def _decision(report: dict | None):
    p = (report or {}).get("primary")
    return None if not p else (p.get("pattern"), tuple(round(float(a[1]), 6) for a in p.get("anchors", [])))


def _crossed(level: dict | None, direction: int, bars: list[dict]) -> bool:
    """A closed bar beyond an invalidation level (against the count's direction)."""
    if not level or level.get("price") is None or not direction:
        return False
    price = float(level["price"])
    return any((b["close"] - price) * direction < 0 for b in bars)


def replay_sequence(seq: dict, policy: Policy | None = None, runner=None, *, check_reproduce: bool = True) -> dict:
    """seq = {"case": name, "steps": [case dicts]}. `runner(case)` -> golden_board.run_case result (injectable)."""
    policy = policy or Policy()
    runner = runner or (lambda c: GB.run_case(c, policy))
    steps, prev = [], None
    for i, case in enumerate(seq["steps"]):
        res = runner(case)
        report = res["report"]
        primary = (report or {}).get("primary")
        fam = _family(primary.get("pattern")) if primary else None
        book = book_signature(res["expected"])
        row = {"step": i, "figure": case["figure"], "stem": case["stem"], "extraction": res["extraction"]["status"],
               "engine": primary and primary.get("pattern"), "engine_family": fam,
               "book": book and book[0], "book_labels": book and "-".join(book[1]),
               "match": None if book is None or fam is None else fam == book[0],
               "deciding_level": ((report or {}).get("deciding") or {}).get("deciding_level"),
               "deciding_feature": ((report or {}).get("deciding") or {}).get("feature"),
               "invalidation": (primary or {}).get("invalidation", {}) and (primary or {}).get("invalidation", {}).get("price"),
               "direction": (primary or {}).get("direction"), "prev_invalidation_crossed": None}
        if prev and prev.get("invalidation_level") is not None:
            row["prev_invalidation_crossed"] = _crossed(prev["invalidation_level"], prev["direction"] or 0,
                                                        res["extraction"].get("bars", []))
        if check_reproduce and report is not None:
            row["reproduced"] = _decision(runner(case)["report"]) == _decision(report)
        steps.append(row)
        prev = {"invalidation_level": (primary or {}).get("invalidation"), "direction": (primary or {}).get("direction")}
    return {"case": seq["case"], "steps": steps, "summary": summarise(steps)}


def relabel_steps(steps: list[dict], key: str, sig_key: str | None = None) -> list[dict]:
    """Steps where a signature changes from the previous step that has one: [{step, from, to}]. With `sig_key` (the
    book's labels) a step that only adds labels to the same form (the old labels are a prefix) is not a relabel."""
    out, last = [], None
    for s in steps:
        sig = (s.get(key), s.get(sig_key)) if sig_key else s.get(key)
        if s.get(key) is None:
            continue
        extended = bool(sig_key and last is not None and s.get(key) == last[0]
                        and str(s.get(sig_key) or "").startswith(str(last[1][1] or "")))
        if last is not None and sig != last[1] and not extended:
            out.append({"step": s["step"], "from": last[0], "to": s.get(key)})
        last = (s.get(key), sig)
    return out


def summarise(steps: list[dict]) -> dict:
    scored = [s for s in steps if s["match"] is not None]
    book = relabel_steps(steps, "book", "book_labels")
    engine = relabel_steps(steps, "engine_family")
    agree = early = late = 0
    detail = []
    for k, b in enumerate(book):
        lo = book[k - 1]["step"] if k else -1
        hits = [e for e in engine if lo < e["step"] and e["to"] == b["to"]]
        before = [e for e in hits if e["step"] <= b["step"]]
        after = [e for e in hits if e["step"] > b["step"]]
        crossed = any(s.get("prev_invalidation_crossed") for s in steps if lo < s["step"] < b["step"])
        if before and before[-1]["step"] == b["step"]:
            verdict = "SAME_STEP"
            agree += 1
        elif before:
            verdict = "EARLY"
            early += 1
            agree += 1
        elif after:
            verdict = "LATE"
            late += 1
        else:
            verdict = "MISSING"
        detail.append({**b, "engine": verdict, "invalidation_crossed_before": crossed})
    return {"steps": len(steps), "scored_steps": len(scored),
            "match_pct": round(100.0 * sum(s["match"] for s in scored) / len(scored), 1) if scored else None,
            "book_relabels": len(book), "engine_relabels": len(engine), "relabels_agree": agree,
            "early": early, "late": late, "relabels": detail,
            "deciding_shown": sum(1 for s in steps if s["deciding_level"]),
            "reproduced": all(s.get("reproduced", True) for s in steps)}


def replay_all(sequences: list[dict], policy: Policy | None = None, runner=None) -> dict:
    cases = [replay_sequence(seq, policy, runner) for seq in sequences]
    scored = [c for c in cases if c["summary"]["scored_steps"]]
    tot = sum(c["summary"]["scored_steps"] for c in scored)
    hit = sum(round(c["summary"]["match_pct"] * c["summary"]["scored_steps"] / 100) for c in scored)
    return {"cases": cases, "totals": {
        "sequences": len(cases), "steps": sum(c["summary"]["steps"] for c in cases), "scored_steps": tot,
        "match_pct": round(100.0 * hit / tot, 1) if tot else None,
        "book_relabels": sum(c["summary"]["book_relabels"] for c in cases),
        "relabels_agree": sum(c["summary"]["relabels_agree"] for c in cases),
        "early": sum(c["summary"]["early"] for c in cases), "late": sum(c["summary"]["late"] for c in cases),
        "reproduced": all(c["summary"]["reproduced"] for c in cases)}}


def markdown(replay: dict) -> str:
    t = replay["totals"]
    lines = ["# AMW A1 replay of the Gorman trade cases", "",
             "| sequences | steps | scored steps | match % | book relabels | agree | early | late | reproduced |",
             "|---|---|---|---|---|---|---|---|---|",
             f'| {t["sequences"]} | {t["steps"]} | {t["scored_steps"]} | {t["match_pct"]} | {t["book_relabels"]} | '
             f'{t["relabels_agree"]} | {t["early"]} | {t["late"]} | {t["reproduced"]} |', ""]
    for c in replay["cases"]:
        lines += [f'## {c["case"]}', "", "| step | figure | extraction | book | book labels | engine | match | "
                  "deciding level | prev invalidation crossed |", "|---|---|---|---|---|---|---|---|---|"]
        for s in c["steps"]:
            d = s["deciding_level"] or {}
            lines.append(f'| {s["step"]} | {s["figure"]} | {s["extraction"]} | {s["book"] or ""} | '
                         f'{s["book_labels"] or ""} | {s["engine"] or ""} | {"" if s["match"] is None else s["match"]} | '
                         f'{d.get("price", "")} {d.get("break", "")} | {"" if s["prev_invalidation_crossed"] is None else s["prev_invalidation_crossed"]} |')
        for r in c["summary"]["relabels"]:
            lines.append(f'\nBook relabel at step {r["step"]}: {r["from"]} -> {r["to"]}; engine {r["engine"]}; '
                         f'invalidation crossed before: {r["invalidation_crossed_before"]}')
        lines.append("")
    return "\n".join(lines) + "\n"
