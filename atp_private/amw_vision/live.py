"""Vision live: the plan's own numbers for ATP's watcher (code, no analysis). Pure: reads the model's FULL / REVISE answer
as given and returns its areas and levels; missing or non-numeric fields are left out, never estimated."""
from __future__ import annotations

import math


def _f(v) -> float | None:
    """A finite float from a number, a numeric string, or a {"price": ...} object; else None."""
    if isinstance(v, dict):
        v = v.get("price")
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        v = v.replace(",", "").strip()
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def plan_levels(obj) -> dict:
    """{"areas": [{"plan", "side", "low", "high"}], "invalidation": q.plan_invalidation.price | None,
    "deciding": q.deciding.price | None, "projections": [{"plan", "price"}] (the FIRST projection of each plan),
    "plan_inval": [{"plan", "price"}], "levels": sorted unique floats of all of the above, "trigger": trigger_of(obj),
    "scenarios": scenarios_of(plans) (order AMW-SCN: A, B, C), "active": the scenario id live at the read | None}."""
    q = obj.get("q") if isinstance(obj, dict) else None
    q = q if isinstance(q, dict) else {}
    plans = q.get("plans") if isinstance(q.get("plans"), list) else []
    areas, projections, plan_inval = [], [], []
    for i, p in enumerate(plans):
        if not isinstance(p, dict):
            continue
        a = p.get("area") if isinstance(p.get("area"), dict) else {}
        lo, hi = _f(a.get("low")), _f(a.get("high"))
        if lo is not None and hi is not None:
            areas.append({"plan": i, "side": str(p.get("side") or ""), "low": min(lo, hi), "high": max(lo, hi)})
        projs = p.get("projections")
        first = _f(projs[0]) if isinstance(projs, list) and projs else None
        if first is not None:
            projections.append({"plan": i, "price": first})
        inv = _f(p.get("invalidation"))
        if inv is not None:
            plan_inval.append({"plan": i, "price": inv})
    invalidation, deciding = _f(q.get("plan_invalidation")), _f(q.get("deciding"))
    levels = [x for a in areas for x in (a["low"], a["high"])] + [x["price"] for x in projections + plan_inval]
    levels += [x for x in (invalidation, deciding) if x is not None]
    scenarios = scenarios_of(plans)
    return {"areas": areas, "invalidation": invalidation, "deciding": deciding, "projections": projections,
            "plan_inval": plan_inval, "levels": sorted(set(levels)), "trigger": trigger_of(obj),
            "scenarios": scenarios, "active": active_of(scenarios)}


SCENARIO_IDS = ("A", "B", "C")
WHEN = ("now", "close_below", "close_above", "open_below", "open_above")
TFS = ("5m", "15m", "1h", "1d")
DEFAULT_TF = "15m"                                   # contract section 3: a scenario's activation tf defaults to 15m


def _side(v) -> str | None:
    s = str(v or "").lower()
    return "buy" if s.startswith(("buy", "long", "bull", "up")) else \
        "sell" if s.startswith(("sell", "short", "bear", "down")) else None


def _text(v) -> str | None:
    if v in (None, "", [], {}):
        return None
    if isinstance(v, dict):
        return "; ".join(f"{k} {x}" for k, x in v.items() if x not in (None, "", [])) or None
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v if x not in (None, "")) or None
    return str(v).strip() or None


def _activation(v) -> dict | None:
    """The contract shape {"when", "price", "tf"}; a malformed activation is None (never auto-activated)."""
    if not isinstance(v, dict) or v.get("when") not in WHEN:
        return None
    price = _f(v.get("price"))
    if v["when"] != "now" and price is None:
        return None
    tf = v.get("tf") if v.get("tf") in TFS else DEFAULT_TF
    return {"when": v["when"], "price": None if v["when"] == "now" else price, "tf": tf}


def scenario_plans(plans: list) -> list[tuple[str, dict, bool]]:
    """(id, plan, legacy) per scenario, in the order A, B, C (at most 3). A plan without `scenario` (legacy) takes the next
    free id in order; the first plan naming an id wins when two name the same one."""
    rows: list[tuple[str, dict, bool]] = []
    taken: set[str] = set()
    for p in plans if isinstance(plans, list) else []:
        if not isinstance(p, dict):
            continue
        sid = p.get("scenario")
        if sid in SCENARIO_IDS:
            if sid not in taken:
                rows.append((sid, p, False))
                taken.add(sid)
        else:
            rows.append(("", p, True))
    out = []
    for sid, p, legacy in rows:
        if legacy:
            sid = next((x for x in SCENARIO_IDS if x not in taken), "")
            if not sid:
                continue
            taken.add(sid)
        out.append((sid, p, legacy))
    return sorted(out, key=lambda r: SCENARIO_IDS.index(r[0]))


