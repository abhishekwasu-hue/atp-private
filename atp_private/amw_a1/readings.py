"""Owner G0 round 1: the child's chart readings (ew_chart_reading, one per timeframe) -> ATP's optional
`EngineResult.chart_readings` (contract.ChartReading / CountLabel / KeyPoint). Only a mapping: every label, price and
status is the plugin's own; nothing is added. A reading the contract refuses is left out (the others stay)."""
from datetime import UTC, datetime

TREND = ("up", "down")


def _at(t):
    return datetime.fromtimestamp(int(t), UTC)


def _num(x):
    return None if x is None else float(x)


def _beside(contract, label):
    """REV-DRAW: the label's `beside` (a degree-1 label written beside the degree-0 label on its bar - the self-review's
    R9 fix), when ATP's contract carries the field (ATP PR REV-DRAW); an older ATP gets the label as before."""
    fields = getattr(contract.CountLabel, "__dataclass_fields__", {})
    text = label.get("beside")
    return {"beside": str(text)} if "beside" in fields and isinstance(text, str) and text.strip() else {}


LABEL_KINDS = ("inner", "provisional")


def _kind(contract, label):
    """AMW-MAP: the label's layer ("inner": a completed leg's own sub-count; "provisional": counted after a last wave
    that may be complete or extending), when ATP's contract carries the field; else the label is not passed at all
    (an older ATP would draw it as part of the count)."""
    fields = getattr(contract.CountLabel, "__dataclass_fields__", {})
    kind = label.get("kind")
    if kind is None:
        return {}
    return {"kind": kind} if "kind" in fields and kind in LABEL_KINDS else None


def classic_extra(r, contract, fields):
    """AMW-MAP: support / resistance levels, trend lines and the trade map (an ATP contract with the fields only). A
    piece the contract refuses is left out; the reading stays."""
    extra = {}
    sr_fields = getattr(getattr(contract, "SRLevel", None), "__dataclass_fields__", {})
    cap = int(getattr(contract, "MAX_SR_NOTE_CHARS", 40))

    def sr_note(x):                                   # AMW-CHECK C24: the note where the contract has the field
        note = _sr_note(x.get("note"), cap) if "note" in sr_fields else None
        return {"note": note} if note else {}
    pieces = (("sr_levels", "SRLevel", lambda x: contract.SRLevel(kind=str(x["kind"]), price=float(x["price"]),
                                                                  touches=int(x["touches"]), **sr_note(x))),
              ("trend_lines", "TrendLine", lambda x: contract.TrendLine(
                  kind=str(x["kind"]), at1=_at(x["t1"]), price1=float(x["p1"]), at2=_at(x["t2"]), price2=float(x["p2"]),
                  touches=int(x["touches"]), valid=bool(x["valid"]))),
              ("trade_map", "TradeStep", lambda x: contract.TradeStep(step=str(x["step"]), ok=x.get("ok"),
                                                                      text=str(x["text"]))))
    for key, cls, make in pieces:
        if key not in fields or not hasattr(contract, cls) or not r.get(key):
            continue
        try:
            extra[key] = tuple(make(x) for x in r[key])
        except (ValueError, TypeError, KeyError):
            continue
    return extra


def _sr_note(note, cap):
    """AMW-CHECK C24: the level's note cut to the contract's size by whole parts ("was support; with the area")."""
    if not isinstance(note, str) or not note.strip():
        return None
    parts = [x.strip() for x in note.split(";") if x.strip()]
    while parts and len("; ".join(parts)) > cap:
        parts.pop()
    return "; ".join(parts) or None


def check_extra(r, contract, fields):
    """AMW-CHECK: the checklist C1-C28, plan B and the S/R notes (an ATP contract with the fields only). A piece the
    contract refuses is left out; the reading stays."""
    extra = {}
    if "checklist" in fields and hasattr(contract, "ChecklistItem") and r.get("checklist"):
        cap = int(getattr(contract, "MAX_CHECK_TEXT_CHARS", 160))
        most = int(getattr(contract, "MAX_CHECKLIST_ITEMS", 28))
        try:
            seen, items = set(), []
            for x in r["checklist"]:
                if x["id"] in seen:
                    continue
                seen.add(x["id"])
                text = str(x["text"])
                text = text if len(text) <= cap else text[:cap - 3].rstrip() + "..."
                items.append(contract.ChecklistItem(id=str(x["id"]), state=str(x["state"]), text=text))
            extra["checklist"] = tuple(items[:most])
        except (ValueError, TypeError, KeyError):
            pass
    pb = r.get("plan_b")
    if "plan_b" in fields and hasattr(contract, "PlanB") and isinstance(pb, dict):
        try:
            extra["plan_b"] = contract.PlanB(
                setup=str(pb["setup"]), side=str(pb["side"]), state=str(pb["state"]), trigger=_num(pb.get("trigger")),
                invalidation=_num(pb.get("invalidation")),
                projections=tuple(float(x) for x in pb.get("projections") or [])[
                    :int(getattr(contract, "MAX_PLAN_B_PROJECTIONS", 3))],
                missing=tuple(str(x) for x in pb.get("missing") or []))
        except (ValueError, TypeError, KeyError):
            pass
    return extra


