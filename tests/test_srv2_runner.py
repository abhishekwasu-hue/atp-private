"""SRV2 P1c (owner 18 Nov): the bot's schedule inside ATP's worker (`atp_private.srv2.runner.tick`) keeps Trade's cron timing - the bot
every minute at :30 from 09:15 to 16:29 IST on weekdays, the exit monitor every 15 s (5 s while a trade is open), the engine once per
5M close after the final grace and retried every 5 s until the bar is stored or 120 s have passed."""
import pandas as pd
import pytest

from atp_private.srv2 import host
from atp_private.srv2 import runner as R


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(R, "_state", {"bot_minute": None, "monitor_last": None, "engine": {}})
    yield


def calls():
    seen = []
    return seen, {"engine": lambda now, cal: (seen.append(("engine", now)) or True),
                  "bot": lambda: seen.append(("bot", None)),
                  "exits": lambda: seen.append(("exits", None))}


def t(s):
    return pd.Timestamp(s)


def test_the_bot_runs_once_a_minute_at_thirty_seconds_in_market_hours():
    seen, run = calls()
    R.tick(t("2026-11-12 10:00:10"), run=run)
    assert ("bot", None) not in seen                                       # before :30
    R.tick(t("2026-11-12 10:00:31"), run=run)
    R.tick(t("2026-11-12 10:00:45"), run=run)
    assert seen.count(("bot", None)) == 1                                  # once in the minute
    R.tick(t("2026-11-12 10:01:30"), run=run)
    assert seen.count(("bot", None)) == 2


def test_nothing_runs_on_a_weekend_or_outside_the_window():
    seen, run = calls()
    R.tick(t("2026-11-14 10:00:40"), run=run)                              # a Saturday
    R.tick(t("2026-11-12 16:31:00"), run=run)                              # after 16:29
    R.tick(t("2026-11-12 09:14:40"), run=run)                              # before 09:15 (the engine window is open: only it runs)
    assert [k for k, _ in seen] == ["engine"]


def test_the_exit_monitor_runs_every_five_seconds_here():
    seen, run = calls()
    for sec in (0, 2, 5, 9, 10):
        R.tick(t(f"2026-11-12 11:00:{sec:02d}"), run=run)
    assert seen.count(("exits", None)) == 3                                # at 0, 5 and 10


def test_the_engine_is_tried_once_per_close_and_retried_every_five_seconds(monkeypatch):
    tries = []
    monkeypatch.setattr(R, "engine_close", lambda close, syms, cal=None: tries.append(close) or [])
    from atp_private.trade_engine.scripts import engine_resident as ER
    monkeypatch.setattr(R, "_private", lambda: (ER, None, None))
    monkeypatch.setattr(ER, "read_symbols", lambda prev=None: ["NIFTY"])
    grace = ER.start_after_s()
    close = t("2026-11-12 10:05:00")
    assert R.engine_due(close + pd.Timedelta(seconds=grace - 1)) is False  # the bar is not final yet
    assert R.engine_due(close + pd.Timedelta(seconds=grace)) is True
    assert R.engine_due(close + pd.Timedelta(seconds=grace + 2)) is False  # retry gap
    assert R.engine_due(close + pd.Timedelta(seconds=grace + 5)) is True
    assert R.engine_due(close + pd.Timedelta(seconds=ER.GIVE_UP_AFTER_S)) is False   # given up: the next close catches up
    assert tries == [close, close]


def test_a_failing_part_never_stops_the_others():
    seen = []

    def boom():
        raise RuntimeError("x")
    run = {"engine": lambda now, cal: False, "bot": boom, "exits": lambda: seen.append("exits")}
    assert R.tick(t("2026-11-12 10:00:40"), run=run) == ["exits"] and seen == ["exits"]