def scenarios_of(plans: list) -> list[dict]:
    """Order AMW-SCN (contract section 2): the plans as the scenario set, A, B, C (at most 3). Back-compat: the first plan
    of an older answer (no `scenario`) is A, active now; a later one is B / C with no activation (never auto-activated)."""
    return [_scenario(sid, p, legacy) for sid, p, legacy in scenario_plans(plans)]


def _scenario(sid: str, p: dict, legacy: bool) -> dict:
    row: dict = {"id": sid, "side": None, "low": None, "high": None, "sl": None, "t1": None, "t2": None, "trigger": None,
                 "activation": None, "members": None, "none": None}
    if p.get("none") is not None:
        row["none"] = _text(p["none"]) or "none"
        return row
    a = p.get("area") if isinstance(p.get("area"), dict) else {}
    lo, hi = _f(a.get("low")), _f(a.get("high"))
    if lo is not None and hi is not None:
        row["low"], row["high"] = min(lo, hi), max(lo, hi)
    row["side"] = _side(p.get("side") or a.get("side"))
    row["sl"] = next((x for x in (_f(p.get(k)) for k in ("stop", "sl", "stop_loss")) if x is not None),
                     _f(p.get("invalidation")))
    projs = [x for x in (_f(v) for v in p.get("projections") or []) if x is not None] \
        if isinstance(p.get("projections"), list) else []
    row["t1"], row["t2"] = (projs + [None, None])[:2]
    row["trigger"] = _text(p.get("trigger"))
    if "activation" in p:
        row["activation"] = _activation(p.get("activation"))
    elif legacy and sid == "A":
        row["activation"] = {"when": "now", "price": None, "tf": DEFAULT_TF}
    row["members"] = _text(a.get("members")) or _text(a.get("basis"))
    return row


def active_of(scenarios: list[dict]) -> str | None:
    """The first scenario active now (activation "now"), else the first with an area, else None."""
    now = next((s["id"] for s in scenarios if (s.get("activation") or {}).get("when") == "now" and not s.get("none")), None)
    if now:
        return now
    return next((s["id"] for s in scenarios if s.get("low") is not None and not s.get("none")), None)


def trigger_of(obj) -> dict | None:
    """Owner 10 Dec ("Ho", prompt v2.6): the WAIT's own trigger, decision.trigger_level = {"price", "close": "above" |
    "below"} - the closed 5m bar the read waits for; None when the answer is not a WAIT or gives no usable level."""
    d = obj.get("decision") if isinstance(obj, dict) else None
    if not isinstance(d, dict) or d.get("action") != "WAIT":
        return None
    t = d.get("trigger_level")
    if not isinstance(t, dict):
        return None
    price, close = _f(t.get("price")), str(t.get("close") or "").strip().lower()
    if price is None or close not in ("above", "below"):
        return None
    return {"price": price, "close": close}


LAYER_KEYS = {"labels": ("bar", "at", "text", "degree", "price"),
              "lines": ("from_bar", "from_at", "to_bar", "to_at", "p0", "p1", "kind", "text", "extend_to_bar",
                        "value_at_last_bar", "close_beyond_means", "family", "touches", "valid"),   # v2.9 (8f)
              "zones": ("side", "kind", "proximal", "distal", "low", "high", "from_bar", "role", "text"),
              "levels": ("kind", "price", "text", "touches")}


def layer_of(shown: dict, elements: dict) -> dict:
    """The read's drawing for ATP's chart layer (display only): per timeframe the bar start times with high / low of the
    OHLC table the read used ("bars": [[iso, high, low], ...], bar n = row n) and the elements drawn on the Telegram chart
    (after the relevance range), with only the fields a chart needs. Nothing is computed beyond what was drawn."""
    out: dict = {}
    for tf, frame in shown.items():
        el = elements.get(tf) or {}
        item: dict = {"bars": [[b["t"].isoformat(), b["high"], b["low"]] for b in frame.bars]}
        for key, fields in LAYER_KEYS.items():
            item[key] = [{k: x[k] for k in fields if k in x} for x in el.get(key) or [] if isinstance(x, dict)]
        eo = _f(el.get("expected_open"))
        item["expected_open"] = eo
        out[tf] = item
    return out


FULL_NEEDED = "full read needed"


def full_needed(obj) -> str | None:
    """Addendum 7: a LOCAL (or CHECK) answer that asks for a FULL read: the first decision / status text holding "FULL read
    needed" (any case), else None."""
    if not isinstance(obj, dict):
        return None
    d = obj.get("decision") if isinstance(obj.get("decision"), dict) else {}
    for v in (*d.values(), obj.get("status"), obj.get("cannot_read")):
        if isinstance(v, str) and FULL_NEEDED in v.lower():
            return v.strip()
    return None
