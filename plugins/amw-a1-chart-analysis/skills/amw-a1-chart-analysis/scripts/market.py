"""Closed-bar market evidence, explicit zone policy, and pullback decisions."""
from dataclasses import dataclass
from math import isfinite

from waves import Result

PROFILES = {
    "scalping": ("15m","5m","1m"),
    "intraday": ("1H","30m","15m","5m"),
    "positional": ("1D","4H","1H"),
    "swing": ("1W","1D","1H"),
    "long-term": ("1M","1W","1D"),
}
RATIOS = (.236,.382,.5,.618,.786,.886,1,1.272,1.382,1.618,2,2.618)


@dataclass(frozen=True)
class Bar:
    t: int  # Unix seconds at candle close.
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


@dataclass(frozen=True)
class Pivot:
    t: int
    known: int
    price: float
    side: int


def closed_bars(rows, cutoff):
    bars = [Bar(**row) for row in rows if row["t"] <= cutoff]
    if any(a.t >= b.t for a,b in zip(bars,bars[1:])):
        raise ValueError("Closed bars must be unique and chronological")
    for b in bars:
        if not all(isfinite(x) for x in (b.open,b.high,b.low,b.close)):
            raise ValueError("Non-finite OHLC")
        if b.low > min(b.open,b.close) or b.high < max(b.open,b.close):
            raise ValueError("Inconsistent OHLC")
        if b.volume is not None and (not isfinite(b.volume) or b.volume < 0):
            raise ValueError("Invalid volume")
    return bars


def pivots(bars, width=2):
    """Confirmed swing pivots (v0.9.2: delegated to ew_pivots, so equal extremes inside the window form one pivot,
    at the later bar, as in the Elliott engine). Confirmation = close time of bar i + width."""
    from ew_pivots import pivots as ew_pivots
    if width < 1:
        raise ValueError("Pivot width must be positive")
    for p in ew_pivots(list(bars),width):
        yield Pivot(p.t,p.known,p.price,p.side)


def alternating(points):
    swings = []
    for p in points:
        if not swings or p.side != swings[-1].side:
            swings.append(p)
        elif p.side * (p.price-swings[-1].price) > 0:
            swings[-1] = p
    return swings


def structure(bars, points):
    recent = {1:[], -1:[]}
    broken = set()
    events = []
    swings = []
    trend = "NEUTRAL"
    available = iter(points)
    pivot = next(available,None)
    previous = None
    last_shift = None
    for bar in bars:
        while pivot and pivot.known <= bar.t:
            history = recent[pivot.side]
            if history:
                higher = pivot.price > history[-1].price
                label = ("HH" if higher else "LH") if pivot.side == 1 else ("HL" if higher else "LL")
                if pivot.price == history[-1].price:
                    label = "EQH" if pivot.side == 1 else "EQL"
                swings.append((label,pivot))
            history.append(pivot)
            pivot = next(available,None)
        if min(map(len,recent.values())) >= 2:
            delta = [recent[s][-1].price-recent[s][-2].price for s in (1,-1)]
            trend = "BULLISH" if min(delta)>0 else "BEARISH" if max(delta)<0 else "NEUTRAL"
        if previous is not None:
            for side, history in recent.items():
                if not history:
                    continue
                p = history[-1]
                if p not in broken and p.known < bar.t and side*(previous.close-p.price) <= 0 < side*(bar.close-p.price):
                    reversal = (side==1 and trend=="BEARISH") or (side==-1 and trend=="BULLISH")
                    event = "CHoCH" if reversal else "BOS"
                    if reversal:
                        last_shift = side
                    elif last_shift == side:
                        event = "MSS"
                        last_shift = None
                    events.append((event,bar.t,p))
                    broken.add(p)
        previous = bar
    return {"bias":trend,"swings":swings,"events":events}


def fibonacci(name, a, b, c=None, *, timeframe):
    """Anchors are (timestamp, price), C is required for extensions."""
    anchors = (a,b) if c is None else (a,b,c)
    if any(x[0] >= y[0] for x,y in zip(anchors,anchors[1:])) or a[1]==b[1]:
        raise ValueError("Invalid Fibonacci anchors")
    return [
        {"name":name,"ratio":r,"price":b[1]-r*(b[1]-a[1]) if c is None else c[1]+r*(b[1]-a[1]),
         "formula":"B-r*(B-A)" if c is None else "C+r*(B-A)",
         "anchors":anchors,"timeframe":timeframe,"swing":(a[0],b[0])}
        for r in RATIOS
    ]


