"""Walk-forward A1 replay on 1-minute OHLC using the plugin's own engine (no new trading rules).

At every closed execution-timeframe bar the engine sees only bars closed at that cutoff
(1m rows are aggregated by the plugin's session-anchored resampler; unfinished tails omitted).
discover() proposes a frozen setup; analyze() evaluates pullback -> closed break -> later
closed retest. Owner settings that are unknown are NOT invented:
  * minimum_clearance = 0 (any measured clearance passes; clearance is reported per setup)
  * indicator gate = forced PASS and labelled NOT_EVALUATED (RSI divergence setting unknown)
Outcome tracking after the confirmed entry (entry = retest close, as the engine records it)
uses only the engine's own structural stop and first target (the first opposing-zone level, or
the owner's 1:3 target when no opposing zone lies ahead), walking 1m bars forward: which is
touched first. No time-of-day exit, no R:R filter, no position sizing.
Data stays outside this repository; pass file paths on the command line.
"""
import argparse
import gzip
import csv
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]/"skills"/"amw-a1-chart-analysis"/"scripts"
sys.path.insert(0,str(SKILL))

from analyze import analyze  # noqa: E402
from market import closed_bars  # noqa: E402
from ohlc_pipeline import discover, resample, ZONE_POLICY, MINUTES  # noqa: E402
from signals import PROFILES  # noqa: E402
from technical import rsi_samples  # noqa: E402

IST = timezone(timedelta(hours=5,minutes=30))
NEUTRAL_GATE_NOTE = "NOT_EVALUATED (owner RSI-divergence setting unknown; forced PASS for structural replay)"


