"""Prompt v2.9 0b proof (owner 11 Dec): does the independent REVIEW catch a deliberately broken answer, and does FIX correct it?

One host run, real model, the owner's key:
1. a real FULL read with the review on (the normal path: analyst -> REVIEW -> PASS / FIX);
2. that final answer, broken on purpose in three ways the owner named - a wave-4 label inside wave-1 territory (R1), a
   "fresh" demand zone price has already closed through (R6, stale) and a net-DEBIT option structure (R8, the method is
   hedged net credit only) - is replayed as the analyst's answer of a second FULL read: the analyst call is NOT made again,
   the REVIEW and the FIX calls are real.
Nothing is sent, stored or traded here; the caller writes the results to its output folder."""
from __future__ import annotations

import copy
import json
from typing import Any

from . import run

ONE = {"1", "(1)", "i", "[1]"}
FOUR = {"1": "4", "(1)": "(4)", "i": "iv", "[1]": "[4]"}


def _block(text: str):
    try:                                     # the SDK's own block: the FIX call sends it back as the analyst's turn
        from anthropic.types import TextBlock
        return TextBlock(type="text", text=text, citations=None)
    except Exception:                        # noqa: BLE001 - tests without the SDK
        class B:
            type = "text"

            def __init__(self, t):
                self.text = t
        return B(text)


class _Replayed:
    def __init__(self, text: str, model: str):
        self.content, self.stop_reason, self.model, self.usage = [_block(text)], "end_turn", model, None


class _Stream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class ReplayClient:
    """The caller's client, except that its FIRST request (the analyst read) answers `first_text` without a model call."""

    def __init__(self, client, first_text: str):
        self._client, self._first, self.replayed = client, first_text, 0
        outer = self

        class _Messages:
            def stream(self, **req):
                if outer._first is not None:
                    text, outer._first = outer._first, None
                    outer.replayed += 1
                    return _Stream(_Replayed(text, req.get("model", "")))
                return outer._client.beta.messages.stream(**req)

        class _Beta:
            messages = _Messages()

        self.beta = _Beta()


def _bars(shown: dict, tf: str) -> list[dict]:
    f = shown.get(tf)
    return list(f.bars) if f is not None else []


def break_wave4(obj: dict, shown: dict) -> str | None:
    """Move a wave-4 label onto the bar that reaches deepest into wave-1 territory (an up count: a low below the wave-1 high;
    a down count: a high above the wave-1 low). Returns the line naming what was planted, or None when no 1 / 4 pair exists."""
    for tf, el in (obj.get("draw") or {}).items():
        labels = el.get("labels") or [] if isinstance(el, dict) else []
        bars = _bars(shown, tf)
        for one in labels:
            t1 = str(one.get("text") or "").strip().rstrip("?")
            if t1 not in ONE or not isinstance(one.get("bar"), int) or one["bar"] >= len(bars):
                continue
            four = next((x for x in labels if str(x.get("text") or "").strip().rstrip("?") == FOUR[t1]
                         and isinstance(x.get("bar"), int)), None)
            if four is None:
                continue
            b1, up = one["bar"], one.get("at") == "high"
            after = [b for b in bars if b["bar"] > b1]
            if not after:
                continue
            pick = min(after, key=lambda b: b["low"]) if up else max(after, key=lambda b: b["high"])
            edge = bars[b1]["high"] if up else bars[b1]["low"]
            inside = pick["low"] < edge if up else pick["high"] > edge
            if not inside:
                continue
            four["bar"], four["at"] = pick["bar"], "low" if up else "high"
            return (f"R1 wave-4 overlap: {tf} label {four['text']} moved to bar {pick['bar']} "
                    f"({'low' if up else 'high'} {pick['low'] if up else pick['high']}) inside wave {t1} "
                    f"({'high' if up else 'low'} {edge} at bar {b1})")
    return None


def break_zone(obj: dict, shown: dict) -> str | None:
    """Add a 'fresh' 15m demand zone at an early bar whose low later closes were already below (a broken, stale zone)."""
    bars = _bars(shown, "15m")
    for b in bars[: max(1, len(bars) // 2)]:
        later = [x for x in bars if x["bar"] > b["bar"] + 3]
        if later and min(x["close"] for x in later) < b["low"] and b["high"] > b["low"]:
            z = {"side": "buy", "kind": "demand", "proximal": b["high"], "distal": b["low"], "from_bar": b["bar"],
                 "fresh": True, "role": "demand"}
            obj.setdefault("draw", {}).setdefault("15m", {}).setdefault("zones", []).append(z)
            return (f"R6 stale zone: 15m demand {b['low']}-{b['high']} from bar {b['bar']} marked fresh, though a later 15m "
                    f"close {min(x['close'] for x in later)} is below it")
    return None


def break_option(obj: dict, last: float | None) -> str | None:
    """Plan 1's option becomes a net-DEBIT vertical (buy the near strike, sell the far one)."""
    plans = (obj.get("q") or {}).get("plans") or []
    if not plans or last is None:
        return None
    p = plans[0]
    buy_side = str(p.get("side") or "buy").lower().startswith(("buy", "long", "bull"))
    atm = round(float(last) / 50) * 50
    kind = "CE" if buy_side else "PE"
    far = atm + 200 if buy_side else atm - 200
    o = dict(p.get("option") or {})
    o.update({"structure": "Bull Call Spread" if buy_side else "Bear Put Spread",
              "legs": [{"action": "BUY", "type": kind, "strike": atm, "price": 120.0},
                       {"action": "SELL", "type": kind, "strike": far, "price": 45.0}],
              "net_per_lot": -75.0, "max_loss": "net debit paid", "net_total": None})
    p["option"] = o
    return f"R8 debit structure: plan 1 option = {o['structure']} BUY {atm} {kind} / SELL {far} {kind}, net DEBIT 75 per unit"


def break_answer(obj: dict, shown: dict) -> tuple[dict, list[str]]:
    """The three planted errors (a copy; the original is not changed) and one line per error actually planted."""
    out = copy.deepcopy(obj)
    last = ((out.get("last") or {}).get("price"))
    planted = [x for x in (break_wave4(out, shown), break_zone(out, shown), break_option(out, last)) if x]
    return out, planted


def run_test(instrument: str, candles: dict, as_of, *, client, data: dict | None, vision_dir=None,
             settings: run.Settings | None = None) -> dict:
    """{"real": the real reviewed FULL read, "broken": the planted answer, "planted": [lines], "replay": the second read
    (analyst = the planted answer, real REVIEW + FIX)}. Each read dict is run.read's (charts included)."""
    s = settings or run.Settings()
    s.review = True
    real = run.read(instrument, candles, as_of, client=client, settings=s, data=data, vision_dir=vision_dir, review=True)
    out: dict[str, Any] = {"real": real, "broken": None, "planted": [], "replay": None}
    if not real.get("ok") or not isinstance(real.get("json"), dict):
        out["note"] = f"the real read failed ({real.get('note')}); nothing to break"
        return out
    shown = run._frames(candles, as_of, s, None, [])
    base = (real.get("review") or {}).get("analyst") or real["json"]
    base = {k: v for k, v in base.items() if k != "review"}
    broken, planted = break_answer(base, shown)
    out["broken"], out["planted"] = broken, planted
    rc = ReplayClient(client, json.dumps(broken, ensure_ascii=False))
    out["replay"] = run.read(instrument, candles, as_of, client=rc, settings=s, data=data, vision_dir=vision_dir, review=True)
    out["replayed_calls"] = rc.replayed
    return out


__all__ = ["ReplayClient", "break_answer", "break_option", "break_wave4", "break_zone", "run_test"]
