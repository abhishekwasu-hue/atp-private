"""Prompt 12 T1 (OHLC half): synthetic bar series with a KNOWN multi-degree Elliott structure (generic test data).

generate(spec, seed) -> (bars, truth)
  spec keys (all optional):
    pattern    impulse | extended_1 | extended_3 | extended_5 | leading | ending | zigzag | flat_regular |
               flat_expanded | flat_running | triangle | double_zigzag | double_three      (default impulse)
    direction  +1 up / -1 down (default: random from the seed)
    depth      degrees below the structure, 1-3 (default 2): every leg is drawn as its own sub-waves, recursively
    size       price scale of the structure (default 300)    start  first price of the structure (default 1000)
    bars       series length target, 100-1,500 (default 400)
    noise      bar noise as a share of the smallest drawn leg, 0-0.4 (default .15); noise never makes a new swing:
               every bar stays inside its leg's price range, so the generator's pivots are the swing extremes
    gaps       number of gap bars (open jumps half the bar's move, default 2)
    vol        volatility profile: "flat" | "rising" | "falling" (bar wick size along the series, default "flat")
    prefix     True: a move into the origin first (the origin is a confirmed swing, not the chart edge; default True)
    following  the structure that follows (a zigzag against it, None = nothing; default "zigzag") and
    forming    True: the following structure is cut inside its last leg (still forming; default True)
truth = {"pattern", "engine_pattern", "direction", "depth", "largest": NODE, "following": NODE | None,
         "prefix_end": index, "bars": n} with NODE = {"pattern", "engine_pattern", "labels", "pivots": [(index, price)],
         "children": [NODE | None per leg], "degree": 0 for the structure, 1 for its legs, ...}.
Every generated node is checked against the book rules it claims (ew_rules.evaluate, no FAIL) - a template that
breaks a rule raises, it is never silently drawn. Expected labels come from the generator only, never from a person.
Bar times are bar numbers on a fixed step: no date / clock logic.
"""
from __future__ import annotations

import random

T0, STEP = 1_700_000_000, 3600
# Sub-wave end prices as fractions of the structure's scale S (from its start, in its direction).
TEMPLATES = {
    "impulse": (.3, .18, .75, .62, 1.0),
    "extended_1": (.65, .45, .8, .72, 1.0),
    "extended_3": (.2, .12, .8, .7, 1.0),
    "extended_5": (.2, .12, .42, .34, 1.0),
    "leading": (.692, .231, .846, .538, 1.0),            # contracting: 1 > 3 > 5, 2 > 4, wave 4 into wave 1
    "ending": (.692, .231, .846, .538, 1.0),
    "zigzag": (.6, .35, 1.0),
    "flat_regular": (.9, .045, 1.0),                     # B about A's start, C a little beyond A
    "flat_expanded": (.732, -.183, 1.0),                 # B 1.25 x A beyond A's start, C 1.618 x A
    "flat_running": (1.286, -.143, 1.0),                 # B beyond A's start, C short of A's end
    "triangle": (1.0, .3, .85, .42, .7),                 # contracting: every leg shorter than the one before
    "double_zigzag": (.5, .3, 1.0),
    "double_three": (.45, .2, .62),
}
ENGINE = {"flat_regular": "flat", "flat_expanded": "flat", "flat_running": "flat"}
LABELS = {5: ("0", "1", "2", "3", "4", "5"), 3: ("0", "A", "B", "C")}
TRI_LABELS = ("0", "A", "B", "C", "D", "E")
WXY = ("0", "W", "X", "Y")
# Sub-wave forms per leg (alternation: wave 2 a zigzag, wave 4 a flat).
CHILDREN = {
    "impulse": ("impulse", "zigzag", "impulse", "flat_regular", "impulse"),
    "extended_1": ("extended_1", "zigzag", "impulse", "flat_regular", "impulse"),
    "extended_3": ("impulse", "zigzag", "extended_3", "flat_regular", "impulse"),
    "extended_5": ("impulse", "zigzag", "impulse", "flat_regular", "extended_5"),
    "leading": ("zigzag",) * 5,
    "ending": ("zigzag",) * 5,
    "zigzag": ("impulse", "zigzag", "impulse"),
    "flat_regular": ("zigzag", "zigzag", "impulse"),
    "flat_expanded": ("zigzag", "zigzag", "impulse"),
    "flat_running": ("zigzag", "zigzag", "impulse"),
    "triangle": ("zigzag",) * 5,
    "double_zigzag": ("zigzag", "zigzag", "zigzag"),
    "double_three": ("zigzag", "zigzag", "flat_regular"),
}
PATTERNS = tuple(TEMPLATES)