def to_readings(readings, contract, to_atp):
    out = []
    for tf, r in sorted((readings or {}).items()):
        if tf not in to_atp or not isinstance(r, dict):
            continue
        wave = r.get("wave") or {}
        larger = r.get("larger") or {}
        alt = r.get("alternate") or {}
        ctx = r.get("context") or {}
        # owner G0 round 2b fix 5: why no next level - passed only to an ATP contract that has the field
        fields = getattr(contract.ChartReading, "__dataclass_fields__", {})
        extra = ({"next_note": r.get("next_note")} if r.get("next_note") in ("passed", "none")
                 and "next_note" in fields else {})
        area = r.get("area") or {}
        if area.get("side") in ("demand", "supply") and "area_side" in fields:    # fix 4: the action area
            extra.update(area_side=area["side"], area_low=_num(area.get("low")), area_high=_num(area.get("high")))
        # owner G0 round 4 fix 2: the unresolved largest structure, its legs named (an ATP contract with the fields only)
        unres = r.get("unresolved") or {}
        if unres.get("pattern") and "unresolved_pattern" in fields:
            extra.update(unresolved_pattern=str(unres["pattern"]), unresolved_direction=unres.get("direction"),
                         unresolved_legs=tuple(str(x) for x in (unres.get("legs") or [])[:5]))
        # owner G0 round 5 fixes 1-2: the count's own invalidation (Details) and the move counted from the correction's end
        if r.get("count_invalidation") is not None and "count_invalidation" in fields:
            extra["count_invalidation"] = _num(r.get("count_invalidation"))
        move = r.get("new_move") or {}
        if move.get("wave") and "move_wave" in fields:
            extra.update(move_direction=move.get("direction"), move_wave=str(move["wave"])[:12],
                         move_pattern=move.get("pattern"), move_timeframe=to_atp.get(move.get("timeframe")),
                         move_legs=tuple(str(x)[:60] for x in (move.get("legs") or [])[:5]))
        # owner G0 round 6 fix 2: the new move's pivots on this chart (current degree), where ATP draws them
        if r.get("move_points") and "move_points" in fields:
            extra["move_points"] = tuple(contract.CountLabel(at=_at(x["t"]), price=float(x["price"]), label=str(x["label"]),
                                                             degree=1) for x in r["move_points"][:6])
        # AMW-SELFREVIEW: the engine's own review line, cut to the contract's size (an ATP contract with the field only)
        note = r.get("note")
        if isinstance(note, str) and note.startswith("Review: ") and "review_note" in fields:
            cap = int(getattr(contract, "MAX_REVIEW_NOTE_CHARS", 160))
            extra["review_note"] = note if len(note) <= cap else note[:cap - 3].rstrip() + "..."
        # ENG-COUNT: the drawn count's rule check line, cut to the contract's size (an ATP contract with the field only)
        cnote = r.get("count_note")
        if isinstance(cnote, str) and cnote.startswith("Count: ") and "count_note" in fields:
            cap = int(getattr(contract, "MAX_COUNT_NOTE_CHARS", 280))
            extra["count_note"] = cnote if len(cnote) <= cap else cnote[:cap - 3].rstrip() + "..."
        extra.update(classic_extra(r, contract, fields))
        extra.update(check_extra(r, contract, fields))
        known = set(getattr(contract, "READING_REASONS", ()) or (str(x) for x in r.get("reasons") or ()))
        trends = getattr(contract, "READING_TRENDS", TREND)          # round 4 fix 1: "range" where ATP knows it
        try:
            out.append(contract.ChartReading(
                timeframe=to_atp[tf], status=str(r.get("status") or "NONE"),
                trend=r.get("trend") if r.get("trend") in trends else None,
                larger_pattern=larger.get("pattern"), larger_direction=larger.get("direction"),
                larger_timeframe=to_atp[tf] if larger.get("pattern") else None,
                wave_label=wave.get("label"), wave_state=wave.get("state"), wave_pattern=wave.get("pattern"),
                b_pct=_num(wave.get("b_pct")),
                labels=tuple(contract.CountLabel(at=_at(x["t"]), price=float(x["price"]), label=str(x["label"]),
                                                 degree=int(x["degree"]), **_beside(contract, x), **_kind(contract, x))
                             for x in r.get("labels") or [] if _kind(contract, x) is not None),
                invalidation=_num(r.get("invalidation")),
                next_levels=tuple(float(x) for x in (r.get("next") or [])[:2]),
                deciding_level=_num(r.get("deciding_level")),
                alternate_pattern=alt.get("pattern"), alternate_b_pct=_num(alt.get("b_pct")),
                reasons=tuple(str(x) for x in r.get("reasons") or () if str(x) in known),
                key_highs=tuple(contract.KeyPoint(at=_at(x["t"]), price=float(x["price"])) for x in r.get("key_highs") or []),
                key_lows=tuple(contract.KeyPoint(at=_at(x["t"]), price=float(x["price"])) for x in r.get("key_lows") or []),
                context_timeframe=to_atp.get(ctx.get("timeframe")) if ctx.get("timeframe") else None,
                context_pattern=ctx.get("pattern"), context_leg=ctx.get("leg"), pending=r.get("pending"), **extra))
        except (ValueError, TypeError, KeyError):
            continue
    return tuple(out)