def load_1m(path):
    """Rows keyed by bar CLOSE time (bar start + 60 s). Accepts csv/csv.gz with IST timestamps."""
    opener = gzip.open if str(path).endswith(".gz") else open
    rows = {}
    with opener(path,"rt") as f:
        for r in csv.DictReader(f):
            ts = r["timestamp"].replace("T"," ")[:19]
            start = datetime.strptime(ts,"%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
            t = int(start.timestamp())+60
            rows[t] = {"t":t,"open":float(r["open"]),"high":float(r["high"]),"low":float(r["low"]),
                       "close":float(r["close"]),"volume":None}
    return [rows[t] for t in sorted(rows)]


def sessions_from(rows, full=375):
    """NSE cash session 09:15-15:30 IST, only for dates with a complete set of 1m bars."""
    days = {}
    for r in rows:
        d = datetime.fromtimestamp(r["t"]-60,IST).date()
        days.setdefault(d,[]).append(r)
    out = []
    for d,rs in sorted(days.items()):
        if len(rs)!=full:
            continue
        open_ = int(datetime(d.year,d.month,d.day,9,15,tzinfo=IST).timestamp())
        out.append([open_,open_+full*60])
    return out


def frames_for(rows, sessions, timeframes):
    last = sessions[-1][1]
    keep = {s for s in range(len(sessions))}
    valid = {r["t"] for r in rows if any(a<r["t"]<=b for a,b in sessions)}
    base = [r for r in rows if r["t"] in valid]
    frames = {"1m":base}
    for tf in timeframes:
        if tf!="1m" and tf in MINUTES and tf!="1W":
            frames[tf] = resample(base,"1m",tf,last,sessions)
    del keep
    return frames


def replay(rows, *, instrument, profile_name, start_index, lookback, stride, progress=None, zone_options=None):
    profile = PROFILES[profile_name]
    sessions = sessions_from(rows)
    frames = frames_for(rows,sessions,profile)
    exec_tf = profile[-1]
    exec_bars = frames[exec_tf]
    samples = {"15m":rsi_samples(closed_bars(frames["15m"],sessions[-1][1]),14)} if "15m" in frames else {}
    policy = {tf:{**ZONE_POLICY,**(zone_options or {})} for tf in frames}
    gate_template = {"status":"PASS"}
    setups = {}
    cutoffs = [b["t"] for b in exec_bars][start_index::stride]
    started = time.time()
    for n,cutoff in enumerate(cutoffs):
        # Bounded history per timeframe (chart window); bars after the cutoff are never passed.
        ohlc = {}
        for tf,bars in frames.items():
            if tf=="1m":
                continue
            closed = [b for b in bars if b["t"]<=cutoff]
            ohlc[tf] = closed[-lookback:]
        data = {"instrument":instrument,"as_of":cutoff,"profile":profile_name.lower(),
                "timeframes":list(profile),"ohlc":ohlc,"zone_policy":policy,
                "indicators":{k:[s for s in v if s.get("known",s["t"])<=cutoff] for k,v in samples.items()}}
        if progress and n%progress==0:
            print(f"{instrument} {profile_name} {n}/{len(cutoffs)} setups={len(setups)} "
                  f"confirmed={sum('confirmed' in s for s in setups.values())} {time.time()-started:.0f}s",flush=True)
        prelim = analyze(data)
        closed_exec = closed_bars(ohlc.get(exec_tf,[]),cutoff)
        gate = dict(gate_template)
        setup = discover(prelim,closed_exec,lookback=48,minimum_clearance=0.0,indicator_gate=gate)
        if setup is None:
            continue
        setup["indicator_gate"] = {"status":"PASS","known":setup["visit"]}
        key = (setup["side"],setup["zone"]["low"],setup["zone"]["high"],setup["zone"]["confirmed"],
               setup["visit"],setup["level"])
        result = analyze({**data,"setup":setup})
        record = setups.setdefault(key,{"first_seen":cutoff,"statuses":{},"setup":setup})
        record["statuses"].setdefault(result["status"],cutoff)
        if result["status"]=="SETUP_CONFIRMED" and "confirmed" not in record:
            plan = result["trade_plan"] or {}
            # No look-ahead: the engine's own signal bar must be the bar closed at this cutoff.
            if result["signal_at"]!=cutoff:
                raise RuntimeError(f"Engine signal {result['signal_at']} differs from replay cutoff {cutoff}")
            record["confirmed"] = {"signal_at":cutoff,"retest_at":result["retest_at"],
                                   "entry":result["entry_price"],"stop":plan.get("structural_stop"),
                                   "targets":plan.get("targets",[]),"clearance":result["clearance"],
                                   "bias":result["bias"],"break_at":result["evidence"].get("trigger_break_at"),
                                   "wave":(result.get("primary") or {}).get("pattern")}
    return setups, frames, sessions


def outcome(rows, confirmed, side):
    """Walk 1m bars strictly after the signal bar close: stop vs first opposing zone, whichever first."""
    entry,stop = confirmed["entry"],confirmed["stop"]
    t1 = confirmed["targets"][0]["price"] if confirmed["targets"] else None
    # OPPOSING_ZONE (engine's first opposing-zone level) or OWNER_RR_SETTING (1:3 when none lies ahead).
    source = confirmed["targets"][0].get("source","OPPOSING_ZONE") if confirmed["targets"] else None
    risk = side*(entry-stop) if entry is not None and stop is not None else None
    if not risk or risk<=0:
        return {"result":"NO_STRUCTURAL_RISK"}
    mfe = mae = 0.0
    for r in rows:
        if r["t"]<=confirmed["signal_at"]:
            continue
        fav = side*((r["high"] if side==1 else r["low"])-entry)/risk
        adv = side*((r["low"] if side==1 else r["high"])-entry)/risk
        mfe,mae = max(mfe,fav),min(mae,adv)
        hit_stop = (r["low"]<=stop) if side==1 else (r["high"]>=stop)
        hit_t1 = t1 is not None and ((r["high"]>=t1) if side==1 else (r["low"]<=t1))
        if hit_stop and hit_t1:
            return {"result":"AMBIGUOUS_SAME_1M_BAR","at":r["t"],"mfe_r":mfe,"mae_r":mae,"risk":risk}
        if hit_stop:
            return {"result":"STOP_FIRST","at":r["t"],"r":-1.0,"mfe_r":mfe,"mae_r":mae,"risk":risk}
        if hit_t1:
            return {"result":"TARGET_FIRST","target_source":source,"at":r["t"],"r":side*(t1-entry)/risk,
                    "mfe_r":mfe,"mae_r":mae,"risk":risk}
    return {"result":"OPEN_AT_DATA_END","mfe_r":mfe,"mae_r":mae,"risk":risk,
            "t1_r":side*(t1-entry)/risk if t1 is not None else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv",type=Path)
    p.add_argument("--instrument",required=True)
    p.add_argument("--profile",default="INTRADAY",choices=sorted(PROFILES))
    p.add_argument("--start-index",type=int,default=150,help="first execution bar evaluated (warm-up)")
    p.add_argument("--lookback",type=int,default=400,help="closed bars per timeframe passed to the engine")
    p.add_argument("--stride",type=int,default=1)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--zone-option",action="append",default=[],metavar="KEY=VALUE",
                   help="zone-policy option, e.g. max_base_candles=5 (JSON value)")
    a = p.parse_args()
    rows = load_1m(a.csv)
    zone_options = {k:json.loads(v) for k,v in (o.split("=",1) for o in a.zone_option)}
    setups,frames,sessions = replay(rows,instrument=a.instrument,profile_name=a.profile,start_index=a.start_index,
                                    lookback=a.lookback,stride=a.stride,progress=200,zone_options=zone_options)
    records = []
    for key,s in setups.items():
        side = key[0]
        rec = {"side":"LONG" if side==1 else "SHORT","zone":[key[1],key[2]],"zone_confirmed":key[3],"visit":key[4],
               "level":key[5],"first_seen":s["first_seen"],"statuses":s["statuses"]}
        if "confirmed" in s:
            rec["confirmed"] = s["confirmed"]
            rec["outcome"] = outcome(rows,s["confirmed"],side)
        records.append(rec)
    meta = {"instrument":a.instrument,"profile":a.profile,"timeframes":PROFILES[a.profile],
            "sessions":len(sessions),"first_session":datetime.fromtimestamp(sessions[0][0],IST).isoformat(),
            "last_session":datetime.fromtimestamp(sessions[-1][0],IST).isoformat(),
            "bars":{tf:len(v) for tf,v in frames.items()},"lookback":a.lookback,"start_index":a.start_index,
            "stride":a.stride,"zone_options":zone_options,"minimum_clearance":0.0,"indicator_gate":NEUTRAL_GATE_NOTE,
            "engine":"amw-a1-chart-analysis scripts (analyze, discover, resample, ZONE_POLICY)"}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps({"meta":meta,"setups":records},indent=1,default=str))
    print(json.dumps(meta))


if __name__=="__main__":
    main()