def clusters(levels, tolerance):
    if tolerance < 0:
        raise ValueError("Tolerance must be nonnegative")
    ordered = sorted(levels,key=lambda level:level["price"])
    found = []
    for i, first in enumerate(ordered):
        unique = {}
        for level in ordered[i:]:
            if level["price"]-first["price"] > tolerance:
                break
            unique.setdefault(tuple(level["swing"]),level)
        group = list(unique.values())
        if len(group) > 1 and group not in found:
            found.append(group)
    return found


@dataclass(frozen=True)
class Zone:
    side: int
    low: float
    high: float
    formed: int
    confirmed: int
    pattern: str
    plotting: str
    leg_in: int | None = None
    base: tuple[int,...] = ()
    departure: float | None = None

    def __post_init__(self):
        object.__setattr__(self,"base",tuple(self.base))
        if self.side not in (-1,1) or not (isfinite(self.low) and isfinite(self.high) and self.low<self.high):
            raise ValueError("Invalid zone boundaries")
        if self.formed>self.confirmed or any(t>self.confirmed for t in self.base):
            raise ValueError("Zone timestamps must precede confirmation")

    @property
    def distal(self):
        return self.low if self.side == 1 else self.high

    @property
    def proximal(self):
        return self.high if self.side == 1 else self.low


def zone_lifecycle(zone, bars, spring_window_bars, spring_reactivates=False):
    """P3b broken-zone states (owner decisions 1 Dec; books: MK p27 dead, Wyckoff/MF spring, SD24 p15 swap).

    - violation: a close beyond the distal edge.
    - SPRING: within `spring_window_bars` bars after the violation a bar closes back on the zone's side
      of the distal edge; the zone stays active (no volume test: index spot has no volume).
    - FLIP (ROLE_REVERSAL_CONFIRMED): otherwise, on the FIRST return into the zone, a closed bar beyond
      the distal edge in the new direction with a directional body (the A1 closed-retest rule).
    - BROKEN_DEAD: the first return does not confirm a flip.
    """
    visits = 0
    max_depth = 0.0
    touching = False
    violation = spring = reversal = dead = None
    since = 0
    springs_closed = False
    springs = []
    for bar in bars:
        if bar.t <= zone.confirmed:
            continue
        hit = bar.low <= zone.high and bar.high >= zone.low
        if violation is not None and spring is None and reversal is None and dead is None:
            since += 1
            if since <= spring_window_bars and zone.side*(bar.close-zone.distal) > 0 and not springs_closed:
                springs.append({"violated_at":violation,"spring_at":bar.t})
                if spring_reactivates:
                    violation = None                  # the zone is active again; a later break starts again
                    touching = hit
                else:
                    springs_closed = True             # a flag only: the zone stays broken
                continue
            if since > spring_window_bars and hit:
                if zone.side*(bar.close-zone.distal) < 0 and zone.side*(bar.close-bar.open) < 0:
                    reversal = bar.t
                else:
                    dead = bar.t
            continue
        if violation is not None:
            continue
        if hit:
            visits += int(not touching)
            extreme = bar.low if zone.side == 1 else bar.high
            max_depth = max(max_depth,zone.side*(zone.proximal-extreme)/(zone.high-zone.low))
        touching = hit
        if zone.side*(bar.close-zone.distal)<0:
            violation = bar.t
            since = 0
    if violation is None:
        state = ("SPRING" if springs else "TESTED" if visits else "FRESH")
    elif reversal is not None:
        state = "ROLE_REVERSAL_CONFIRMED"
    elif dead is not None:
        state = "BROKEN_DEAD"
    else:
        state = "ROLE_REVERSAL_CANDIDATE"
    return {"state":state,"active":violation is None,"spring_reactivates":spring_reactivates,
            "invalidation_state":"INVALIDATED" if violation else None,
            "violated_at":violation,"reversal_at":reversal,"dead_at":dead,"springs":springs,
            "spring_window_bars":spring_window_bars,"revisits":visits,
            "penetration":max_depth,"width":zone.high-zone.low}


