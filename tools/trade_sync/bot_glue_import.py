#!/usr/bin/env python3
"""tools/trade_sync/bot_glue_import.py - owner order SRV2 (15 + 18 Nov, "Default yes"): copy the Trade bot glue of "15M SRv2" (the
engine-signal entry path) from the same Trade commit as the engine snapshot into `atp_private/trade_engine/`, unmodified except the
import paths (the same `atp_import_rewrite.rewrite`), and list it in IMPORT_MANIFEST.json under `added_later`.

The Trade modules these files call at run time that ATP replaces (cloud_db, database, upstox_api, trading_engine, notifications,
classic_sr_reversal_trader, vision.*) are NOT copied: `atp_private.srv2.host` installs ATP's adapters for them.

    python3 tools/trade_sync/bot_glue_import.py --src <Trade checkout at the snapshot commit> --dest <atp-private checkout>
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

ENGINE_MODULES = ("trading_engine.py", "database.py", "trade_monitor.py", "order_safety.py", "entry_inflight.py", "carry_guard.py",
                  "exit_price_fallback.py", "monitor_timing.py", "charges.py", "log_setup.py", "process_lock.py", "order_execution.py",
                  "engine_service.py", "oi_analysis.py", "paper/watch.py", "mcx_contract_specs.py", "mcx_quantity_check.py",
                  "notify_policy.py", "read_cache.py", "paper/journal.py")
ENGINE_NOTE = ("owner 18 Nov (SRV2, OPEN_QUESTIONS SRV2-Q1 default A): Trade's PAPER engine for the bot's positions - open, exits "
               "(manage_open_trades) and the monitor loop - copied from the same commit with the same import rewrite; ATP's adapters for "
               "cloud_db / upstox_api / notifications / broker_factory are installed by atp_private.srv2.host")
RUNNER_MODULES = ("scripts/engine_signal_run.py", "scripts/engine_resident.py")
RUNNER_NOTE = ("owner 18 Nov (SRV2): the engine's run path (engine_signal_run.main per symbol, engine_resident's close / due / window "
               "functions) copied AS IS; atp_private.srv2.runner calls them in-process at each 5M close instead of Trade's cron")
VISION_MODULES = ("vision/gate.py", "vision/worker.py", "vision/telegram_bot.py", "vision/approval.py", "vision/notify.py", "vision/tg.py",
                  "vision/hook.py", "vision/store.py", "vision/config.py", "vision/decide.py", "vision/chart.py", "vision/images.py",
                  "vision/outcome.py", "vision/card_summary.py", "vision/signal_audit.py", "paper/card_quote.py",
                  "vision_led/situation_map.py")
VISION_NOTE = ("owner 18 Nov (SRV2 P3): Trade's Vision -> Telegram -> approval path (gate, worker, chart, card, buttons, callbacks, "
               "expiry) copied from the same commit with the same import rewrite; the bot's own Telegram bot and Anthropic key come "
               "from the worker's environment (SRV2_* in ATP's .env)")
PAPER_CMD_MODULES = ("paper/manual.py", "paper/commands.py", "paper/today_view.py")
PAPER_CMD_NOTE = ("owner 26 Nov ('Ho, kar'): the Telegram service's ✋ /paper and /status /positions /pause /resume /exit commands and its "
                  "manual sweep (telegram_bot imports paper.manual / paper.commands; without them every poll logged an ImportError) - copied "
                  "from the same commit with the same import rewrite")
EOD_MODULES = ("eod_digest.py", "eod_trade_summary.py", "pnl_reports.py", "bots_common/area_alert.py")
EOD_NOTE = ("owner 2 Dec ('market band jhalyavar sudhha analysis yet hote ... purnatah band'): Trade's ONE end-of-day message "
            "(eod_digest.py, 15:45 IST: P&L, signals, area visits, WATCH, engine, charts link) and the modules it reads, copied from "
            "the same commit with the same import rewrite; atp_private.srv2.runner sends it once per trading day")
MODULES = ("strategy.py", "paper/__init__.py", "paper/engine_entry.py", "paper/bot_hooks.py", "paper/config.py",
           "paper/lots.py", "paper/pause.py", "bots_common/gate_alert.py", "bots_common/error_once.py")
NOTE = ("owner 18 Nov (SRV2, 15M SRv2 port AS IS): the bot's engine-entry glue copied from the same commit with the same import "
        "rewrite (tools/trade_sync/bot_glue_import.py); ATP's adapters for the Trade IO modules it calls are installed by atp_private.srv2.host")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--only", help="copy one block only (its key), leaving the other blocks' files as they are")
    a = ap.parse_args(argv)
    src, dest = os.path.abspath(a.src), os.path.abspath(a.dest)
    sys.path.insert(0, src)                                               # the rewrite tools import `scripts.engine_closure` (Trade layout)
    sys.path.insert(0, os.path.join(src, "scripts"))
    import atp_import_rewrite as AIR
    from scripts import engine_closure as EC
    pkg = os.path.join(dest, "atp_private", "trade_engine")
    man_p = os.path.join(pkg, "IMPORT_MANIFEST.json")
    with open(man_p, encoding="utf-8") as f:
        man = json.load(f)
    tops = EC.top_modules(src)
    later = man.get("added_later") or {}
    if isinstance(later, dict) and "modules" in later:                    # the first block (pre-open charts) kept as is
        later = {"preopen": later}
    for key, mods, note in (("srv2_glue", MODULES, NOTE), ("srv2_engine", ENGINE_MODULES, ENGINE_NOTE),
                             ("srv2_runner", RUNNER_MODULES, RUNNER_NOTE),
                             ("srv2_vision", VISION_MODULES, VISION_NOTE),
                             ("srv2_paper_commands", PAPER_CMD_MODULES, PAPER_CMD_NOTE),
                             ("srv2_eod_digest", EOD_MODULES, EOD_NOTE)):
        if a.only and key != a.only:
            continue
        later[key] = {"note": note, "modules": _copy(src, pkg, tops, AIR, mods), "tests": []}
    man["added_later"] = later
    with open(man_p, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print("copied", {k: len(v["modules"]) for k, v in later.items()})


def _copy(src, pkg, tops, AIR, modules):
    done = []
    for rel in modules:
        with open(os.path.join(src, rel), encoding="utf-8") as f:
            text = f.read()
        out = AIR.rewrite(text, tops, src)
        p = os.path.join(pkg, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(out)
        done.append(rel)
    return done


if __name__ == "__main__":
    main()
