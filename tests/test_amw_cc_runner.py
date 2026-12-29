"""AMW-CC (owner order 15), workstream A2: the claude_code runner. A fake `runner` stands in for the Claude Code CLI (it
writes plan.json and prints the CLI's JSON result); a fake bridge thread stands in for the host bridge. The real run.read
runs unchanged with the JobClient. Made-up neutral bars and placeholder prompt files (tests/test_amw_vision.py)."""
import ast
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from atp_private.amw_vision import claude_code as cc
from atp_private.amw_vision import run
from tests.test_amw_vision import T0, answer, candles, vision_dir

AS_OF = T0 + timedelta(days=10)


def cli_json(**over):
    out = {"type": "result", "subtype": "success", "is_error": False, "result": "plan.json written", "num_turns": 7,
           "duration_ms": 61000, "session_id": "s-1", "total_cost_usd": 0.0,
           "usage": {"input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 30,
                     "cache_creation_input_tokens": 0, "service_tier": "standard"}}
    out.update(over)
    return json.dumps(out)


class FakeCLI:
    """runner(argv, cwd=, env=, timeout=) -> (exit, stdout, stderr): writes plan.json from `answers` in order."""

    def __init__(self, answers, *, stdout=None, exit_code=0, stderr="", raise_timeout=False):
        self.answers, self.stdout, self.exit_code, self.stderr = list(answers), stdout, exit_code, stderr
        self.raise_timeout, self.calls = raise_timeout, []

    def __call__(self, argv, *, cwd, env, timeout):
        self.calls.append({"argv": argv, "cwd": Path(cwd), "env": dict(env), "timeout": timeout,
                           "task": (Path(cwd) / cc.TASK).read_text(encoding="utf-8")})
        if self.raise_timeout:
            raise subprocess.TimeoutExpired(argv, timeout)
        if self.answers:
            a = self.answers.pop(0)
            if a is not None:
                (Path(cwd) / cc.ANSWER).write_text(a if isinstance(a, str) else json.dumps(a), encoding="utf-8")
        return self.exit_code, self.stdout if self.stdout is not None else cli_json(), self.stderr


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "v").mkdir()
        self.vdir = vision_dir(str(self.root / "v"))
        self.jobs = self.root / "jobs"
        self.cc = cc.CCSettings(via="direct", run_as=None, jobs_root=str(self.jobs), home=str(self.root / "home"),
                                skill_dir=str(self.root / "skill"))
        self.c = {"1h": candles(10, 60), "1d": candles(5, 1440)}
        self.s = run.Settings(timeframes=("1h", "1d"), trading_tf="1h", instruments=("X",))

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, runner, **kw):
        return cc.read("X", self.c, AS_OF, read_id="r1", cc=kw.pop("cc", self.cc), runner=runner, settings=self.s,
                       vision_dir=self.vdir, **kw)


class Contract(unittest.TestCase):
    def test_read_passes_run_reads_keywords_except_client(self):
        import inspect
        rk = set(inspect.signature(run.read).parameters) - {"instrument", "candles", "as_of", "client"}
        ck = set(inspect.signature(cc.read).parameters)
        self.assertTrue({"read_id", "cc", "runner", "drill", "kw"} <= ck)
        self.assertFalse(rk & (ck - {"kw"}), "no run.read keyword is shadowed")

    def test_tool_lists_are_plain_literals_for_setup_sh(self):
        tree = ast.parse(Path(cc.__file__).read_text(encoding="utf-8"))
        got = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
               if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("ALLOWED_TOOLS", "DISALLOWED_TOOLS")}
        self.assertEqual(got, {"ALLOWED_TOOLS": cc.ALLOWED_TOOLS, "DISALLOWED_TOOLS": cc.DISALLOWED_TOOLS})
        for rule in cc.DISALLOWED_TOOLS:                     # deny beats allow: never a rule that covers the job folder
            self.assertNotIn(rule, ("Edit(/**)", "Write(/**)", "Edit(./**)", "Read(./**)", "Edit", "Write", "Read"))
        self.assertIn("Edit(./**)", cc.ALLOWED_TOOLS)        # writes are matched by Edit rules
        self.assertIn("Bash(python3 *)", cc.ALLOWED_TOOLS)