def zone_state(zone, bars, spring_window_bars=None, spring_reactivates=False):
    if spring_window_bars is not None:
        if int(spring_window_bars) < 1:
            raise ValueError("Spring window must be at least one bar")
        return zone_lifecycle(zone,bars,int(spring_window_bars),bool(spring_reactivates))
    visits = 0
    max_depth = 0.0
    touching = False
    violation = None
    reversal = None
    previous = None
    for bar in bars:
        if bar.t <= zone.confirmed:
            continue
        hit = bar.low <= zone.high and bar.high >= zone.low
        if violation is not None:
            if (reversal is None and previous and zone.side*(previous.close-zone.distal)<0
                and hit and zone.side*(bar.close-zone.distal)<0 and zone.side*(bar.close-bar.open)<0):
                reversal = bar.t
            previous = bar
            continue
        if hit:
            visits += int(not touching)
            extreme = bar.low if zone.side == 1 else bar.high
            max_depth = max(max_depth,zone.side*(zone.proximal-extreme)/(zone.high-zone.low))
        touching = hit
        if zone.side*(bar.close-zone.distal)<0:
            violation = bar.t
        previous = bar
    return {"state":("ROLE_REVERSAL_CONFIRMED" if reversal else "ROLE_REVERSAL_CANDIDATE") if violation
            else ("TESTED" if visits else "FRESH"),
            "active":violation is None,"invalidation_state":"INVALIDATED" if violation else None,
            "violated_at":violation,"reversal_at":reversal,"revisits":visits,
            "penetration":max_depth,"width":zone.high-zone.low}


def zone_candidates(bars, *, atr_period, base_body, base_width_atr, departure_atr,
                    departure_body, plotting, max_base_candles=1, leg_in_body=None, validity_close=False):
    """Replay zone method. Policy must be explicit, including thresholds.

    Book options (P3a), all off by default so the single-base method is unchanged:
    - max_base_candles: a base of 1..N consecutive NRC candles before the departure (MK p30-31:
      "less than six"). Only one contiguous run is used; separate bases are never merged.
    - leg_in_body: the leg-in must be a leg candle with body >= leg_in_body x range (MK p13, p21;
      MK's ideal leg candle is 0.75). None keeps the old check (not a doji).
    - validity_close: a zone counts only from the first later candle that closes without touching
      it (SD24 p8, "not valid until a candle closed and not touching"); visits before that are not counted.
    """
    if plotting not in {"full_range","wick_body"} or atr_period < 1:
        raise ValueError("Invalid zone policy")
    if not 1 <= int(max_base_candles) <= 5 or (leg_in_body is not None and not 0 < leg_in_body <= 1):
        raise ValueError("Invalid zone policy")
    ranges = []
    for i, bar in enumerate(bars):
        prev = bars[i-1].close if i else bar.open
        ranges.append(max(bar.high-bar.low,abs(bar.high-prev),abs(bar.low-prev)))
        if i < max(2,atr_period):
            continue
        atr = sum(ranges[i-atr_period:i])/atr_period
        body = abs(bar.close-bar.open)
        if not (body>=atr*departure_atr and body>=departure_body*(bar.high-bar.low)):
            continue

        def nrc(b):
            width = b.high-b.low
            return 0 < width <= atr*base_width_atr and abs(b.close-b.open)<=base_body*width

        run = []
        for j in range(i-1,max(0,i-1-int(max_base_candles)),-1):
            if not nrc(bars[j]):
                break
            run.insert(0,bars[j])
        if not run or i-len(run)-1 < 0:
            continue
        leg = bars[i-len(run)-1]
        top,bottom = max(b.high for b in run),min(b.low for b in run)
        side = 1 if bar.close>top and bar.close>bar.open else -1 if bar.close<bottom and bar.close<bar.open else 0
        if not side or leg.open==leg.close:
            continue
        if leg_in_body is not None and abs(leg.close-leg.open) < leg_in_body*(leg.high-leg.low):
            continue
        pattern = ("R" if leg.close>leg.open else "D") + "B" + ("R" if side==1 else "D")
        lo,hi = bottom,top
        if plotting == "wick_body":
            if side == 1:
                hi = max(max(b.open,b.close) for b in run)
            else:
                lo = min(min(b.open,b.close) for b in run)
        if lo >= hi:
            continue
        confirmed = bar.t
        if validity_close:
            valid = next((b for b in bars[i+1:] if b.low>hi or b.high<lo),None)
            if valid is None:
                continue
            confirmed = valid.t
        yield Zone(side,lo,hi,run[0].t,confirmed,pattern,plotting,leg.t,tuple(b.t for b in run),body/atr)


