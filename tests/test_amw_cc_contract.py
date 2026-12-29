"""AMW-CC (owner order 15, section 7 item 5): CONTRACT tests of the Claude Code backend (atp_private.amw_vision.claude_code),
written against the shared interface (docs/AMW_CC_CONTRACT.md + change 1) before the runner is implemented.

Every Claude run is a fake: a `runner` callable (via "direct") or a fake host bridge thread (via "bridge"); run.read,
request.parse_json and output.check / check_check are the REAL ones. Made-up neutral bars and answers (tests/test_amw_vision*).

Fake runner convention (direct / sudo): runner(argv, *, env=..., timeout=..., cwd=...) -> an object with returncode, stdout,
stderr (subprocess.CompletedProcess); a time limit raises subprocess.TimeoutExpired. The CLI's stdout is the
`--output-format json` result object; Claude's answer is the job folder's plan.json.
Fake bridge (changes 1-2): keeps the heartbeat <jobs_root>/.bridge.json {"pid", "ts" (epoch seconds)} fresh, watches
<jobs_root>/*/run.request.json, writes run.claimed, writes plan.json and then run.result.json = {"exit", "stdout", "stderr",
"seconds", "timed_out"} (JobClient unlinks request / result / claimed before each call).
"""
from __future__ import annotations

import builtins
import csv
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest import mock

from atp_private.amw_vision import claude_code as cc
from atp_private.amw_vision import output, request, run
from tests.test_amw_vision import T0, FakeClient, _png, candles, vision_dir
from tests.test_amw_vision_live import chain, check_answer, full_no_chain

READ_ID = "r1"
KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY", "UPSTOX_API_KEY",
        "TELEGRAM_BOT_TOKEN", "DATABASE_URL", "AWS_SECRET_ACCESS_KEY", "ANTHROPIC_BASE_URL")
REQUEST_KEYS = {"prompt", "model", "max_turns", "time_limit_s", "drill"}
HEARTBEAT, CLAIMED = ".bridge.json", "run.claimed"         # contract change 2: <jobs_root>/.bridge.json {"pid", "ts"}
NO_BRIDGE = "Claude bridge not running on the VPS"