class Env(unittest.TestCase):
    def test_scrub_keeps_only_the_allow_list_and_forces_home(self):
        base = {"PATH": "/usr/bin", "HOME": "/root", "LANG": "C.UTF-8", "TZ": "Asia/Kolkata", "ANTHROPIC_API_KEY": "k",
                "ANTHROPIC_AUTH_TOKEN": "t", "OPENAI_API_KEY": "o", "UPSTOX_API_KEY": "u", "TELEGRAM_BOT_TOKEN": "b",
                "CLAUDE_CODE_OAUTH_TOKEN": "c", "ANTHROPIC_BASE_URL": "x", "AWS_SECRET_ACCESS_KEY": "a",
                "DATABASE_URL": "d"}
        env = cc.scrubbed_env(base, home="/home/amwcc")
        self.assertEqual(env, {"PATH": "/usr/bin", "HOME": "/home/amwcc", "LANG": "C.UTF-8", "TZ": "Asia/Kolkata"})
        self.assertFalse([k for k in env if k.endswith(("_API_KEY", "_TOKEN")) or k.startswith("ANTHROPIC")])

    def test_the_run_gets_the_scrubbed_env(self):
        b = Base("run")
        b.setUp()
        try:
            os.environ["ANTHROPIC_API_KEY"] = "sk-test-not-real"
            cli = FakeCLI([answer()])
            r = b.read(cli)
            self.assertTrue(r["ok"], r["log"])
            self.assertNotIn("ANTHROPIC_API_KEY", cli.calls[0]["env"])
            self.assertEqual(cli.calls[0]["env"]["HOME"], b.cc.home)
            self.assertTrue(set(cli.calls[0]["env"]) <= set(cc.ENV_ALLOW))
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
            b.tearDown()


class Command(unittest.TestCase):
    def test_argv_direct_and_sudo(self):
        d = cc.command(Path("/j/r1"), "go", cc.CCSettings(via="direct", run_as=None, model="opus", max_turns=40))
        self.assertEqual(d[:9], ["claude", "-p", "go", "--output-format", "json", "--model", "opus", "--max-turns", "40"])
        a, x = d.index("--allowedTools"), d.index("--disallowedTools")
        self.assertEqual(tuple(d[a + 1:x]), cc.ALLOWED_TOOLS)
        self.assertEqual(tuple(d[x + 1:]), cc.DISALLOWED_TOOLS)
        self.assertNotIn("--bare", d)                        # bare mode ignores the plan login
        self.assertNotIn("--dangerously-skip-permissions", d)
        su = cc.command(Path("/j/r1"), "go", cc.CCSettings(via="sudo"))
        self.assertEqual(su[:7], ["sudo", "-n", "-u", "amwcc", "/usr/local/bin/amwcc-run", "/j/r1", "--"])
        self.assertEqual(su[7:], cc.command(Path("/j/r1"), "go", cc.CCSettings(via="direct")))
        self.assertEqual(cc.command(Path("/j/r1"), "go", cc.CCSettings()), d)   # bridge mirrors the plain argv


