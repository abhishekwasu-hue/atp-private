"""Owner 26 Nov ("Ho, kar"): the Telegram service's manual sweep and its /status /positions /help commands import paper.manual /
paper.commands (Trade's, copied from the snapshot commit). Before, every poll logged "manual sweep: ImportError: cannot import name
'manual'" (owner VPS log) and the commands could not answer."""
import datetime as dt
import os
from types import SimpleNamespace as NS

import pytest

from atp_private import adapters
from atp_private.srv2 import host
from atp_private.srv2 import runner as R

CAL = NS(holidays=[dt.date(2026, 12, 25)], early_closes=[], regular_open=dt.time(9, 15))


@pytest.fixture(autouse=True)
def installed(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_APPROVER_IDS", "42")
    adapters.install()
    host.reset()
    host.install()
    host.register(token=lambda: None, settings=lambda k, s: {}, send=lambda *a, **k: True)
    R._private()
    yield
    host.reset()


def test_the_manual_sweep_imports_and_runs_without_an_error(capsys):
    from atp_private.adapters import trade_config as C
    from atp_private.trade_engine.vision import telegram_bot as TB
    with C.use_calendar(CAL):
        assert TB._manual_sweep(send=lambda *a, **k: None) == []
    assert "manual sweep" not in capsys.readouterr().out


@pytest.mark.parametrize("cmd", ["/status", "/positions", "/help"])
def test_the_telegram_commands_answer(cmd):
    from atp_private.adapters import trade_config as C
    from atp_private.trade_engine.vision import telegram_bot as TB
    sent = []
    with C.use_calendar(CAL):
        ok, what = TB.handle_command(cmd, {"id": 42}, {"id": 42}, send=sent.append)
    assert ok is True and what == cmd.lstrip("/") and sent and sent[0].strip()


def test_the_three_modules_are_recorded_as_copied_from_the_snapshot_commit():
    import json
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "atp_private", "trade_engine", "IMPORT_MANIFEST.json"), encoding="utf-8") as f:
        man = json.load(f)
    assert man["added_later"]["srv2_paper_commands"]["modules"] == ["paper/manual.py", "paper/commands.py", "paper/today_view.py"]