def cli_json(**over) -> str:
    """The `claude -p --output-format json` result object of a run that ended normally."""
    o = {"type": "result", "subtype": "success", "is_error": False, "result": "plan.json written", "num_turns": 7,
         "duration_ms": 61000, "session_id": "s-1", "total_cost_usd": 0.0,
         "usage": {"input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
    o.update(over)
    return json.dumps(o)


def done(stdout: str, returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["claude"], returncode=returncode, stdout=stdout, stderr=stderr)


class FakeRunner:
    """Each call: write the next answer text to plan.json (None = no plan.json) and return the next CLI outcome
    (a CompletedProcess, or an exception instance to raise)."""

    def __init__(self, job_dir: Path, answers, outcomes=None):
        self.job_dir, self.answers = job_dir, list(answers)
        self.outcomes = list(outcomes) if outcomes is not None else None
        self.calls: list[dict] = []

    def __call__(self, *a, **kw):
        argv = a[0] if a else kw.get("args") or kw.get("argv")
        self.calls.append({"argv": list(argv or []), "env": dict(kw.get("env") or {}), "timeout": kw.get("timeout"),
                           "cwd": kw.get("cwd")})
        text = self.answers.pop(0) if self.answers else None
        if text is not None:
            (self.job_dir / cc.ANSWER).write_text(text, encoding="utf-8")
        out = self.outcomes.pop(0) if self.outcomes else done(cli_json())
        if isinstance(out, BaseException):
            raise out
        return out


class FakeBridge(threading.Thread):
    """The host service `amwcc-bridge` as a thread: one run per request file."""

    def __init__(self, root: Path, answers, results=None):
        super().__init__(daemon=True)
        self.root, self.answers = root, list(answers)
        self.results = list(results) if results is not None else None
        self.requests: list[dict] = []
        self.raw: list[str] = []
        self.stop = threading.Event()

    def beat(self):
        (self.root / (HEARTBEAT + ".tmp")).write_text(json.dumps({"pid": 4242, "ts": time.time()}), encoding="utf-8")
        (self.root / (HEARTBEAT + ".tmp")).replace(self.root / HEARTBEAT)

    def run(self):
        while not self.stop.is_set():
            self.beat()
            for req in self.root.glob(f"*/{cc.REQUEST}"):
                if (req.parent / CLAIMED).exists():
                    continue
                try:
                    text = req.read_text(encoding="utf-8")
                    body = json.loads(text)
                except (OSError, ValueError):
                    continue                                     # still being written
                (req.parent / CLAIMED).write_text("4242", encoding="utf-8")
                self.raw.append(text)
                self.requests.append(body)
                job = req.parent
                answer = self.answers.pop(0) if self.answers else None
                if answer is not None:
                    (job / cc.ANSWER).write_text(answer, encoding="utf-8")
                res = self.results.pop(0) if self.results else {"exit": 0, "stdout": cli_json(), "stderr": "",
                                                                  "seconds": 1.0, "timed_out": False}
                (job / (cc.RESULT + ".tmp")).write_text(json.dumps(res), encoding="utf-8")
                (job / (cc.RESULT + ".tmp")).replace(job / cc.RESULT)
            time.sleep(0.02)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "vision").mkdir()
        self.dir = vision_dir(str(base / "vision"))
        self.root = base / "jobs"
        self.root.mkdir()
        (base / "home").mkdir()
        skill = base / "skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: amw-a1-chart-analysis\n---\n")
        (skill / "plugin.json").write_text(json.dumps({"name": "amw-a1-chart-analysis", "version": "9.8.7"}))
        self.cc = cc.CCSettings(via="direct", run_as=None, jobs_root=str(self.root), home=str(base / "home"),
                                skill_dir=str(skill), time_limit_s=30, max_turns=12)
        self.job = self.root / READ_ID
        self.c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.s = run.Settings(instruments=("X",))
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, runner=None, *, s=None, drill=None, **kw):
        return cc.read("X", self.c, self.at, read_id=READ_ID, cc=s or self.cc, runner=runner, drill=drill,
                       settings=self.s, vision_dir=self.dir, **kw)


# ------------------------------------------------------------------ static contract (passes today)
class Constants(unittest.TestCase):
    def test_backends_default_and_tool_lists(self):
        self.assertEqual(cc.BACKENDS, ("claude_code", "api", "engine"))
        self.assertEqual(cc.DEFAULT_BACKEND, "api")              # until the owner accepts the proof (order section 7)
        # A2 checked the documented syntax: writes are Edit rules; "./**" = the job folder (the working directory)
        self.assertTrue({"Read(./**)", "Edit(./**)", "Bash(python3 *)"} <= set(cc.ALLOWED_TOOLS))
        self.assertFalse([t for t in cc.ALLOWED_TOOLS if t in ("Read", "Edit", "Write", "Bash") or "//" in t])   # never unscoped
        for t in ("WebFetch", "WebSearch"):
            self.assertNotIn(t, " ".join(cc.ALLOWED_TOOLS))
            self.assertIn(t, cc.DISALLOWED_TOOLS)
        self.assertTrue(any(t.startswith("Bash(curl") for t in cc.DISALLOWED_TOOLS))
        self.assertTrue(any(t.startswith("Bash(git") for t in cc.DISALLOWED_TOOLS))
        # contract change 2: a deny on "/**" would beat the allow and could block plan.json
        # (a deny on ~/.claude/** - the CLI's own config - is fine: it can never cover the job folder)
        self.assertFalse([t for t in cc.DISALLOWED_TOOLS if t.startswith(("Edit(", "Write(", "Read("))
                          and not t.split("(", 1)[1].startswith("~/.claude/")])
        self.assertEqual(set(cc.ENV_ALLOW), {"PATH", "HOME", "LANG", "LC_ALL", "TZ"})

    def test_error_kinds(self):
        got = {e.__name__: e.kind for e in (cc.ClaudeLimitError, cc.ClaudeAuthError, cc.ClaudeTimeoutError,
                                            cc.ClaudeCrashError, cc.ClaudeBadOutputError)}
        self.assertEqual(got, {"ClaudeLimitError": "limit", "ClaudeAuthError": "auth", "ClaudeTimeoutError": "timeout",
                               "ClaudeCrashError": "crash", "ClaudeBadOutputError": "bad_output"})
        e = cc.ClaudeLimitError("limit", reset_at="3pm")
        self.assertTrue(isinstance(e, cc.ClaudeCodeError) and e.reset_at == "3pm" and e.reason == "limit")

    def test_settings_defaults(self):
        s = cc.CCSettings()
        self.assertEqual((s.via, s.run_as, s.jobs_root, s.model), ("bridge", "amwcc", "/var/lib/amwcc/jobs", "opus"))
        self.assertEqual((s.max_turns, s.time_limit_s, s.keep_days), (40, 900, 14))
        self.assertEqual(cc.BAR_FILES, {"1d": "bars_D.csv", "1h": "bars_1h.csv", "15m": "bars_15m.csv", "5m": "bars_5m.csv"})
        self.assertEqual((cc.REQUEST, cc.RESULT, cc.ANSWER), ("run.request.json", "run.result.json", "plan.json"))