def engine_pattern(name: str) -> str:
    return ENGINE.get(name, name)


def labels(name: str) -> tuple:
    if name == "triangle":
        return TRI_LABELS
    if name.startswith("double_"):
        return WXY
    return LABELS[len(TEMPLATES[name])]


def check(name: str, prices: list[float]) -> dict:
    """The book rules of the form (ew_rules.evaluate on the node's own pivots, complete); a FAIL raises."""
    from ew_rules import evaluate
    out = evaluate(engine_pattern(name), prices, complete=True)
    if out["status"] == "FAIL":
        bad = sorted(k for k, v in out["rules"].items() if v == "FAIL")
        raise ValueError(f"generated {name} breaks a rule: {bad} {prices}")
    return out


def node(name: str, a: float, b: float, depth: int, degree: int = 0) -> dict:
    """The structure `name` from price a to price b, `depth` degrees deep; pivots are prices only (indices later)."""
    ratios = TEMPLATES[name]
    scale = (b - a) / ratios[-1]
    ends = [a + scale * r for r in ratios]
    prices = [a] + ends
    check(name, prices)
    kids = []
    if depth > 1:
        for (s, e), sub in zip(zip(prices, prices[1:]), CHILDREN[name]):
            kids.append(node(sub, s, e, depth - 1, degree + 1))
    else:
        kids = [None] * (len(prices) - 1)
    return {"pattern": name, "engine_pattern": engine_pattern(name), "labels": labels(name), "prices": prices,
            "children": kids, "degree": degree}


def flatten(nd: dict) -> list[float]:
    """The finest pivot path of a node (its start excluded)."""
    out = []
    for k, kid in enumerate(nd["children"]):
        out += flatten(kid) if kid else [nd["prices"][k + 1]]
    return out


def _cut_forming(nd: dict) -> dict:
    """The node with its last leg cut after that leg's own third sub-wave (or half way when it has none)."""
    nd = dict(nd)
    kids = list(nd["children"])
    last = kids[-1]
    prices = list(nd["prices"])
    if last and len(last["prices"]) >= 4:
        last = dict(last, prices=last["prices"][:4], children=last["children"][:3], forming=True)
        prices[-1] = last["prices"][-1]
    else:
        prices[-1] = prices[-2] + (prices[-1] - prices[-2]) * .5
        last = None
    kids[-1] = last
    nd.update(prices=prices, children=kids, forming=True)
    return nd


