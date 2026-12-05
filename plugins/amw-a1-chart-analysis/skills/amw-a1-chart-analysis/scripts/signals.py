"""Produce research signals; only a trusted external system can attest execution."""
from hashlib import sha256
import json
from pathlib import Path

STRATEGY_VERSION = "0.21.0"            # the same string as "strategy_version" below (test_release)


PROFILES = {
    "SCALPING": ("15m","5m","1m"),
    "INTRADAY": ("1H","15m","5m"),
    "SHORT_SWING": ("1D","4H","1H"),
    "SWING": ("1W","4H","1H"),
    "POSITIONAL": ("1W","1D","4H"),
}
GATES = ("fresh_ohlc","risk_sizing","margin","daily_loss","position_count",
         "duplicate_position","correlated_exposure","session","connectivity","kill_switch")
SCHEMA = Path(__file__).resolve().parents[1]/"references"/"signal.schema.json"


def identifier(*parts):
    return sha256(json.dumps(parts,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()[:24]


def candidates(result):
    frame = result.get("evidence",{}).get(result["profile"][-1],{})
    structure = frame.get("internal",{})
    for label, at, pivot in structure.get("events",[]):
        yield ({"BOS":"BOS_CONTINUATION_RETEST","MSS":"MSS_REVERSAL_RETEST",
                "CHoCH":"CHOCH_REVERSAL_RETEST"}[label],pivot.side,at,pivot.price)
    for event in frame.get("liquidity",{}).get("sweeps",[]):
        yield ("LIQUIDITY_SWEEP_REVERSAL",-event["side"],event["at"],event["pivot"].price)
    for area in result.get("reversal_areas",[]):
        yield ("FIBONACCI_CLUSTER_REACTION",area["side"],None,area["invalidation"])
    primary = result.get("primary") or {}
    wave = str(primary.get("current_wave") or "").upper()
    wave_types = {"2":"WAVE_3_CONTINUATION","4":"WAVE_5_CONTINUATION",
                  "B":"WAVE_C_CONTINUATION","C":"WAVE_C_REVERSAL","5":"WAVE_5_REVERSAL"}
    side = {"BULLISH":1,"BEARISH":-1}.get(primary.get("next_bias"))
    if side and wave in wave_types:
        yield (wave_types[wave],side,primary.get("detected_at"),primary.get("invalidation"))


def to_signal(dataset, result, name, candidate=None):
    plan = result.get("trade_plan") if candidate is None else None
    evidence = result.get("evidence",{})
    cutoff = result["as_of"]
    tf = result["profile"]
    setup = dataset.get("setup") if plan else None
    side = plan["side"] if plan else candidate[1] if candidate else None
    kind = "AMW_A1_PULLBACK" if plan else candidate[0] if candidate else "STRUCTURE_REVIEW"
    source_at = setup["visit"] if setup else candidate[2] if candidate else None
    level = plan["trigger"] if plan else candidate[3] if candidate else None
    zone = result.get("support") if plan else None
    stop = plan["structural_stop"] if plan else None
    entry = plan["entry"] if plan else None
    targets = plan["targets"] if plan else []
    expires = setup.get("expires_at") if setup else None
    reached = source_at is not None and source_at<=cutoff and any(
        row["t"]==source_at and zone["low"]<=row["high"] and zone["high"]>=row["low"]
        for row in dataset.get("ohlc",{}).get(tf[-1],[])) if zone and cutoff is not None else False
    lifecycle = ["IDENTIFIED"]
    state = "IDENTIFIED"
    if setup:
        lifecycle.append("WAITING_FOR_ZONE")
        if reached:
            lifecycle.extend(["ZONE_REACHED","WAITING_FOR_TRIGGER"])
            if evidence.get("trigger_break_at") is not None:
                lifecycle.extend(["TRIGGER_CONFIRMED","WAITING_FOR_RETEST"])
                if result["status"]=="SETUP_CONFIRMED":
                    lifecycle.append("ENTRY_CONFIRMED")
        state = lifecycle[-1]
        if result["status"]=="INVALIDATED":
            state = "INVALIDATED"
        elif expires is not None and cutoff>=expires:
            state = "EXPIRED"
        if state!=lifecycle[-1]:
            lifecycle.append(state)
    risk = side*(entry-stop) if entry is not None and stop is not None and side else None
    minimum = dataset.get("minimum_reward_risk")
    # R:R is the user's setting. Unset: reported as NOT_SET and never blocks (OWNER_RULES C.3).
    # Owner decision (1 Dec): a trade with no opposing target stands on its stop loss; R:R is not applicable.
    no_target = bool(plan) and not targets
    rr_valid = True if minimum is None or no_target else bool(targets and minimum>0 and targets[0]["reward_risk"]>=minimum)
    missing = [t for t in tf if t not in evidence]
    missing += ["OHLC"] if result.get("screenshot") else []
    gates = {key:"UNVERIFIED_EXTERNAL" for key in GATES}
    gates.update({"closed_confirmation":state=="ENTRY_CONFIRMED",
                  "positive_structural_risk":risk is not None and risk>0,
                  "minimum_reward_risk":"NOT_SET" if minimum is None else "NO_TARGET" if no_target else rr_valid,"unexpired":expires is not None and cutoff<expires})
    blocking = ["Trusted external execution and account attestations unavailable"]
    if state!="ENTRY_CONFIRMED":
        blocking.append("Pullback, closed break and retest are not fully qualified")
    if not rr_valid:
        blocking.append("First opposing target does not establish configured reward/risk")
    if missing:
        blocking.append("Missing data: "+", ".join(missing))
    primary = result.get("primary") or {}
    alternate = result.get("alternate") or {}
    bias = result.get("bias")
    counter = (side==1 and bias=="BEARISH") or (side==-1 and bias=="BULLISH")
    if counter:
        blocking.append("Counter-trend confirmation required")
    return {
        "schema_version":"2.0","strategy":"AMW_A1","strategy_version":"0.21.0",
        "signal_id":identifier(result.get("instrument"),result.get("exchange"),dataset.get("instrument_type"),
                               name,tf,side,kind,source_at,level,stop,zone),
        "instrument":result.get("instrument"),"exchange":result.get("exchange"),
        "instrument_type":dataset.get("instrument_type"),"timestamp":cutoff,
        "trade_category":name,"direction":{1:"LONG",-1:"SHORT"}.get(side),"setup_type":kind,
        "classification":"COUNTER_TREND" if counter else
                         "TREND_REVERSAL" if "REVERSAL" in kind else
                         "BREAKOUT_RETEST" if "RETEST" in kind else
                         "CORRECTIVE_WAVE" if kind=="WAVE_C_CONTINUATION" else "TREND_CONTINUATION",
        "timeframes":{"context":list(tf[:-2]),"setup":tf[-2] if len(tf)>1 else None,"execution":tf[-1]},
        "wave_degree":primary.get("degree"),"current_wave":primary.get("current_wave"),
        "primary_count":primary.get("pattern"),"alternate_count":alternate.get("pattern"),
        "parent_zone":next((row["zone"] for row in result.get("refinement",[])
                            if zone and row["execution_refinement"] and
                            row["execution_refinement"][1].confirmed==zone["confirmed"] and
                            row["execution_refinement"][1].low==zone["low"] and
                            row["execution_refinement"][1].high==zone["high"]),None),
        "entry_zone":[zone["low"],zone["high"]] if zone else None,
        "trigger_price":level if plan else None,"reference_level":level,"retest_price":plan["retest"] if plan else None,
        "entry_reference":entry,"stop_loss":stop,"risk_points":risk,"targets":targets,
        "conditional_plan":plan.get("conditional") if plan else None,
        "record_type":"TRADE_OPPORTUNITY" if plan else "STRUCTURAL_OBSERVATION",
        "nearest_opposing_zone":result.get("nearest_opposing") if plan else None,
        "opposing_clearance":result.get("clearance") if plan else None,
        "supporting_evidence":{"event_at":source_at,"break_at":evidence.get("trigger_break_at") if plan else None,
                               "retest_at":result.get("retest_at") if plan else None},
        "conflicting_evidence":{"timeframes":bool(evidence.get("mtf",{}).get("conflict")),"counter_trend":counter},
        "confirmation_requirements":["Qualified zone visit","Closed structure break","Subsequent directional retest"],
        "signal_expiry":expires,"invalidation":stop,"status":state,"lifecycle":lifecycle,
        "grade":"REJECTED" if state in ("INVALIDATED","EXPIRED") else
                "A1" if state=="ENTRY_CONFIRMED" and bool(result.get("a1")) and rr_valid and not counter else
                "B" if state=="WAITING_FOR_RETEST" else "C",
        "risk_gates":gates,"data_quality":{"missing":missing,"source":"SCREENSHOT" if result.get("screenshot") else "OHLC"},
        "execution_eligible":False,"blocking_reasons":blocking,
        "broker_position":None
    }


def scan(dataset, analyze):
    plans = dataset.get("plans")
    if plans is None:
        plans = {label:{"timeframes":profile} for label,profile in
                 dataset.get("signal_profiles",PROFILES).items()}
        if dataset.get("setup") or dataset.get("timeframes"):
            plans = {dataset.get("trade_category","INTRADAY"):{"timeframes":dataset.get("timeframes")
                     or PROFILES.get(dataset.get("trade_category","INTRADAY"),PROFILES["INTRADAY"]),
                     "setup":dataset.get("setup")}}
    base = {k:v for k,v in dataset.items() if k not in ("plans","setup")}
    output = {}
    for name, profile in plans.items():
        inputs = base|profile
        result = analyze(inputs)
        signals = [to_signal(inputs,result,name,c) for c in candidates(result)]
        if result.get("trade_plan") or not signals:
            signals.append(to_signal(inputs,result,name))
        for signal in signals:
            allowed = dataset.get("directions","BOTH")
            if signal["direction"] is None or allowed in ("BOTH",signal["direction"]):
                output[signal["signal_id"]] = signal
    return sorted(output.values(),key=lambda s:({"A1":0,"B":1,"C":2,"REJECTED":3}[s["grade"]],
                                               -(s["supporting_evidence"]["event_at"] or 0),s["signal_id"]))


def validate_signals(signals):
    from dataclasses import asdict
    from jsonschema import Draft202012Validator
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()))
    encoded = json.loads(json.dumps(signals,default=asdict,allow_nan=False))
    for item in encoded:
        validator.validate(item)
    return encoded