# ------------------------------------------------------------------ env scrub (order 2.3)
class Env(unittest.TestCase):
    def test_only_the_allow_list_and_home_is_forced(self):
        base = {k: "secret-value" for k in KEYS}
        base.update({"PATH": "/usr/bin:/bin", "HOME": "/root", "LANG": "C.UTF-8", "TZ": "Asia/Kolkata", "FOO": "x",
                     "PYTHONPATH": "/app"})
        env = cc.scrubbed_env(base, home="/home/amwcc")
        self.assertEqual(env["HOME"], "/home/amwcc")
        self.assertEqual(env["PATH"], "/usr/bin:/bin")
        self.assertLessEqual(set(env), set(cc.ENV_ALLOW))
        for k in env:
            self.assertFalse(k.endswith("_API_KEY") or k.startswith("ANTHROPIC") or "TOKEN" in k, k)
        self.assertNotIn("secret-value", json.dumps(env))

    def test_home_is_set_even_when_missing(self):
        self.assertEqual(cc.scrubbed_env({"ANTHROPIC_API_KEY": "k"}, home="/h"), {"HOME": "/h"})


# ------------------------------------------------------------------ command builder (order 3)
def _flag_values(argv: list[str], flag: str) -> list[str]:
    i = argv.index(flag)
    vals = []
    for a in argv[i + 1:]:
        if a.startswith("--"):
            break
        vals.extend(x.strip() for x in a.split(",") if x.strip())
    return vals


class Command(unittest.TestCase):
    def test_direct_argv(self):
        s = cc.CCSettings(via="direct", run_as=None, max_turns=12, model="opus")
        argv = cc.command(Path("/jobs/r1"), "read the task.md and follow it", s)
        self.assertEqual(argv[0], s.claude_bin)
        self.assertNotIn("sudo", argv)
        self.assertIn("-p", argv)
        self.assertEqual(argv[argv.index("-p") + 1], "read the task.md and follow it")
        self.assertEqual(argv[argv.index("--output-format") + 1], "json")
        self.assertEqual(argv[argv.index("--max-turns") + 1], "12")
        self.assertEqual(argv[argv.index("--model") + 1], "opus")
        allowed = _flag_values(argv, "--allowedTools")
        self.assertEqual(set(allowed), set(cc.ALLOWED_TOOLS))
        self.assertFalse(any("WebFetch" in t or "WebSearch" in t for t in allowed))
        denied = _flag_values(argv, "--disallowedTools")
        self.assertLessEqual({"WebFetch", "WebSearch"}, set(denied))
        self.assertNotIn("--dangerously-skip-permissions", argv)

    def test_sudo_argv_runs_the_wrapper_as_the_cli_user(self):
        s = cc.CCSettings(via="sudo")
        argv = cc.command(Path("/var/lib/amwcc/jobs/r1"), "go", s)
        self.assertEqual(argv[:5], ["sudo", "-n", "-u", "amwcc", s.runner])
        self.assertIn("/var/lib/amwcc/jobs/r1", argv[5:7])
        rest = argv[argv.index("--") + 1:]
        self.assertEqual(rest[0], s.claude_bin)
        self.assertIn("-p", rest)
        self.assertNotIn("ANTHROPIC_API_KEY", " ".join(argv))


