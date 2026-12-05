"""M9: structural stop levels for a setup (levels only; no orders, no exits, no sizing - C3).

Source: notes_VisualGuideEW_IMPLEMENTATION.md section 8. Phases: ARMED -> OPEN -> LESSEN -> FREE -> PROTECT -> EXIT.
  ARMED    setup armed, stop = invalidation (nothing open)
  OPEN     trigger seen at `entry`; stop = the count's invalidation (never a fixed distance)
  LESSEN   stop moved to the latest same-degree swing extreme (2nd / 4th wave) that is still on the risk side of entry
  FREE     stop at the entry price (risk eliminated)
  PROTECT  stop beyond the entry in the trade direction (trail / tighten after a trigger (a)-(f))
  EXIT     the structural stop (or the invalidation before entry) was breached. Terminal.
The stop only ever tightens (moves in the trade direction); a looser level is ignored. Real exits, targets and OCO
actions are the owner's dashboard settings; this module only carries the structural level.

Also holds the book's risk arithmetic as documentation helpers (section 9): they compute, they never filter.
"""
from __future__ import annotations

from typing import Any

ARMED, OPEN, LESSEN, FREE, PROTECT, EXIT = "ARMED", "OPEN", "LESSEN", "FREE", "PROTECT", "EXIT"
# Tightening triggers, spec section 8 (a)-(f)
TIGHTEN_TRIGGERS = {
    "a": "TARGET_MULTIPLE",     # target multiple reached (e.g. w3 = 2.618 x w1): wave 4 is next
    "b": "TRIANGLE_IN_W4",      # a triangle forms in wave 4: only one wave left
    "c": "GAP",                 # a gap in the trade direction
    "d": "FIVE_SUBWAVES",       # five subwaves complete in the target leg
    "e": "FAST_MOVE",           # fast move: trail by the previous bar's high / low
    "f": "MIN_TARGET",          # minimum target reached: tighten sharply ("bird in hand")
}
EVENTS = ("TRIGGER", "SWING", "BREAKEVEN", "TIGHTEN", "TRAIL", "STOP_BREACHED", "INVALIDATED")


def new_state(side: int | str, invalidation: float) -> dict:
    """ARMED state for a setup: side +1/LONG or -1/SHORT, stop = the count's invalidation."""
    s = side if isinstance(side, int) else (1 if str(side).upper() == "LONG" else -1)
    if s not in (1, -1):
        raise ValueError("side must be +1 / -1 / LONG / SHORT")
    return {"phase": ARMED, "side": s, "entry": None, "stop": float(invalidation),
            "invalidation": float(invalidation), "last_reason": "armed at the invalidation level",
            "execution_eligible": False}


def _phase_for(stop: float, entry: float, s: int) -> str:
    x = s * (stop - entry)
    if abs(x) <= 1e-12:
        return FREE
    return PROTECT if x > 0 else LESSEN


def _tighter(state: dict, level: float) -> bool:
    return state["side"] * (level - state["stop"]) > 0


def next_state(state: dict, event: str, levels: dict | None = None) -> dict:
    """Pure transition. Returns a new state dict; never mutates `state`.

    events / levels:
      TRIGGER        {"entry"}               ARMED -> OPEN (stop stays at the invalidation)
      INVALIDATED    {}                      ARMED / any open phase -> EXIT (the count is wrong)
      SWING          {"swing"}               new same-degree 2nd/4th-wave extreme -> stop there if tighter;
                                             phase LESSEN / FREE / PROTECT by its side of entry
      BREAKEVEN      {}                      OPEN / LESSEN -> FREE (stop = entry)
      TIGHTEN        {"trigger": a..f or name, "level"}  -> stop to level if tighter (phase by side of entry)
      TRAIL          {"level"}               generic trail (e.g. previous bar's high/low) -> as TIGHTEN
      STOP_BREACHED  {}                      any open phase -> EXIT
    An event that does not apply to the phase raises ValueError; EXIT is terminal."""
    lv = levels or {}
    if event not in EVENTS:
        raise ValueError(f"unknown event {event}")
    phase = state["phase"]
    if phase == EXIT:
        raise ValueError("EXIT is terminal")
    new = dict(state)
    if event == "INVALIDATED":
        new.update(phase=EXIT, last_reason="invalidation breached")
        return new
    if phase == ARMED:
        if event != "TRIGGER":
            raise ValueError(f"{event} needs an open setup")
        new.update(phase=OPEN, entry=float(lv["entry"]), last_reason="triggered; stop at the invalidation")
        return new
    if event == "TRIGGER":
        raise ValueError("already open")
    if event == "STOP_BREACHED":
        new.update(phase=EXIT, last_reason="structural stop breached")
        return new
    if event == "BREAKEVEN":
        if phase not in (OPEN, LESSEN):
            raise ValueError("BREAKEVEN only from OPEN or LESSEN")
        new.update(phase=FREE, stop=new["entry"], last_reason="stop moved to entry")
        return new
    if event == "SWING":
        level, why = float(lv["swing"]), "stop moved to the latest same-degree 2nd/4th-wave extreme"
    elif event == "TIGHTEN":
        trig = lv.get("trigger")
        name = TIGHTEN_TRIGGERS.get(trig, trig)
        if name not in TIGHTEN_TRIGGERS.values():
            raise ValueError(f"unknown tighten trigger {trig}")
        level, why = float(lv["level"]), f"tightened: {name}"
    else:  # TRAIL
        level, why = float(lv["level"]), "trailed"
    if not _tighter(new, level):
        new["last_reason"] = "level ignored: the stop never loosens"
        return new
    new.update(stop=level, phase=_phase_for(level, new["entry"], new["side"]), last_reason=why)
    return new