def opposing(side, price, zones):
    candidates = [(max(0,side*(z.proximal-price)),z) for z in zones
                  if z.side==-side and side*(z.distal-price)>=0]
    return min(candidates,key=lambda x:x[0],default=(None,None))


def pullback(bars, side, zone, local_level, visit, *, context, shift, count_conflict,
             clearance, minimum, indicator_gate, shift_times=None):
    """Evaluate a frozen trigger. Required context/shift and policy are caller evidence."""
    if side not in (-1,1) or zone.side!=side or not isfinite(local_level) or visit<=zone.confirmed:
        raise ValueError("Invalid pullback anchors")
    if side*(local_level-zone.distal)<=0:
        raise ValueError("Trigger level must lie on the setup side of invalidation")
    if minimum is not None and (not isfinite(minimum) or minimum<0):
        raise ValueError("Invalid clearance threshold")
    retest = None
    breakout = None
    visit_bar = next((b for b in bars if b.t==visit),None)
    if visit_bar is None:
        return "WAIT",breakout,retest
    if visit_bar.low>zone.high or visit_bar.high<zone.low:
        return "NO_SETUP",breakout,retest
    for b in bars:
        if b.t < visit:
            continue
        delta = side*(b.close-local_level)
        if side*(b.close-zone.distal)<0 or (breakout and delta<0):
            return "INVALIDATED",breakout,retest
        if b.t == visit:
            if delta>0:
                return "NO_SETUP",breakout,retest
            continue
        if breakout is None and delta>0:
            breakout=b.t
        elif breakout and retest is None and b.low<=local_level<=b.high and delta>0 and side*(b.close-b.open)>0:
            retest=b.t
    if shift_times is not None and breakout not in shift_times:
        shift = Result.PENDING
    if context==Result.FAIL or shift==Result.FAIL or indicator_gate==Result.FAIL:
        return "NO_SETUP",breakout,retest
    if (context!=Result.PASS or shift!=Result.PASS or count_conflict or not retest or
        clearance is None or minimum is None or indicator_gate!=Result.PASS):
        return "WAIT",breakout,retest
    return ("SETUP_CONFIRMED" if clearance>=minimum else "NO_SETUP"),breakout,retest


def indicator_evidence(bars, points, samples, *, atr_period=14, volume_period=20):
    """Use timestamped indicator output from the chart's configured indicator engine."""
    if atr_period < 1 or volume_period < 1:
        raise ValueError("Invalid measurement window")
    times = {b.t for b in bars}
    verified = {s["t"]:s for s in samples if s["t"] in times and s["known"] in times and s["known"]>=s["t"]}
    divergence = []
    previous = {}
    for p in points:
        sample = verified.get(p.t)
        if not sample or not isinstance(sample.get("rsi"),(float,int)) or not 0<=sample["rsi"]<=100:
            continue
        prior = previous.get(p.side)
        if prior:
            q, earlier = prior
            price_delta = p.price-q.price
            momentum_delta = sample["rsi"]-earlier["rsi"]
            if price_delta*momentum_delta<0:
                classical = price_delta*p.side>0
                bullish = (p.side==-1) == classical
                divergence.append({"kind":("Regular " if classical else "Hidden ") +
                                   ("Bullish" if bullish else "Bearish"),"pivots":(q,p),
                                   "rsi":(earlier["rsi"],sample["rsi"]),
                                   "known":max(q.known,p.known,earlier["known"],sample["known"])})
        previous[p.side] = p,sample
    volume = [b.volume for b in bars[-volume_period-1:-1]]
    rvol = None
    if len(volume)==volume_period and None not in volume and sum(volume)>0 and bars[-1].volume is not None:
        rvol = bars[-1].volume/(sum(volume)/len(volume))
    true_ranges = [max(b.high-b.low,abs(b.high-a.close),abs(b.low-a.close))
                   for a,b in zip(bars[-atr_period-1:],bars[-atr_period:])] if len(bars)>atr_period else []
    latest = verified.get(bars[-1].t,{})
    return {"rsi":latest.get("rsi"),"supertrend":latest.get("supertrend"),
            "relative_volume":rvol,"atr_sma":sum(true_ranges)/len(true_ranges) if true_ranges else None,
            "divergences":divergence}