# ------------------------------------------------------------------ job folder (order 3)
class Job(unittest.TestCase):
    def test_files_closed_bars_and_nothing_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "r1"
            job.mkdir()
            bars = [dict(b, volume=1000 + i) for i, b in enumerate(candles(12, 5))]
            as_of = T0 + timedelta(minutes=5 * 11 + 2)                  # bar 11 is still running
            trades = [{"id": 1, "status": "OPEN"}]
            settings = {"lots": {"value": 1, "provisional": True}}
            plan = full_no_chain()
            cc.write_job(job, instrument="NIFTY", candles={"5m": bars}, as_of=as_of, mode="CHECK",
                         data={"chain": chain(), "trades": trades, "settings": settings}, plan=plan,
                         plan_status="APPROVED", correction={"text": "wave 3 ends at bar 7"},
                         break_event={"text": "price closed beyond the zone"})
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["r1"])
            with (job / "bars_5m.csv").open() as f:
                rows = list(csv.reader(f))
            self.assertEqual(tuple(rows[0]), cc.BAR_COLUMNS)
            self.assertEqual(len(rows) - 1, 11)                          # the running bar is left out
            self.assertEqual(float(rows[-1][cc.BAR_COLUMNS.index("volume")]), 1010.0)
            self.assertEqual(json.loads((job / cc.POSITIONS).read_text()), trades)
            self.assertEqual(json.loads((job / cc.SETTINGS).read_text()), settings)
            prev = json.loads((job / cc.PLAN_PREV).read_text())
            self.assertEqual((prev["plan"], prev["status"]), (plan, "APPROVED"))
            ev = json.loads((job / cc.EVENT).read_text())
            self.assertEqual(ev["mode"], "CHECK")
            self.assertIn("price closed beyond the zone", json.dumps(ev))
            self.assertIn("wave 3 ends at bar 7", json.dumps(ev))
            self.assertTrue((job / cc.CHAIN).exists())

    def test_no_chain_file_without_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / "r1"
            job.mkdir()
            cc.write_job(job, instrument="NIFTY", candles={"5m": candles(12, 5)}, as_of=T0 + timedelta(days=1), mode="FULL",
                         data={}, plan=None, plan_status=None, correction=None, break_event=None)
            self.assertFalse((job / cc.CHAIN).exists())

    def test_task_md_carries_the_prompt_the_mode_and_the_output_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            req = {"model": "m", "system": [{"type": "text", "text": "SYSTEM PROMPT TEXT"}],
                   "messages": [{"role": "user", "content": [
                       {"type": "text", "text": "Mode: CHECK."},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                    "data": __import__("base64").b64encode(_png()).decode()}}]}]}
            text = cc.render_task(job, req, 1)
            self.assertIn("SYSTEM PROMPT TEXT", text)
            self.assertIn("Mode: CHECK.", text)
            self.assertIn(cc.ANSWER, text)
            pngs = [p.name for p in job.glob("*.png")]
            self.assertTrue(pngs)
            self.assertTrue(any(n in text for n in pngs))
            self.assertIn("SYSTEM PROMPT TEXT", (job / cc.TASK).read_text())

    def test_skill_version_and_prune(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skill"
            skill.mkdir()
            (skill / "plugin.json").write_text(json.dumps({"version": "0.4.7"}))
            self.assertEqual(cc.skill_version(cc.CCSettings(skill_dir=str(skill))), "0.4.7")
            self.assertIsNone(cc.skill_version(cc.CCSettings(skill_dir=str(Path(tmp) / "none"))))
            root = Path(tmp) / "jobs"
            for name in ("old", "new", ".hidden"):
                (root / name).mkdir(parents=True)
                (root / name / cc.META).write_text("{}")
            now = T0 + timedelta(days=30)
            old_t = (now - timedelta(days=20)).timestamp()
            new_t = (now - timedelta(days=1)).timestamp()
            import os
            os.utime(root / "old", (old_t, old_t))
            os.utime(root / "old" / cc.META, (old_t, old_t))
            os.utime(root / ".hidden", (old_t, old_t))
            (root / HEARTBEAT).write_text("{}")
            os.utime(root / HEARTBEAT, (old_t, old_t))
            os.utime(root / "new", (new_t, new_t))
            os.utime(root / "new" / cc.META, (new_t, new_t))
            self.assertEqual(cc.prune(root, 14, now), 1)
            self.assertEqual(sorted(p.name for p in root.iterdir()), sorted([".bridge.json", ".hidden", "new"]))


# ------------------------------------------------------------------ parser contract (order 4)
class Parser(Base):
    def test_full_answer_is_the_same_as_the_api_path(self):
        text = json.dumps(full_no_chain())
        obj, err = request.parse_json(text)
        self.assertIsNone(err)
        self.assertEqual(output.check(obj, chain=False), [])
        api = run.read("X", self.c, self.at, client=FakeClient([text]), settings=self.s, vision_dir=self.dir)
        fake = FakeRunner(self.job, [text])
        res = self.read(fake)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["json"], obj)
        self.assertEqual(res["json"], api["json"])
        self.assertEqual(res["status"], api["status"])
        self.assertEqual([tf for tf, _ in res["charts"]], [tf for tf, _ in api["charts"]])
        self.assertEqual(len(fake.calls), 1)
        info = res["cc"]
        self.assertTrue({"job_dir", "runs", "seconds", "turns", "usage", "skill_version", "failure"} <= set(info))
        self.assertIsNone(info["failure"])
        self.assertEqual(Path(info["job_dir"]), self.job)
        self.assertEqual(info["skill_version"], "9.8.7")
        self.assertEqual(info["turns"], 7)
        self.assertEqual(len(info["runs"]), 1)
        self.assertEqual(json.loads((self.job / cc.META).read_text())["job_dir"], info["job_dir"])
        self.assertEqual(res["cost_usd"], 0.0)                            # plan billing: no API cost
        for f in ("bars_D.csv", "bars_1h.csv", "bars_15m.csv", "bars_5m.csv", cc.EVENT, cc.TASK, cc.ANSWER):
            self.assertTrue((self.job / f).exists(), f)

    def test_check_answer_through_check_check(self):
        text = json.dumps(check_answer())
        obj, _ = request.parse_json(text)
        self.assertEqual(output.check_check(obj, chain=True), [])
        res = self.read(FakeRunner(self.job, [text]), mode="CHECK", plan={"json": full_no_chain(), "status": "APPROVED"},
                        data={"chain": chain()})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["json"], obj)
        self.assertEqual([tf for tf, _ in res["charts"]], ["15m", "5m"])
        self.assertIn("Mode: CHECK.", (self.job / cc.TASK).read_text())

    def test_one_retry_with_the_parser_error_then_ok(self):
        good = json.dumps(full_no_chain())
        fake = FakeRunner(self.job, ["this is not json", good])
        res = self.read(fake)
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(fake.calls), 2)
        self.assertTrue((self.job / "call1_task.md").exists() and (self.job / "call1_plan.json").exists())
        self.assertIn("not valid JSON", (self.job / cc.TASK).read_text())     # the parser's error is in the retry task

    def test_bad_json_twice_is_bad_output_after_one_retry_only(self):
        fake = FakeRunner(self.job, ["nope", "{still not json"])
        res = self.read(fake)
        self.assertFalse(res["ok"])
        self.assertEqual(len(fake.calls), 2)                               # ONE retry, never a third run
        self.assertTrue(any("model call failed: ClaudeBadOutputError" in x for x in res["log"]), res["log"])
        self.assertEqual(res["cc"]["failure"]["kind"], "bad_output")

    def test_missing_plan_json_is_a_parser_retry(self):
        fake = FakeRunner(self.job, [None, json.dumps(full_no_chain())])
        res = self.read(fake)
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(fake.calls), 2)