# Order 1 M9: triggers detected from closed bars or counts only where the order defines them. "Fast move" (e) has no
# measurable definition in the order or the book (OPEN_QUESTIONS Q60): it stays a caller-supplied TIGHTEN label.
DETECTED_TRIGGERS = ("a", "b", "c", "d", "f")
UNDEFINED_TRIGGERS = {"e": "FAST_MOVE: no measurable definition in the order (Q60); caller-supplied label only"}
_TRIANGLE_FORMS = ("triangle", "contracting_triangle", "expanding_triangle", "barrier_triangle", "running_triangle")
_MOTIVE_FORMS = ("impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending")


def _v(bar: Any, key: str) -> float:
    return float(bar[key] if isinstance(bar, dict) else getattr(bar, key))


def _beyond(bar: Any, level: float, s: int, semantics: str) -> bool:
    x = _v(bar, "close") if semantics == "CLOSED_BAR" else (_v(bar, "high") if s > 0 else _v(bar, "low"))
    return s * (x - level) > 0


def detect_triggers(side: int | str, bars, *, after_t: int, targets=(), minimum_target: float | None = None,
                    wave4_form: str | None = None, target_leg: dict | None = None,
                    break_semantics: str = "CLOSED_BAR") -> list[dict]:
    """Tighten triggers (a)-(f) of an open setup, found on the closed bars after `after_t` (the trigger bar; exclusive)
    and on the counts. Detection only: the level the stop moves to stays the structural one (SWING / TRAIL events);
    nothing here places, blocks or changes an order (C3). Each trigger is reported once, at its first bar.

      a TARGET_MULTIPLE  a closed bar beyond an M5 multiple (target dict with role "MULTIPLE", e.g. w3 = 2.618 x w1)
                         that lay ahead of the trigger bar's close in the trade direction
      b TRIANGLE_IN_W4   the traded count's wave 4 was read as a triangle (`wave4_form`)
      c GAP              a bar whose range does not overlap the previous bar's, in the trade direction (M4 definition)
      d FIVE_SUBWAVES    the target leg's lower-degree count is a complete five (motive form, 6 anchors, not FAIL),
                         ending after `after_t`
      f MIN_TARGET       a closed bar beyond the book's minimum target (`minimum_target`: diagonal origin, triangle
                         thrust) in the trade direction
    (e) FAST_MOVE is not detected (UNDEFINED_TRIGGERS)."""
    s = side if isinstance(side, int) else (1 if str(side).upper() == "LONG" else -1)
    after = [b for b in bars if _v(b, "t") > after_t]
    out: list[dict] = []

    def add(key, t, **evidence):
        out.append({"trigger": key, "name": TIGHTEN_TRIGGERS[key], "t": t, **evidence})

    multiples = [lv for lv in targets or [] if isinstance(lv, dict) and lv.get("role") == "MULTIPLE"]
    entry_bar = [x for x in bars if _v(x, "t") <= after_t][-1:]
    if after and multiples and entry_bar:
        ref = _v(entry_bar[0], "close")                  # the trigger bar's close: multiples still ahead of it
        ahead = [lv for lv in multiples if s * (float(lv["price"]) - ref) > 0]
        for b in after:
            hit = next((lv for lv in sorted(ahead, key=lambda x: s * float(x["price"]))
                        if _beyond(b, float(lv["price"]), s, break_semantics)), None)
            if hit is not None:
                add("a", _v(b, "t"), level=float(hit["price"]), measurement=hit.get("name"))
                break
    if wave4_form is not None and str(wave4_form) in _TRIANGLE_FORMS:
        add("b", None, form=str(wave4_form))
    prev = None
    for b in entry_bar + after:
        if prev is not None and _v(b, "t") > after_t and (
                (s > 0 and _v(b, "low") > _v(prev, "high")) or (s < 0 and _v(b, "high") < _v(prev, "low"))):
            add("c", _v(b, "t"))
            break
        prev = b
    if target_leg and str(target_leg.get("pattern")) in _MOTIVE_FORMS and len(target_leg.get("anchors") or []) == 6 \
            and target_leg.get("status") != "FAIL" and target_leg.get("complete") \
            and int(target_leg.get("direction", s)) == s and target_leg["anchors"][-1][0] > after_t:
        add("d", target_leg["anchors"][-1][0], pattern=target_leg["pattern"])
    if minimum_target is not None:
        for b in after:
            if _beyond(b, float(minimum_target), s, break_semantics):
                add("f", _v(b, "t"), level=float(minimum_target))
                break
    return out


def stop_breached(state: dict, bar: Any, break_semantics: str = "CLOSED_BAR") -> bool:
    """True when the closed bar is beyond the current stop against the trade (CLOSED_BAR: close; INTRABAR: low/high)."""
    s = state["side"]
    x = bar.close if break_semantics == "CLOSED_BAR" else (bar.low if s > 0 else bar.high)
    return s * (x - state["stop"]) < 0


# ---- documentation helpers (book section 9; never filters) ---------------------------------------------------

def reward_risk(entry: float, stop: float, target: float) -> dict:
    """Book reward:risk arithmetic (written reward first). Documentation only: nothing is accepted or rejected by it."""
    risk, reward = abs(entry - stop), abs(target - entry)
    return {"risk": risk, "reward": reward, "ratio": None if risk == 0 else reward / risk, "filter": False}


def win_rate_net(win_rate: float, reward: float, risk: float = 1.0, trades: int = 10) -> float:
    """Net result over `trades` trades at a win rate with reward:risk (book: 70% at 1:1 -> +4; 40% at 3:1 -> +6)."""
    wins = win_rate * trades
    return wins * reward - (trades - wins) * risk