class Job(Base):
    def test_success_through_the_real_run_read(self):
        cli = FakeCLI([answer()])
        r = self.read(cli)
        self.assertTrue(r["ok"], r["log"])
        self.assertEqual(r["calls"], 1)
        self.assertEqual(r["cost_usd"], 0.0)                  # plan billing: no API cost
        self.assertEqual([tf for tf, _ in r["charts"]], ["1d", "1h"])
        job = self.jobs / "r1"
        self.assertEqual(r["cc"]["job_dir"], str(job))
        self.assertEqual(r["cc"]["turns"], 7)
        self.assertEqual(r["cc"]["usage"]["output_tokens"], 20)
        self.assertNotIn("service_tier", r["cc"]["usage"])
        self.assertIsNone(r["cc"]["failure"])
        self.assertEqual(json.loads((job / cc.META).read_text())["turns"], 7)
        for name in ("bars_D.csv", "bars_1h.csv", cc.PLAN_PREV, cc.POSITIONS, cc.SETTINGS, cc.EVENT, cc.TASK,
                     "chart_1d.png", "chart_1h.png", "call1_cli.json"):
            self.assertTrue((job / name).is_file(), name)
        self.assertFalse((job / cc.CHAIN).exists())
        self.assertEqual(oct((job / "bars_1h.csv").stat().st_mode & 0o777), oct(cc.FILE_MODE))
        self.assertEqual((job.stat().st_mode & 0o7777), cc.DIR_MODE)
        task = cli.calls[0]["task"]
        self.assertIn("placeholder prompt", task)              # the system prompt
        self.assertIn("[Image file: chart_1d.png", task)
        self.assertIn("plan.json", task)
        self.assertIn("amw-a1-chart-analysis", task)
        self.assertIn("OHLC table: X 1h", task)

    def test_bars_csv_closed_only_and_numbered_like_the_table(self):
        c = {"1h": [{**b, "volume": 1000 + i} for i, b in enumerate(candles(20, 60))]}
        as_of = T0 + timedelta(minutes=60 * 19 + 30)          # bar 19 still forming
        cc.write_job(self.jobs / "w", instrument="X", candles=cc._windowed(c, as_of, run.Settings(default_bars=10), None),
                     as_of=as_of, mode="FULL", data={"chain": {"rows": [{"strike": 100}]}, "trades": [{"id": 1}],
                                                     "settings": {"lots": 1}},
                     plan={"json": {"status": "OK"}, "status": "APPROVED"}, plan_status=None,
                     correction={"text": "relabel", "image": b"x"}, break_event={"text": "break"})
        rows = (self.jobs / "w" / "bars_1h.csv").read_text().splitlines()
        self.assertEqual(rows[0], ",".join(cc.BAR_COLUMNS))
        self.assertEqual(len(rows) - 1, 9)                     # 10 shown, the live one left out
        self.assertTrue(rows[1].startswith("0,") and rows[-1].startswith("8,"))
        self.assertTrue(rows[1].endswith(",1010.0"))           # volume kept
        w = self.jobs / "w"
        self.assertEqual(json.loads((w / cc.PLAN_PREV).read_text()), {"plan": {"status": "OK"}, "status": "APPROVED"})
        self.assertEqual(json.loads((w / cc.CHAIN).read_text())["rows"], [{"strike": 100}])
        ev = json.loads((w / cc.EVENT).read_text())
        self.assertEqual((ev["mode"], ev["correction"], ev["break_event"]), ("FULL", "relabel", {"text": "break"}))

    def test_bad_read_id_is_refused(self):
        for rid in ("../x", "a/b", ".hidden", ""):
            with self.assertRaises(ValueError):
                cc.read("X", self.c, AS_OF, read_id=rid, cc=self.cc, runner=FakeCLI([]), settings=self.s,
                        vision_dir=self.vdir)

    def test_api_client_is_never_used(self):
        class Boom:
            @property
            def beta(self):
                raise AssertionError("API client used")
        r = self.read(FakeCLI([answer()]), client=Boom())
        self.assertTrue(r["ok"])

    def test_retry_shows_the_previous_plan_and_the_error(self):
        cli = FakeCLI(["not json", answer()])
        r = self.read(cli)
        self.assertTrue(r["ok"], r["log"])
        self.assertEqual(len(cli.calls), 2)
        self.assertIn("## Your previous plan.json", cli.calls[1]["task"])
        self.assertIn("not json", cli.calls[1]["task"])
        self.assertIn("could not be used", cli.calls[1]["task"])
        job = self.jobs / "r1"
        self.assertEqual((job / "call1_plan.json").read_text(), "not json")
        self.assertTrue((job / "call1_task.md").is_file())

    def test_a_second_read_in_the_same_folder_never_reuses_the_old_plan(self):
        self.read(FakeCLI([answer()]))                         # ATP's transient retry uses the same read_id
        cli = FakeCLI([None, None])
        r = self.read(cli)
        self.assertFalse(r["ok"])
        job = self.jobs / "r1"
        self.assertTrue((job / "call1_plan.json").is_file())  # the first read's answer, archived
        self.assertEqual(sorted(p.name for p in job.glob("call*_cli.json")),
                         ["call1_cli.json", "call2_cli.json", "call3_cli.json"])

    def test_missing_plan_json_goes_to_the_parser_retry(self):
        r = self.read(FakeCLI([None, answer()]))
        self.assertTrue(r["ok"], r["log"])
        self.assertEqual(r["calls"], 2)