# ------------------------------------------------------------------ the run: env, limits, no API (order 2.3, 3)
class Runs(Base):
    def test_no_key_reaches_the_cli_and_the_limits_are_passed(self):
        fake = FakeRunner(self.job, [json.dumps(full_no_chain())])
        with mock.patch.dict("os.environ", {k: "secret-value" for k in KEYS}):
            self.assertTrue(self.read(fake)["ok"])
        (call,) = fake.calls
        self.assertLessEqual(set(call["env"]), set(cc.ENV_ALLOW))
        self.assertEqual(call["env"]["HOME"], self.cc.home)
        self.assertNotIn("secret-value", json.dumps(call["env"]))
        self.assertEqual(call["timeout"], self.cc.time_limit_s)
        argv = call["argv"]
        self.assertIn("-p", argv)
        self.assertEqual(argv[argv.index("--max-turns") + 1], str(self.cc.max_turns))
        self.assertEqual(argv[argv.index("--output-format") + 1], "json")
        self.assertEqual(set(_flag_values(argv, "--allowedTools")), set(cc.ALLOWED_TOOLS))

    def test_never_the_anthropic_client(self):
        real = builtins.__import__

        def guard(name, *a, **kw):
            if name == "anthropic" or name.startswith("anthropic."):
                raise AssertionError("the anthropic package was imported by the claude_code backend")
            return real(name, *a, **kw)
        fake = FakeRunner(self.job, [json.dumps(full_no_chain())])
        with mock.patch.dict(sys.modules, {k: v for k, v in sys.modules.items() if not k.startswith("anthropic")},
                             clear=True), mock.patch.object(builtins, "__import__", guard):
            res = self.read(fake)
        self.assertTrue(res["ok"], res)
        self.assertNotIn("client", res)

    def test_read_has_no_client_argument(self):
        import inspect
        self.assertNotIn("client", inspect.signature(cc.read).parameters)