def test_the_bots_cycle_reads_each_symbols_switch(tmp_path, monkeypatch):
    from atp_private.trade_engine import config as C
    monkeypatch.setattr(C, "DB_PATH", str(tmp_path / "historical_data.db"))
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PAPER_DATA_DIR", str(tmp_path / "paper"))
    monkeypatch.setenv("ENGINE_SIGNAL_DB", str(tmp_path / "engine_signals.db"))
    host.reset()
    host.register(settings=lambda strategy, symbol: None, token=lambda: None, send=lambda *a: True)
    host.install()
    monkeypatch.setattr(R, "_installed", False)
    from atp_private.trade_engine import database as DB
    from atp_private.trade_engine import process_lock as PL
    monkeypatch.setattr(DB, "DB_PATH", str(tmp_path / "historical_data.db"))
    monkeypatch.setattr(DB, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(PL, "DATA_DIR", str(tmp_path))
    try:
        assert R.bot_cycle() == ["no Upstox token"]                        # no login => nothing, one plain message
        host.register(token=lambda: "tok")
        out = R.bot_cycle()
        assert out[1].startswith("BANKNIFTY: बंद आहे") and out[2].startswith("SENSEX: बंद आहे")   # symbol_enabled default: NIFTY only
    finally:
        host.reset()
        host.uninstall()


def test_the_drive_backup_stand_in_keeps_trades_ok_message_shape(tmp_path, monkeypatch, caplog):
    """Owner VPS log 25 Nov: database.run_auto_backup_if_due unpacks `ok, _msg = upload_to_google_drive(...)`; the stand-in returned
    a bare None, so every bot cycle logged a TypeError as an ERROR. It now says "not uploaded" in Trade's own (ok, message) shape."""
    from atp_private.srv2.io import upstox_api as U
    ok, msg = U.upload_to_google_drive(b"x", "f.db")
    assert ok is False and msg
    host.reset()
    host.install()
    from atp_private.trade_engine import database as DB
    monkeypatch.setattr(DB, "_AUTO_BACKUP_MARKER", str(tmp_path / ".last_auto_backup"))
    monkeypatch.setattr(DB, "get_db_backup_bytes", lambda: b"db")
    with caplog.at_level("ERROR"):
        assert DB.run_auto_backup_if_due() is False
    assert not [r for r in caplog.records if "run_auto_backup_if_due" in r.getMessage()]
    assert not (tmp_path / ".last_auto_backup").exists()                 # nothing uploaded => not marked done


def test_the_days_alive_line_goes_once_its_state_is_kept_in_the_bots_folder(tmp_path, monkeypatch):
    """Owner 1 Dec ("bot sending repeated messages"): the state sat next to the installed code, could not be saved, and the
    "Bot chalu" line went out at every close. It now lives in the bot's own folder, one file per symbol."""
    from atp_private.trade_engine import config as C
    from atp_private.trade_engine import engine_signal as ES
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    assert R.alert_path("nifty") == str(tmp_path / "engine_signal_alerts_NIFTY.json")
    sent = []
    for at in ("2030-01-08 09:50", "2030-01-08 09:55", "2030-01-08 10:00"):
        ES.alert_heartbeat(["NIFTY"], send=sent.append, state_path=R.alert_path("NIFTY"), now=at)
    assert len(sent) == 1

    calls = []

    class _ER:
        settings_of = staticmethod(lambda s: {})
        window_over = staticmethod(lambda close, syms, st: False)
        due = staticmethod(lambda s, close, a, b: True)

    class _ESR:
        @staticmethod
        def main(argv, **kw):
            calls.append((argv[-1], kw.get("alert_path")))

    monkeypatch.setattr(R, "_private", lambda: (_ER, _ESR, None))
    R.engine_close(pd.Timestamp("2030-01-08 09:55"), ["NIFTY", "BANKNIFTY"])
    assert sorted(calls) == [("BANKNIFTY", str(tmp_path / "engine_signal_alerts_BANKNIFTY.json")),
                             ("NIFTY", str(tmp_path / "engine_signal_alerts_NIFTY.json"))]


def test_owner_2_dec_the_end_of_day_message_goes_once_per_trading_day(tmp_path, monkeypatch):
    """Trade's eod_digest (its 15:45 cron line) from the runner: once on a trading day inside DIGEST_WINDOW, AS IS, with the
    WATCH / engine parts read from the runner's per-symbol alert files; never twice (a marker in the bot's folder); never on a
    weekend."""
    from atp_private.trade_engine import config as C
    from atp_private.trade_engine import eod_digest as ED
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(R, "_private", lambda: None)
    monkeypatch.setattr(R, "ER_symbols", lambda: ["NIFTY", "BANKNIFTY"])
    sent = []

    def send_digest(day, send=None, **kw):
        sent.append((day, kw["symbols"], sorted(kw)))
        return True, "text"
    monkeypatch.setattr(ED, "send_digest", send_digest)
    assert R.tick(t("2030-01-08 15:44:00"), run={"engine": lambda *a: False, "bot": lambda: None, "exits": lambda: None,
                                                  "digest": R.eod_digest_step}) == ["exits"]                  # not yet
    assert R.eod_digest_step(t("2030-01-08 15:46:00")) is True
    assert R.eod_digest_step(t("2030-01-08 16:10:00")) is False                                        # once a day
    assert sent == [("2030-01-08", ["NIFTY", "BANKNIFTY"], ["engine_fn", "symbols", "watch_fn"])]
    assert R.eod_digest_step(t("2030-01-12 15:46:00")) is False and len(sent) == 1                     # a Saturday


def test_the_digest_reads_each_symbols_alert_file(tmp_path, monkeypatch):
    import json as _json

    from atp_private.trade_engine import config as C
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    for sym, model in (("NIFTY", "E1"), ("BANKNIFTY", "E3")):
        with open(R.alert_path(sym), "w", encoding="utf-8") as f:
            _json.dump({"_watch": {"_day": "2030-01-08", f"{sym}|v1|{model}": True}}, f)
    watch, _engine = R.digest_parts(["NIFTY", "BANKNIFTY"])
    assert watch("2030-01-08") == {"NIFTY": ["E1"], "BANKNIFTY": ["E3"]}


def test_owner_2_dec_one_area_visit_message_per_visit_its_state_kept_in_the_bots_folder(tmp_path, monkeypatch):
    """Owner 2 Dec ("Message khuup yetat"): the area-visit state sat next to the installed code, could not be saved, and each
    open visit went out again as a NEW message at every close. Now one message per visit, silent edits after, one file per
    symbol in the bot's folder; the digest's visit line reads them all."""
    from atp_private.trade_engine import config as C
    from atp_private.trade_engine.bots_common import area_alert as AA
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    sent, edited = [], []
    monkeypatch.setattr(AA, "on_bar", lambda s, armed, settings=None, path=None, _f=AA.on_bar: _f(
        s, armed, settings=settings, path=path, now=pd.Timestamp("2030-01-08 14:30"),
        send=lambda txt: sent.append(txt) or len(sent), edit=lambda mid, txt: edited.append(mid)))

    class _ESR:
        class ES:
            ENGINE3_SETTINGS_KEY = "engine"
    fn = R.area_alert_fn(_ESR, settings_fn=lambda sym: {})
    visit = {"visit_id": "a1@2030-01-08 09:15", "direction": 1, "lo": 100, "hi": 110, "tf": "1H", "visit_start": "2030-01-08 09:15",
             "models": {"E1": {"status": "waiting"}}}
    fn("NIFTY", [visit])
    fn("NIFTY", [visit])                                                 # the next close: same visit, no new message
    fn("NIFTY", [{**visit, "models": {"E1": {"status": "passed"}}}])     # a change: an edit, no sound
    fn("BANKNIFTY", [{**visit, "visit_id": "b1@2030-01-08 10:00"}])
    assert len(sent) == 2 and edited == [1]
    assert R.area_path("nifty") == str(tmp_path / "area_visits_NIFTY.json")
    assert (tmp_path / "area_visits_NIFTY.json").exists() and (tmp_path / "area_visits_BANKNIFTY.json").exists()
    assert R.area_day_counts(["NIFTY", "BANKNIFTY"])(day="2030-01-08") == {"visits": 2, "cards": 0, "no_entry": 2}


def test_the_engine_run_gets_the_area_alert_with_the_bots_folder(tmp_path, monkeypatch):
    from atp_private.trade_engine import config as C
    monkeypatch.setattr(C, "DATA_DIR", str(tmp_path))
    got = []

    class _ER:
        settings_of = staticmethod(lambda s: {})
        window_over = staticmethod(lambda close, syms, st: False)
        due = staticmethod(lambda s, close, a, b: True)

    class _ESR:
        @staticmethod
        def main(argv, **kw):
            got.append(callable(kw.get("area_fn")))

    monkeypatch.setattr(R, "_private", lambda: (_ER, _ESR, None))
    R.engine_close(pd.Timestamp("2030-01-08 09:55"), ["NIFTY"])
    assert got == [True]
