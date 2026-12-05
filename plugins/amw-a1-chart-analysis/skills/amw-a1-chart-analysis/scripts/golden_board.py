"""Prompt 10/11 GT5: run the golden cases and write the scoreboard (Markdown + JSON), a side-by-side PNG per scored
case (book image | engine marking, matched labels green, missed red) and the Marathi report (tables only).

The output folder is given by the caller (the gate script writes to trade-data research/amw_a1/golden_scoreboard/);
nothing is written into this public repository.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import golden_cases as GC
import golden_extract as GX
import golden_score as GS
from ew_types import Policy


def run_case(case: dict, policy: Policy | None = None, base: Path | None = None, *, engine: bool = True) -> dict:
    """Extract one case's image and run the engine on the closed bars read from it. Returns
    {case, expected, extraction, report, score}. No expected file -> score None."""
    policy = policy or Policy()
    base = base or GC.golden_dir()
    expected = GC.load_expected(case["stem"], base)
    shape = case.get("class") == "D" or (expected or {}).get("case_type") == "shape"
    image = base / case["file"]
    if not image.is_file():
        extraction = {"status": GX.FAILED, "reasons": ["IMAGE: file missing"], "bars": [], "quality": {},
                      "image_size": [0, 0]}
    else:
        try:
            extraction = GX.extract(image, policy, shape=shape)
        except Exception as exc:                              # an unreadable print is an extraction failure
            extraction = {"status": GX.FAILED, "reasons": [f"ERROR: {type(exc).__name__}: {exc}"], "bars": [],
                          "quality": {}, "image_size": [0, 0]}
    report = None
    if engine and extraction["status"] == GX.OK:
        from ew_engine import run

        report = run(extraction["bars"], {"golden_exclude": case["stem"], "ew_policy": _policy_dict(policy)})
    score = GS.score_case(expected, extraction, report, policy) if expected else None
    return {"case": case, "expected": expected, "extraction": extraction, "report": report, "score": score,
            "shape": shape}


def _policy_dict(policy: Policy) -> dict:
    from dataclasses import fields

    default = Policy()
    return {f.name: getattr(policy, f.name) for f in fields(Policy) if getattr(policy, f.name) != getattr(default, f.name)}


def case_row(res: dict) -> dict:
    c, s, x = res["case"], res["score"] or {}, res["extraction"]
    kl = s.get("key_levels") or {}
    return {"stem": c["stem"], "book": c["book"], "figure": c["figure"], "class": c["class"],
            "selection": c.get("selection"), "group": c.get("group"),
            "pattern": (s.get("expected_patterns") or [None])[0], "extraction": x["status"],
            "extraction_reasons": x.get("reasons"), "kind": x.get("kind"), "scale": x.get("scale"),
            "bars": (x.get("quality") or {}).get("bars"), "gap_share": (x.get("quality") or {}).get("gap_share"),
            "form": s.get("form"), "reason": s.get("reason"), "label_pct": s.get("label_pct"),
            "label_pct_best": s.get("label_pct_best"), "label_order": s.get("label_order"),
            "key_levels": f'{kl["reproduced"]}/{kl["total"]}' if kl else None,
            "discards": [d["rule_ids"] for d in s.get("discards", [])],
            "engine_primary": s.get("engine_primary"), "engine_alternate": s.get("engine_alternate"),
            "deciding_level": ((s.get("deciding") or {}).get("deciding_level") or {}).get("price"),
            "unreviewed": (res["expected"] or {}).get("unreviewed"), "scored": res["score"] is not None}


def totals(rows: list[dict]) -> dict:
    scored = [r for r in rows if r["scored"]]

    def block(items):
        forms = Counter(r["form"] for r in items)
        ext = Counter(r["extraction"] for r in items)
        pcts = [r["label_pct"] for r in items if r["label_pct"] is not None]
        return {"cases": len(items), "extraction_ok": ext.get("OK", 0), "extraction_failed": ext.get(GX.FAILED, 0),
                "PRIMARY_MATCH": forms.get(GS.PRIMARY_MATCH, 0), "ALT_MATCH": forms.get(GS.ALT_MATCH, 0),
                "MISS": forms.get(GS.MISS, 0),
                "label_pct_mean": round(sum(pcts) / len(pcts), 1) if pcts else None}

    by = {"book": defaultdict(list), "class": defaultdict(list), "pattern": defaultdict(list)}
    for r in scored:
        by["book"][r["book"]].append(r)
        by["class"][r["class"]].append(r)
        by["pattern"][r["pattern"] or "-"].append(r)
    return {"overall": block(scored), **{k: {g: block(v) for g, v in sorted(d.items())} for k, d in by.items()},
            "reason": dict(Counter(r["reason"] for r in scored if r["reason"])),
            "not_scored": len(rows) - len(scored)}


def markdown(board: dict) -> str:
    t = board["totals"]
    o = t["overall"]
    lines = [f'# AMW A1 golden scoreboard - engine {board["version"]}', "",
             "| cases | extraction OK | EXTRACTION_FAILED | PRIMARY_MATCH | ALT_MATCH | MISS | label % (mean) |",
             "|---|---|---|---|---|---|---|",
             f'| {o["cases"]} | {o["extraction_ok"]} | {o["extraction_failed"]} | {o["PRIMARY_MATCH"]} | '
             f'{o["ALT_MATCH"]} | {o["MISS"]} | {o["label_pct_mean"]} |', ""]
    for key in ("book", "class", "pattern"):
        lines += [f"## By {key}", "", f"| {key} | cases | ext OK | ext failed | PRIMARY | ALT | MISS | label % |",
                  "|---|---|---|---|---|---|---|---|"]
        for g, b in t[key].items():
            lines.append(f'| {g} | {b["cases"]} | {b["extraction_ok"]} | {b["extraction_failed"]} | '
                         f'{b["PRIMARY_MATCH"]} | {b["ALT_MATCH"]} | {b["MISS"]} | {b["label_pct_mean"]} |')
        lines.append("")
    lines += ["## By reason", "", "| reason | cases |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(t["reason"].items())] + [""]
    lines += ["## Cases", "", "| case | book | fig | class | pattern | extraction | bars | form | reason | label % | "
              "key levels | engine primary / alt | discards | deciding level |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in board["cases"]:
        if not r["scored"]:
            continue
        lines.append(f'| {r["stem"]} | {r["book"]} | {r["figure"]} | {r["class"]} | {r["pattern"]} | '
                     f'{r["extraction"]} | {r["bars"]} | {r["form"]} | {r["reason"] or ""} | {r["label_pct"]} | '
                     f'{r["key_levels"] or ""} | {r["engine_primary"]} / {r["engine_alternate"]} | '
                     f'{";".join(",".join(d) for d in r["discards"])} | {r["deciding_level"] or ""} |')
    return "\n".join(lines) + "\n"


def marathi(board: dict, replay: dict | None = None) -> str:
    """Marathi report, tables only."""
    o = board["totals"]["overall"]
    rows = [f'# AMW A1 golden अहवाल - engine {board["version"]}', "",
            "| बाब | संख्या |", "|---|---|",
            f'| एकूण scored cases | {o["cases"]} |', f'| extraction यशस्वी | {o["extraction_ok"]} |',
            f'| EXTRACTION_FAILED | {o["extraction_failed"]} |', f'| PRIMARY_MATCH | {o["PRIMARY_MATCH"]} |',
            f'| ALT_MATCH | {o["ALT_MATCH"]} |', f'| MISS | {o["MISS"]} |',
            f'| सरासरी label जुळणी % | {o["label_pct_mean"]} |', "",
            "## कारणानुसार", "| कारण | cases |", "|---|---|"]
    rows += [f"| {k} | {v} |" for k, v in sorted(board["totals"]["reason"].items())]
    worst = sorted([r for r in board["cases"] if r["scored"]],
                   key=lambda r: ({"MISS": 0, "ALT_MATCH": 1, "PRIMARY_MATCH": 2}.get(r["form"], 0),
                                  r["label_pct"] if r["label_pct"] is not None else -1))[:10]
    rows += ["", "## सर्वात कमकुवत 10 cases", "| case | form | कारण | label % | PNG |", "|---|---|---|---|---|"]
    rows += [f'| {r["stem"]} | {r["form"]} | {r["reason"]} | {r["label_pct"]} | png/{r["stem"]}.png |' for r in worst]
    if replay:
        rows += ["", "## Replay (Gorman trade cases)", "| case | steps | match % | relabel जुळले | लवकर | उशिरा |",
                 "|---|---|---|---|---|---|"]
        for c in replay["cases"]:
            s = c["summary"]
            rows.append(f'| {c["case"]} | {s["steps"]} | {s["match_pct"]} | {s["relabels_agree"]}/{s["book_relabels"]} | '
                        f'{s["early"]} | {s["late"]} |')
    return "\n".join(rows) + "\n"


# ---- PNG ----------------------------------------------------------------------------------------------------------

def _y_of(extraction: dict, price: float) -> float | None:
    ax = extraction.get("axis") or {}
    box = extraction.get("box")
    if extraction.get("scale") == "normalised" and box:
        return box[3] - price * (box[3] - box[1])
    if ax.get("a") is None or price is None:
        return None
    if extraction.get("scale") == "log":
        return ax["a"] + ax["b"] * math.log(price) if price > 0 else None
    return ax["a"] + ax["b"] * price


def side_by_side(res: dict, path: Path) -> Path | None:
    """Book image | engine marking (extracted bars, engine primary labels in blue, the book's labels: matched green,
    missed red)."""
    from PIL import Image, ImageDraw

    c = res["case"]
    base = GC.golden_dir()
    if not base or not (base / c["file"]).is_file():
        return None
    book = GX.load(base / c["file"])
    w, h = book.size
    right = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(right)
    x = res["extraction"]
    for b in x.get("bars", []):
        yh, yl = _y_of(x, b["high"]), _y_of(x, b["low"])
        if yh is not None and yl is not None:
            d.line([(b["x"], yh), (b["x"], yl)], fill=(90, 90, 90))
    report, score = res["report"] or {}, res["score"] or {}
    for e in GS.count_labels(report.get("primary")):
        bar = next((b for b in x.get("bars", []) if b["t"] == e["t"]), None)
        y = _y_of(x, e["price"])
        if bar and y is not None:
            d.text((bar["x"] + 2, y - 12), e["label"], fill=(0, 60, 200))
    factor = score.get("unit_factor") or 1.0
    for lb, colour in [(m, (0, 150, 0)) for m in score.get("matched", [])] + \
                      [(m, (210, 0, 0)) for m in score.get("missed", [])]:
        if lb.get("x") is None:
            continue
        px = lb["x"] * w
        y = _y_of(x, lb["price"] * factor) if lb.get("price") is not None else h - 12
        if y is None:
            y = h - 12
        d.ellipse([px - 3, y - 3, px + 3, y + 3], outline=colour)
        d.text((px + 4, y + 2), lb["label"], fill=colour)
    d.text((4, 4), f'{score.get("form", x.get("status"))} {score.get("reason") or ""} '
                   f'labels {score.get("label_pct")}%', fill=(0, 0, 0))
    sheet = Image.new("RGB", (2 * w + 6, h), (200, 200, 200))
    sheet.paste(book, (0, 0))
    sheet.paste(right, (w + 6, 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return path


def build(results: list[dict], version: str) -> dict:
    rows = [case_row(r) for r in results]
    return {"version": version, "totals": totals(rows), "cases": rows}


def write(board: dict, out_dir: Path, results: list[dict] | None = None, replay: dict | None = None,
          pngs: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "scoreboard.json").write_text(json.dumps(board, indent=1, default=str), encoding="utf-8")
    (out_dir / "SCOREBOARD.md").write_text(markdown(board), encoding="utf-8")
    (out_dir / "REPORT_mr.md").write_text(marathi(board, replay), encoding="utf-8")
    written = 0
    for res in results or []:
        if pngs and res["score"] is not None and side_by_side(res, out_dir / "png" / f'{res["case"]["stem"]}.png'):
            written += 1
    return {"pngs": written}