# ------------------------------------------------------------------ failure rows (order 5)
LIMIT_EPOCH = done(cli_json(subtype="success", is_error=True, result="Claude AI usage limit reached|1767000000"), 1)
LIMIT_TEXT = done(cli_json(is_error=True, result="You've hit your limit · resets 3pm (Asia/Calcutta)"), 1)
AUTH_KEY = done(cli_json(is_error=True, result="Invalid API key · Please run /login"), 1)
AUTH_OAUTH = done(cli_json(is_error=True, result="OAuth token has expired. Please obtain a new token or refresh your "
                                                 "existing token."), 1)
AUTH_STDERR = done("", 1, "Not logged in · Please run /login")
CRASH_EXIT = done("", 137, "Killed")
CRASH_GARBAGE = done("<html>not the CLI output</html>", 0)
CRASH_TURNS = done(cli_json(subtype="error_max_turns", is_error=True, result=""), 1)


class Failures(Base):
    ROWS = [  # noqa: RUF012 - read-only table
        ("limit epoch", LIMIT_EPOCH, "ClaudeLimitError", "limit", True),
        ("limit text", LIMIT_TEXT, "ClaudeLimitError", "limit", True),
        ("auth key", AUTH_KEY, "ClaudeAuthError", "auth", False),
        ("auth oauth", AUTH_OAUTH, "ClaudeAuthError", "auth", False),
        ("auth stderr", AUTH_STDERR, "ClaudeAuthError", "auth", False),
        ("timeout", subprocess.TimeoutExpired(["claude"], 30), "ClaudeTimeoutError", "timeout", False),
        ("crash exit", CRASH_EXIT, "ClaudeCrashError", "crash", False),
        ("crash garbage", CRASH_GARBAGE, "ClaudeCrashError", "crash", False),
        ("crash max turns", CRASH_TURNS, "ClaudeCrashError", "crash", False),
    ]

    def test_each_row(self):
        for name, outcome, err, kind, reset in self.ROWS:
            with self.subTest(name):
                self.setUp()
                try:
                    fake = FakeRunner(self.job, [None], [outcome])
                    res = self.read(fake)
                    self.assertFalse(res["ok"])
                    self.assertEqual(len(fake.calls), 1)                  # a failed run is never retried here
                    self.assertTrue(any(f"model call failed: {err}" in x for x in res["log"]), res["log"])
                    self.assertIn(f"model call failed ({err})", res["note"])
                    f = res["cc"]["failure"]
                    self.assertEqual(f["kind"], kind)
                    if reset:
                        self.assertTrue(f["reset_at"])
                    self.assertTrue(json.loads((self.job / cc.META).read_text())["failure"]["kind"] == kind)
                finally:
                    self.tearDown()

    def test_errors_raise_from_the_job_client_call(self):
        self.job.mkdir()
        fake = FakeRunner(self.job, [None], [AUTH_KEY])
        client = cc.JobClient(self.job, self.cc, runner=fake)
        req = {"model": "m", "system": [{"type": "text", "text": "p"}],
               "messages": [{"role": "user", "content": [{"type": "text", "text": "Reply with OK"}]}]}
        with self.assertRaises(cc.ClaudeAuthError), client.beta.messages.stream(**req) as st:
            st.get_final_message()

    def test_job_client_message_shape(self):
        self.job.mkdir()
        fake = FakeRunner(self.job, ['{"ok": true}'])
        client = cc.JobClient(self.job, self.cc, runner=fake)
        req = {"model": "m", "system": [{"type": "text", "text": "p"}],
               "messages": [{"role": "user", "content": [{"type": "text", "text": "Reply with OK"}]}]}
        with client.beta.messages.stream(**req) as st:
            msg = st.get_final_message()
        self.assertEqual(request.text_of(msg), '{"ok": true}')
        self.assertEqual(msg.stop_reason, "end_turn")
        self.assertEqual(request.usage_of(msg), {"input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0})
        self.assertEqual(msg.model, self.cc.model)
        self.assertEqual(len(client.runs), 1)
        self.assertEqual(client.runs[0]["turns"], 7)


# ------------------------------------------------------------------ drills (order 7.3)
class Drills(Base):
    def test_signout_runs_with_an_empty_home(self):
        fake = FakeRunner(self.job, [None], [AUTH_STDERR])
        res = self.read(fake, drill="signout")
        home = fake.calls[0]["env"]["HOME"]
        self.assertNotEqual(home, self.cc.home)
        self.assertFalse(any(Path(home).iterdir()) if Path(home).exists() else False)
        self.assertEqual(res["cc"]["failure"]["kind"], "auth")

    def test_timeout_drill_is_five_seconds(self):
        fake = FakeRunner(self.job, [None], [subprocess.TimeoutExpired(["claude"], 5)])
        res = self.read(fake, drill="timeout")
        self.assertEqual(fake.calls[0]["timeout"], 5)
        self.assertEqual(res["cc"]["failure"]["kind"], "timeout")

    def test_corrupt_drill_is_one_retry_then_bad_output(self):
        good = json.dumps(full_no_chain())
        fake = FakeRunner(self.job, [good, good, good])
        res = self.read(fake, drill="corrupt")
        self.assertFalse(res["ok"])
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(res["cc"]["failure"]["kind"], "bad_output")
        self.assertTrue(any("model call failed: ClaudeBadOutputError" in x for x in res["log"]))


# ------------------------------------------------------------------ host bridge (contract change 1)
class Bridge(Base):
    def setUp(self):
        super().setUp()
        self.cc = replace(self.cc, via="bridge", run_as="amwcc")
        self.bridge = None

    def tearDown(self):
        if self.bridge is not None:
            self.bridge.stop.set()
            self.bridge.join(2)
        super().tearDown()

    def start(self, answers, results=None):
        self.bridge = FakeBridge(self.root, answers, results)
        self.bridge.beat()                                                 # fresh heartbeat before the first call
        self.bridge.start()
        return self.bridge

    def test_bridge_read_and_the_request_has_no_argv_or_tool_flags(self):
        text = json.dumps(full_no_chain())
        b = self.start([text])
        runner = mock.Mock(side_effect=AssertionError("via bridge runs no local process"))
        with mock.patch("subprocess.run", side_effect=AssertionError("via bridge runs no local process")), \
                mock.patch("subprocess.Popen", side_effect=AssertionError("via bridge runs no local process")):
            res = self.read(runner)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["json"], request.parse_json(text)[0])
        (body,) = b.requests
        self.assertLessEqual(set(body), REQUEST_KEYS)
        self.assertEqual((body["model"], body["max_turns"], body["time_limit_s"]), ("opus", 12, 30))
        self.assertIsNone(body.get("drill"))
        raw = b.raw[0]
        for bad in ("--allowedTools", "--disallowedTools", "--dangerously", "sudo", "runuser", "Bash(", "WebFetch",
                    "argv", "ANTHROPIC"):
            self.assertNotIn(bad, raw)
        self.assertEqual(res["cc"]["turns"], 7)

    def test_bridge_retry_is_a_second_request(self):
        b = self.start(["nope", json.dumps(full_no_chain())])
        res = self.read()
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(b.requests), 2)

    def test_bridge_drills_go_in_the_request(self):
        for drill in ("signout", "timeout"):
            with self.subTest(drill):
                self.tearDown()
                self.setUp()
                results = [{"exit": 1, "stdout": "", "stderr": "Not logged in · Please run /login", "seconds": 1.0,
                            "timed_out": False}] if drill == "signout" else \
                          [{"exit": -9, "stdout": "", "stderr": "", "seconds": 5.0, "timed_out": True}]
                b = self.start([None], results)
                res = self.read(drill=drill)
                self.assertEqual(b.requests[0]["drill"], drill)
                self.assertEqual(res["cc"]["failure"]["kind"], "auth" if drill == "signout" else "timeout")

    def test_bridge_failure_rows(self):
        rows = [({"exit": 1, "stdout": AUTH_KEY.stdout, "stderr": "", "seconds": 1.0, "timed_out": False}, "auth"),
                ({"exit": 1, "stdout": LIMIT_TEXT.stdout, "stderr": "", "seconds": 1.0, "timed_out": False}, "limit"),
                ({"exit": 137, "stdout": "", "stderr": "Killed", "seconds": 1.0, "timed_out": False}, "crash")]
        for result, kind in rows:
            with self.subTest(kind):
                self.tearDown()
                self.setUp()
                self.start([None], [result])
                res = self.read()
                self.assertFalse(res["ok"])
                self.assertEqual(res["cc"]["failure"]["kind"], kind)

    def test_a_stale_heartbeat_is_a_crash_at_once(self):
        (self.root / HEARTBEAT).write_text(json.dumps({"pid": 1, "ts": time.time() - 3600}))
        t0 = time.monotonic()
        res = self.read()
        self.assertLess(time.monotonic() - t0, 10)                         # at once, not after the time limit
        self.assertFalse(res["ok"])
        self.assertEqual(res["cc"]["failure"]["kind"], "crash")
        self.assertIn(NO_BRIDGE, res["cc"]["failure"]["reason"])
        self.assertTrue(any("model call failed: ClaudeCrashError" in x and NO_BRIDGE in x for x in res["log"]), res["log"])

    def test_no_heartbeat_is_a_crash_at_once(self):
        t0 = time.monotonic()
        res = self.read()
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(res["cc"]["failure"]["kind"], "crash")
        self.assertIn(NO_BRIDGE, res["cc"]["failure"]["reason"])

    def test_old_request_result_and_claim_are_cleared_before_a_call(self):
        self.job.mkdir()
        (self.job / cc.RESULT).write_text(json.dumps({"exit": 1, "stdout": AUTH_KEY.stdout, "stderr": "", "seconds": 1.0,
                                                       "timed_out": False}))
        (self.job / CLAIMED).write_text("1")
        (self.job / cc.REQUEST).write_text("{}")
        self.start([json.dumps(full_no_chain())])
        res = self.read()
        self.assertTrue(res["ok"], res)                                    # the stale auth result was not read
        self.assertFalse(list(self.job.glob("*.tmp")))                     # the request was written atomically


if __name__ == "__main__":
    unittest.main()