def generate(spec: dict | None = None, seed: int = 0):
    spec = dict(spec or {})
    rnd = random.Random(seed)
    name = spec.get("pattern", "impulse")
    d = spec.get("direction") or rnd.choice((1, -1))
    depth = max(1, min(3, int(spec.get("depth", 2))))
    size = float(spec.get("size", 300.0))
    start = float(spec.get("start", 1000.0))
    n_target = max(100, min(1500, int(spec.get("bars", 400))))
    noise = max(0.0, min(.4, float(spec.get("noise", .15))))
    gaps = int(spec.get("gaps", 2))
    vol = spec.get("vol", "flat")

    path, marks = [], []
    prefix_end = None
    if spec.get("prefix", True):
        pre = node("zigzag", start + d * .45 * size, start, max(1, depth - 1), degree=0)
        path = [pre["prices"][0]] + flatten(pre)
        prefix_end = len(path) - 1
    else:
        path = [start]
    struct_start = len(path) - 1
    end = start + d * size * TEMPLATES[name][-1]
    main = node(name, start, end, depth, 0)
    path += flatten(main)
    struct_end = len(path) - 1
    following = None
    fname = spec.get("following", "zigzag")
    if fname:
        net = main["prices"][-1] - main["prices"][0]
        retrace = -.5 * net if name not in ("triangle", "double_three") else -.8 * net
        following = node(fname, main["prices"][-1], main["prices"][-1] + retrace, max(1, depth - 1), 0)
        if spec.get("forming", True):
            following = _cut_forming(following)
        path += flatten(following)

    # Bars: a leg of size s takes s / unit bars (at least 2); unit from the target length.
    legs = [abs(b - a) for a, b in zip(path, path[1:])]
    unit = sum(legs) / max(1, n_target - 1)
    idx = [0]
    prices = [path[0]]
    for (a, b), s in zip(zip(path, path[1:]), legs):
        n = max(2, int(round(s / unit)))
        prices += [a + (b - a) * k / n for k in range(1, n + 1)]
        idx.append(len(prices) - 1)
    smallest = min(s for s in legs if s > 0)
    piv = set(idx)
    n_bars = len(prices)
    gap_at = set(rnd.sample([i for i in range(2, n_bars - 1) if i not in piv and i - 1 not in piv and i + 1 not in piv],
                            k=min(gaps, max(0, n_bars // 50))))
    rows = []
    prev_close = prices[0]
    seg = 0
    for i, p in enumerate(prices):
        while seg + 1 < len(idx) and idx[seg + 1] < i:
            seg += 1
        if i in piv:
            lo_leg, hi_leg = p, p
        else:
            a, b = path[seg], path[seg + 1]
            lo_leg, hi_leg = min(a, b), max(a, b)
        f = i / max(1, n_bars - 1)
        wick = smallest * noise * {"rising": .3 + 1.4 * f, "falling": 1.7 - 1.4 * f}.get(vol, 1.0)
        if i in piv:
            close = p - (p - prices[i - 1]) * .3 if 0 < i < n_bars - 1 else p
            o = prev_close
            hi, lo = max(o, close, p), min(o, close, p)
        else:
            close = min(hi_leg, max(lo_leg, p + rnd.uniform(-wick, wick)))
            o = prev_close if i not in gap_at else prev_close + (close - prev_close) * .5
            hi = min(hi_leg, max(o, close) + rnd.uniform(0, wick))
            lo = max(lo_leg, min(o, close) - rnd.uniform(0, wick))
            # A non-pivot bar never reaches a pivot price (the pivots stay the strict swing extremes).
            ends = (path[seg], path[seg + 1])
            hi = min(hi, max(ends) - 1e-6 * max(1.0, abs(max(ends))))
            lo = max(lo, min(ends) + 1e-6 * max(1.0, abs(min(ends))))
            o, close = min(hi, max(lo, o)), min(hi, max(lo, close))
        rows.append({"t": T0 + i * STEP, "open": round(o, 6), "high": round(hi, 6), "low": round(lo, 6),
                     "close": round(close, 6)})
        prev_close = close

    def place(nd: dict | None, first: int) -> tuple[dict | None, int]:
        """Pivot indices for a node whose start is path position `first`; returns (node, path position of its end)."""
        if nd is None:
            return None, first
        pos, pivots, kids = first, [(idx[first], nd["prices"][0])], []
        for kid in nd["children"]:
            if kid:
                got, pos = place(kid, pos)
            else:
                got, pos = None, pos + 1
            kids.append(got)
            pivots.append((idx[pos], path[pos]))
        out = {k: v for k, v in nd.items() if k not in ("children", "prices")}
        out["pivots"] = pivots
        out["children"] = kids
        return out, pos

    largest, pos = place(main, struct_start)
    assert pos == struct_end
    foll, _ = place(following, struct_end) if following else (None, None)
    truth = {"pattern": name, "engine_pattern": engine_pattern(name), "direction": d, "depth": depth,
             "largest": largest, "following": foll, "prefix_end": None if prefix_end is None else idx[prefix_end],
             "bars": n_bars, "seed": seed}
    return rows, truth


def suite(seed: int = 0, depths=(2, 3)) -> list[dict]:
    """The seeded T1 / T3 suite: every pattern at each depth, alternating direction, varied length / noise / volatility."""
    rnd = random.Random(seed)
    out = []
    for depth in depths:
        for k, name in enumerate(PATTERNS):
            out.append({"pattern": name, "depth": depth, "direction": 1 if (k + depth) % 2 else -1,
                        "bars": rnd.choice((150, 300, 600, 1000, 1500)) if depth == 3 else rnd.choice((100, 200, 400)),
                        "noise": rnd.choice((0.0, .1, .2, .3)), "vol": rnd.choice(("flat", "rising", "falling")),
                        "size": rnd.choice((120.0, 300.0, 900.0)), "start": rnd.choice((500.0, 1000.0, 20000.0)),
                        "gaps": rnd.choice((0, 2, 4)), "seed": seed * 1000 + depth * 100 + k})
    return out


# ---- T3 scoring (generator truth vs a reported structure) -----------------------------------------------------------

FAMILY = {"impulse": "motive", "extended_1": "motive", "extended_3": "motive", "extended_5": "motive",
          "truncated": "motive", "leading": "diagonal", "ending": "diagonal", "zigzag": "zigzag", "flat": "flat",
          "triangle": "triangle", "double_zigzag": "double_zigzag", "double_three": "double_three",
          "triple_zigzag": "triple", "triple_three": "triple"}


def family(name: str | None) -> str | None:
    return FAMILY.get(engine_pattern(name)) if name else None


def waves(name: str) -> int:
    """5 for a motive / diagonal leg, 3 for a corrective one (the engine's subdivision evidence, ew_patterns)."""
    return 5 if family(name) in ("motive", "diagonal") else 3


def match_pivots(truth_pivots, found, rows, price_tol: float = .02, bar_tol: float = .01) -> bool:
    """Every truth pivot (index, price) has a found anchor (index, price) within price_tol x the price range and
    max(3, bar_tol x bars) bars; same number of anchors."""
    if not found or len(found) != len(truth_pivots):
        return False
    span = max(r["high"] for r in rows) - min(r["low"] for r in rows)
    bt = max(3, int(bar_tol * len(rows)))
    return all(fi is not None and abs(fi - ti) <= bt and abs(fp - tp) <= price_tol * span
               for (ti, tp), (fi, fp) in zip(truth_pivots, found))


def score_case(truth: dict, struct: dict | None, rows: list[dict]) -> dict:
    """Form (family) and pivots of the largest structure; nested legs (5 / 3 subdivision per leg) recovered."""
    t = truth["largest"]
    found = [(lb["index"], lb["price"]) for lb in (struct or {}).get("labels", [])]
    form = bool(struct) and family(struct["pattern"]) == family(t["engine_pattern"])
    piv = match_pivots(t["pivots"], found, rows)
    legs = [(k, waves(c["pattern"])) for k, c in enumerate(t["children"]) if c]
    got = {lg["leg"] - 1: lg.get("waves") for lg in (struct or {}).get("legs", [])} if piv else {}
    nested = [got.get(k) == w for k, w in legs]
    return {"pattern": truth["pattern"], "depth": truth["depth"], "form": form, "pivots": piv,
            "recovered": bool(form and piv), "nested_legs": len(legs), "nested_ok": sum(nested),
            "found": struct and struct["pattern"], "found_prices": [round(p, 2) for _, p in found]}