class Failures(Base):
    def fail(self, cli, **kw):
        r = self.read(cli, **kw)
        self.assertFalse(r["ok"])
        return r, r["cc"]["failure"], " ".join(r["log"])

    def test_usage_limit_with_reset(self):
        out = cli_json(is_error=True, result="You've hit your session limit · resets 3:45pm", num_turns=0)
        r, f, log = self.fail(FakeCLI([], stdout=out, exit_code=1))
        self.assertEqual((f["kind"], f["reset_at"]), ("limit", "3:45pm"))
        self.assertIn("model call failed: ClaudeLimitError:", log)
        self.assertEqual(len(r["cc"]["runs"]), 1)              # no retry after a limit

    def test_signed_out(self):
        out = cli_json(is_error=True, result="Not logged in · Please run /login", num_turns=0)
        _, f, log = self.fail(FakeCLI([], stdout=out, exit_code=1))
        self.assertEqual(f["kind"], "auth")
        self.assertIn("model call failed: ClaudeAuthError:", log)

    def test_auth_from_api_status(self):
        out = cli_json(is_error=True, result="API Error", api_error_status=401)
        self.assertEqual(self.fail(FakeCLI([], stdout=out, exit_code=1))[1]["kind"], "auth")

    def test_timeout(self):
        _, f, log = self.fail(FakeCLI([], raise_timeout=True))
        self.assertEqual(f["kind"], "timeout")
        self.assertIn("model call failed: ClaudeTimeoutError:", log)

    def test_crash_non_zero_exit_without_json(self):
        _, f, log = self.fail(FakeCLI([], stdout="", stderr="Segmentation fault", exit_code=139))
        self.assertEqual(f["kind"], "crash")
        self.assertIn("model call failed: ClaudeCrashError:", log)

    def test_max_turns_without_plan_is_a_crash(self):
        out = cli_json(subtype="error_max_turns", is_error=True, errors=["Reached maximum number of turns (40)"])
        _, f, _ = self.fail(FakeCLI([None], stdout=out, exit_code=1))
        self.assertEqual(f["kind"], "crash")
        self.assertIn("max turns", f["reason"])

    def test_max_turns_with_plan_is_used(self):
        out = cli_json(subtype="error_max_turns", is_error=True, errors=["max turns"])
        r = self.read(FakeCLI([answer()], stdout=out, exit_code=1))
        self.assertTrue(r["ok"], r["log"])

    def test_corrupt_drill_one_retry_then_bad_output_line(self):
        cli = FakeCLI([answer(), answer()])
        _, f, log = self.fail(cli, drill="corrupt")
        self.assertEqual(len(cli.calls), 2)                    # the call + ONE retry
        self.assertEqual(f["kind"], "bad_output")
        self.assertIn("model call failed: ClaudeBadOutputError: plan.json invalid after one retry", log)

    def test_signout_and_timeout_drills_change_the_run(self):
        cli = FakeCLI([], raise_timeout=True)
        self.read(cli, drill="timeout")
        self.assertEqual(cli.calls[0]["timeout"], cc.DRILL_TIMEOUT_S)
        cli = FakeCLI([answer()])
        self.read(cli, drill="signout")
        home = Path(cli.calls[0]["env"]["HOME"])
        self.assertEqual(home.parent, self.jobs / "r1")
        self.assertEqual(list(home.iterdir()), [])

    def test_run_subprocess_kills_the_process_group_on_time_limit(self):
        t0 = time.monotonic()
        _, _, _, timed_out = cc.run_subprocess(["sh", "-c", "sleep 30 & sleep 30"], cwd=self.root,
                                               env={"PATH": os.environ.get("PATH", "")}, timeout=1)
        self.assertTrue(timed_out)
        self.assertLess(time.monotonic() - t0, 15)


