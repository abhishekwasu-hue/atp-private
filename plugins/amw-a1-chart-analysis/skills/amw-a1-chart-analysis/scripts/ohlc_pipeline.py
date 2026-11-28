"""Resample explicit closed bars, discover pullbacks and export original OHLC charts."""
from csv import DictReader
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from market import Zone, closed_bars
from signals import PROFILES, scan, validate_signals

MINUTES = {"1m":1,"5m":5,"15m":15,"30m":30,"1H":60,"4H":240,"1D":1440,"1W":10080}
ZONE_POLICY = {"atr_period":14,"base_body":.5,"base_width_atr":1,
               "departure_atr":1,"departure_body":.6,"plotting":"full_range"}


def resample(rows, source_tf, target_tf, cutoff, sessions):
    step, period = 60*MINUTES[source_tf],60*MINUTES[target_tf]
    bars = {b.t:b for b in closed_bars(rows,cutoff)}
    if step>=period:
        return []
    result = []
    previous = None
    for start,end in sessions:
        if end<=start or (previous is not None and start<previous):
            raise ValueError("Sessions must be chronological and non-overlapping")
        previous = end
        # Daily bars cover a full explicitly supplied session. Weekly bars
        # require a separately supplied completed calendar/week series.
        if target_tf=="1W":
            continue
        ends = [end] if target_tf=="1D" else range(start+period,end+1,period)
        for close in ends:
            first = start if target_tf=="1D" else close-period
            if close>cutoff or (close-first)%step:
                continue
            parts = [bars.get(t) for t in range(first+step,close+1,step)]
            if not parts or any(b is None for b in parts):
                continue
            volume = None if any(b.volume is None for b in parts) else sum(b.volume for b in parts)
            result.append({"t":close,"open":parts[0].open,"high":max(b.high for b in parts),
                           "low":min(b.low for b in parts),"close":parts[-1].close,"volume":volume})
    return result


def discover(result, bars, *, lookback, minimum_clearance, indicator_gate):
    if lookback < 1:
        raise ValueError("Discovery lookback must be positive")
    if not bars or not result.get("evidence"):
        return None
    frame = result["evidence"].get(result["profile"][-1],{})
    closed = bars[-lookback:]
    bias = {"BULLISH":1,"BEARISH":-1}.get(result.get("bias"))
    for kind, broken, pivot in reversed(frame.get("internal",{}).get("events",[])):
        if kind not in ("MSS","CHoCH") or pivot.side!=bias or broken<closed[0].t:
            continue
        for row in reversed(frame.get("zones",[])):
            z = Zone(**row["zone"])
            if not row["active"] or z.side!=bias or bias*(pivot.price-z.distal)<=0:
                continue
            visits = [b for b in closed if z.confirmed<b.t<broken and
                      b.low<=z.high and b.high>=z.low and bias*(b.close-pivot.price)<=0]
            if visits:
                return {"side":bias,"zone":asdict(z),"visit":visits[-1].t,"level":pivot.price,
                        "minimum_clearance":minimum_clearance,"indicator_gate":indicator_gate}
    return None


