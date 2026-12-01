"""Count which discover()/analyze() condition removes candidates, at sampled cutoffs (diagnostic only)."""
import argparse
import json
from collections import Counter
from pathlib import Path

from a1_replay import load_1m, sessions_from, frames_for, ZONE_POLICY, PROFILES, analyze, closed_bars


def funnel(rows, profile_name, start, stride, lookback):
    profile = PROFILES[profile_name]
    sessions = sessions_from(rows)
    frames = frames_for(rows,sessions,profile)
    tf = profile[-1]
    policy = {k:dict(ZONE_POLICY) for k in frames}
    c = Counter()
    for cutoff in [b["t"] for b in frames[tf]][start::stride]:
        ohlc = {k:[b for b in v if b["t"]<=cutoff][-lookback:] for k,v in frames.items() if k!="1m"}
        r = analyze({"as_of":cutoff,"timeframes":list(profile),"ohlc":ohlc,"zone_policy":policy})
        c["cutoffs"] += 1
        bias = {"BULLISH":1,"BEARISH":-1}.get(r.get("bias"))
        c["bias="+str(r.get("bias"))] += 1
        frame = r["evidence"].get(tf,{})
        closed = closed_bars(ohlc[tf],cutoff)[-48:]
        events = [(k,t,p) for k,t,p in frame.get("internal",{}).get("events",[]) if k in ("MSS","CHoCH")]
        recent = [e for e in events if e[1]>=closed[0].t]
        zones = [z for z in frame.get("zones",[]) if z["active"]]
        c["has_recent_MSS_or_CHoCH(any side)"] += bool(recent)
        c["has_active_zone(any side)"] += bool(zones)
        if bias is None:
            continue
        aligned = [e for e in recent if e[2].side==bias]
        c["bias_set & recent shift with bias"] += bool(aligned)
        same = [z for z in zones if z["zone"]["side"]==bias]
        c["bias_set & active same-side zone"] += bool(same)
        ok = False
        for k,broken,pivot in aligned:
            for row in same:
                z = row["zone"]
                distal = z["low"] if bias==1 else z["high"]
                if bias*(pivot.price-distal)<=0:
                    continue
                c["pair: shift beyond zone distal"] += 1
                visits = [b for b in closed if z["confirmed"]<b.t<broken and b.low<=z["high"] and b.high>=z["low"]
                          and bias*(b.close-pivot.price)<=0]
                if visits:
                    ok = True
        c["discover() would return a setup"] += ok
    return c


def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv",type=Path); p.add_argument("--profile",default="INTRADAY")
    p.add_argument("--start",type=int,default=150); p.add_argument("--stride",type=int,default=10)
    p.add_argument("--lookback",type=int,default=400)
    a = p.parse_args()
    print(json.dumps(funnel(load_1m(a.csv),a.profile,a.start,a.stride,a.lookback),indent=1))


if __name__=="__main__":
    main()