class Bridge(Base):
    def setUp(self):
        super().setUp()
        self.cc = cc.CCSettings(via="bridge", jobs_root=str(self.jobs), skill_dir=str(self.root / "skill"),
                                time_limit_s=3)
        self.jobs.mkdir(parents=True, exist_ok=True)
        self.stop = threading.Event()
        self.requests = []

    def tearDown(self):
        self.stop.set()
        cc.JobClient.poll_s, cc.JobClient.pickup_s, cc.JobClient.grace_s = cc.POLL_S, cc.BRIDGE_PICKUP_S, cc.BRIDGE_GRACE_S
        time.sleep(0.05)
        super().tearDown()

    def heartbeat(self, ts=None):
        (self.jobs / cc.HEARTBEAT).write_text(json.dumps({"pid": 1, "ts": time.time() if ts is None else ts}))

    def fake_bridge(self, answers, *, claim=True, result=True):
        def loop():
            while not self.stop.is_set():
                for req in self.jobs.glob(f"*/{cc.REQUEST}"):
                    job = req.parent
                    if (job / cc.CLAIMED).exists():
                        continue
                    self.requests.append(json.loads(req.read_text()))
                    if not claim:
                        continue
                    (job / cc.CLAIMED).write_text("1")
                    if result and answers:
                        (job / cc.ANSWER).write_text(json.dumps(answers.pop(0)))
                        tmp = job / ".r.tmp"
                        tmp.write_text(json.dumps({"exit": 0, "stdout": cli_json(), "stderr": "", "seconds": 1.0,
                                                   "timed_out": False}))
                        os.replace(tmp, job / cc.RESULT)
                time.sleep(0.02)
        threading.Thread(target=loop, daemon=True).start()

    def client_fast(self):
        cc.JobClient.poll_s, cc.JobClient.pickup_s, cc.JobClient.grace_s = 0.02, 0.5, 0.5

    def test_bridge_success(self):
        self.client_fast()
        self.heartbeat()
        self.fake_bridge([answer()])
        r = self.read(None)
        self.assertTrue(r["ok"], r["log"])
        self.assertEqual(self.requests[0], {"prompt": cc.PROMPT, "model": "opus", "max_turns": 40, "time_limit_s": 3,
                                            "drill": None})
        self.assertNotIn("argv", self.requests[0])

    def test_no_heartbeat_or_stale_is_bridge_not_running(self):
        self.client_fast()
        _, f, _ = Failures.fail(self, None)
        self.assertEqual((f["kind"], f["reason"]), ("crash", cc.NO_BRIDGE))
        self.heartbeat(time.time() - 120)
        self.assertEqual(Failures.fail(self, None)[1]["reason"], cc.NO_BRIDGE)

    def test_never_claimed_is_bridge_not_running(self):
        self.client_fast()
        self.heartbeat()
        self.fake_bridge([], claim=False)
        self.assertEqual(Failures.fail(self, None)[1]["reason"], cc.NO_BRIDGE)

    def test_claimed_without_result_is_a_timeout(self):
        self.client_fast()
        self.heartbeat()
        self.cc = cc.CCSettings(via="bridge", jobs_root=str(self.jobs), time_limit_s=0)
        self.fake_bridge([], result=False)
        self.assertEqual(Failures.fail(self, None)[1]["kind"], "timeout")

    def test_drill_passes_through_the_request(self):
        self.client_fast()
        self.heartbeat()
        self.fake_bridge([answer()])
        self.read(None, drill="timeout")
        self.assertEqual((self.requests[0]["drill"], self.requests[0]["time_limit_s"]), ("timeout", cc.DRILL_TIMEOUT_S))


class Housekeeping(unittest.TestCase):
    def test_prune_old_folders_only_and_skips_dot_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            now = datetime(2030, 2, 1, tzinfo=UTC)
            for name, age in (("old", 20), ("new", 2), (".bridge-state", 30)):
                (root / name).mkdir()
                t = (now - timedelta(days=age)).timestamp()
                os.utime(root / name, (t, t))
            (root / ".bridge.json").write_text("{}")
            self.assertEqual(cc.prune(root, 14, now), 1)
            self.assertEqual(sorted(p.name for p in root.iterdir()), [".bridge-state", ".bridge.json", "new"])
            self.assertEqual(cc.prune(root / "none", 14, now), 0)

    def test_skill_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "skill"
            d.mkdir()
            s = cc.CCSettings(skill_dir=str(d))
            self.assertIsNone(cc.skill_version(s))
            (d / "SKILL.md").write_text("---\nname: x\nversion: 0.9.1\n---\nbody")
            self.assertEqual(cc.skill_version(s), "0.9.1")
            (d / "plugin.json").write_text(json.dumps({"version": "0.35.1"}))
            self.assertEqual(cc.skill_version(s), "0.35.1")


if __name__ == "__main__":
    unittest.main()