def candle_chart(bars, filename, label):
    from PIL import Image, ImageDraw

    bars = bars[-180:]
    if not bars:
        return None
    lo,hi = min(b.low for b in bars),max(b.high for b in bars)
    spread = hi-lo or max(abs(hi)*.001,1)
    lo,hi = lo-.06*spread,hi+.06*spread
    width,height = 1100,620
    plot = [48,64,988,552]
    x0,y0,x1,y1 = plot
    image = Image.new("RGB",(width,height),"#101826")
    d = ImageDraw.Draw(image)
    d.text((48,23),label,fill="#e7eef8")
    def y(p):
        return round(y1-(p-lo)/(hi-lo)*(y1-y0))
    axis = [(lo+(hi-lo)*i/4,y(lo+(hi-lo)*i/4)) for i in range(5)]
    for price,py in axis:
        d.line((x0,py,x1,py),fill="#29374a")
        d.text((x1+10,py-6),f"{price:.2f}",fill="#acb8c8")
    coordinates = []
    for i,b in enumerate(bars):
        x = x0+round((i+.5)*(x1-x0)/len(bars))
        coordinates.append([b.t,x])
        color = "#2dd4a0" if b.close>=b.open else "#fb7185"
        half = max(1,min(6,(x1-x0)//(3*len(bars))))
        d.line((x,y(b.high),x,y(b.low)),fill=color)
        d.rectangle((x-half,min(y(b.open),y(b.close)),x+half,max(y(b.open),y(b.close))),fill=color)
    for i in sorted({0,len(bars)//2,len(bars)-1}):
        stamp = datetime.fromtimestamp(bars[i].t,timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        d.text((min(coordinates[i][1],x1-110),y1+18),stamp,fill="#acb8c8")
    image.save(filename)
    return {"plot":plot,"time_axis":coordinates,"price_axis":axis}


def read_csv(config):
    with Path(config["file"]).open(newline="",encoding="utf-8-sig") as stream:
        rows = []
        for row in DictReader(stream):
            raw = row[config.get("time_column","t")]
            if raw.isdecimal():
                timestamp = int(raw)
            else:
                stamp = datetime.fromisoformat(raw)
                if stamp.tzinfo is None:
                    if not config.get("timezone"):
                        raise ValueError("Naive CSV timestamp requires timezone")
                    stamp = stamp.replace(tzinfo=ZoneInfo(config["timezone"]))
                timestamp = int(stamp.timestamp())
            timestamp += config.get("close_offset_seconds",0)
            values = {name:float(row[name]) for name in ("open","high","low","close")}
            if row.get("volume") not in (None,""):
                values["volume"] = float(row["volume"])
            rows.append({"t":timestamp,**values})
        return rows


def run(data, output, analyze):
    cutoff = data["as_of"]
    requested = data.get("plans") or {k:{"timeframes":v} for k,v in data.get("signal_profiles",PROFILES).items()}
    frames = {tf:list(rows) for tf,rows in data.get("ohlc",{}).items()}
    for tf, config in data.get("csv",{}).items():
        if tf in frames:
            raise ValueError(f"Duplicate OHLC inputs for {tf}")
        frames[tf] = read_csv(config)
    source = data.get("source_timeframe")
    if source and source in frames and data.get("sessions"):
        for tf in {tf for p in requested.values() for tf in p["timeframes"]}:
            if tf not in frames and tf in MINUTES:
                rows = resample(frames[source],source,tf,cutoff,data["sessions"])
                if rows:
                    frames[tf] = rows
    if data.get("auto_zone_policy",True):
        policy = {tf:dict(ZONE_POLICY) for tf in frames
                  if tf not in data.get("zones",{}) and tf not in data.get("atp_zone_settings",{})}
        policy.update(data.get("zone_policy",{}))
    else:
        policy = data.get("zone_policy",{})
    inputs = {**data,"ohlc":frames,"zone_policy":policy}
    plans = {}
    summaries = {}
    for name, config in requested.items():
        cfg = {**inputs,**config}
        cfg.pop("plans",None)
        preliminary = analyze(cfg)
        tf = config["timeframes"][-1]
        bars = closed_bars(frames.get(tf,[]),cutoff)
        if not cfg.get("setup"):
            setup = discover(preliminary,bars,lookback=data.get("discovery_bars",48),
                             minimum_clearance=data.get("minimum_clearance"),
                             indicator_gate=data.get("indicator_gates",{}).get(name,{}))
            if setup is not None:
                cfg["setup"] = setup
        plans[name] = {**config,"setup":cfg.get("setup")}
        summaries[name] = analyze(cfg)
    root = Path(output)
    root.mkdir(parents=True,exist_ok=True)
    charts = {}
    for tf, rows in frames.items():
        if tf not in MINUTES:
            continue
        path = root/(tf+".png")
        coordinate_spec = candle_chart(closed_bars(rows,cutoff),path,f"{data.get('instrument','OHLC')} | {tf}")
        if coordinate_spec:
            charts[tf] = {"file":str(path),"coordinates":coordinate_spec}
    return {"charts":charts,"analysis":summaries,
            "signals":validate_signals(scan({**inputs,"plans":plans},analyze))}
