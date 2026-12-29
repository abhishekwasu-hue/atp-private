"""AMW-CC (owner order 15): the AMW A1 vision read run by Claude Code headless (`claude -p`) on the VPS, signed in with the
owner's Claude plan, instead of the Anthropic API key. ONE seam: `read()` below has run.read's signature without `client`
and returns run.read's result dict; inside, run.read runs unchanged with a `JobClient` in place of the API client, so the
prompt, the mode text, the schema retry, the review / FIX calls, the parser, snap and draw are the existing code.

SHARED INTERFACE (fixed by the lead before the workstreams start; change only with the lead):
  BACKENDS, CCSettings, ENV_ALLOW, ALLOWED_TOOLS, DISALLOWED_TOOLS, the error classes and their names, JobClient's duck type
  (client.beta.messages.stream(**req) -> context manager -> get_final_message() -> message with .content [text block],
  .stop_reason, .usage, .model), write_job / render_task / command / scrubbed_env / read / prune signatures, the job folder
  file names (docs/AMW_CC_CONTRACT.md).
Failures never fall back to the API key: a failed call raises a Claude*Error; run.read turns it into the log line
"model call failed: <ErrorName>: <reason>", which ATP's fallback (app/amw_vision/fallback.py) maps to an engine read.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import frames
from . import run as run_mod  # the existing read, unchanged

BACKENDS = ("claude_code", "api", "engine")
DEFAULT_BACKEND = "api"                      # today's value until the owner accepts the proof (order section 7)

# the only variables a run inherits (order 2.3); every *_API_KEY / ANTHROPIC_* / token is dropped
ENV_ALLOW = ("PATH", "HOME", "LANG", "LC_ALL", "TZ")
# Claude Code permission rule syntax (code.claude.com/docs/en/permissions): file-tool paths "./**" = the working directory
# (the job folder), "~/" = the run user's home; writes are matched by Edit(...) rules ("use Edit(docs/**) in place of
# Write(docs/**)"); deny rules are checked before allow rules, so a deny may never cover the job folder itself. Anything
# not allowed is denied in a `claude -p` run (--permission-mode dontAsk). Bash(python3 *) lets the skill's scripts run.
SKILL_NAME = "amw-a1-chart-analysis"
# plain string literals only: deploy/amwcc/setup.sh reads both tuples with ast (no import)
ALLOWED_TOOLS = ("Read(./**)", "Edit(./**)", "Bash(python3 *)", "Read(~/.claude/skills/amw-a1-chart-analysis/**)",
                 "Skill(amw-a1-chart-analysis)")
DISALLOWED_TOOLS = ("WebFetch", "WebSearch", "NotebookEdit", "mcp__*", "Bash(curl *)", "Bash(wget *)", "Bash(git *)",
                    "Bash(ssh *)", "Bash(scp *)", "Bash(nc *)", "Bash(pip *)", "Bash(pip3 *)", "Bash(python3 -m pip *)",
                    "Bash(npm *)", "Bash(sudo *)", "Edit(~/.claude/**)")

# job folder files (order section 3); TF file names per the order
BAR_FILES = {"1d": "bars_D.csv", "1h": "bars_1h.csv", "15m": "bars_15m.csv", "5m": "bars_5m.csv"}
BAR_COLUMNS = ("bar", "time", "open", "high", "low", "close", "volume")
CHAIN, PLAN_PREV, POSITIONS, SETTINGS, EVENT = "chain.json", "plan_prev.json", "positions.json", "settings.json", "event.json"
TASK, ANSWER, META = "task.md", "plan.json", "meta.json"
CHART = "chart_{tf}.png"                     # the code-drawn clean charts run.read would send to the API
REQUEST, RESULT = "run.request.json", "run.result.json"   # via=bridge: ATP writes the request, the host bridge the result
CLAIMED = "run.claimed"                     # via=bridge: the bridge writes it when it takes the request
HEARTBEAT = ".bridge.json"                  # via=bridge: <jobs_root>/.bridge.json {"pid", "ts"}, refreshed every 10 s


@dataclass(frozen=True)
class CCSettings:
    """Operational settings (owner settings in ATP's AMW A1 runner settings, `vision` sub-dict; provisional defaults)."""
    via: str = "bridge"                      # bridge (ATP in Docker -> host service) | sudo (host-run ATP) | direct (tests)
    run_as: str | None = "amwcc"             # Unix user the CLI runs as (sudo / bridge); None with via=direct
    runner: str = "/usr/local/bin/amwcc-run"  # root-owned wrapper the sudo rule allows (deploy/amwcc/)
    jobs_root: str = "/var/lib/amwcc/jobs"
    claude_bin: str = "claude"
    home: str = "/home/amwcc"
    model: str = "opus"                      # owner setting (Opus)
    max_turns: int = 40                      # provisional
    time_limit_s: int = 900                  # provisional 15 min (order section 3)
    keep_days: int = 14                      # provisional (order section 4)
    skill_dir: str = "/home/amwcc/.claude/skills/amw-a1-chart-analysis"


class ClaudeCodeError(Exception):
    """A Claude Code run that gave no usable answer. `kind`: limit | auth | timeout | crash | bad_output."""
    kind = "crash"

    def __init__(self, reason: str, *, reset_at: str | None = None, run: Mapping[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.reason, self.reset_at, self.run = reason, reset_at, dict(run or {})


class ClaudeLimitError(ClaudeCodeError):
    kind = "limit"


class ClaudeAuthError(ClaudeCodeError):
    kind = "auth"


class ClaudeTimeoutError(ClaudeCodeError):
    kind = "timeout"


class ClaudeCrashError(ClaudeCodeError):
    kind = "crash"


class ClaudeBadOutputError(ClaudeCodeError):
    kind = "bad_output"


# ------------------------------------------------------------------------------------------------ environment / argv
_MODES = ("bridge", "sudo", "direct")
PROMPT = ("Read task.md in this folder and follow it exactly. Write the answer JSON to plan.json in this folder, "
          "nothing else.")
BRIDGE_GRACE_S = 60          # via=bridge: wait this long past the time limit for run.result.json
BRIDGE_PICKUP_S = 60         # via=bridge: no run.claimed by then = the bridge is not running
HEARTBEAT_MAX_AGE_S = 60     # via=bridge: an older heartbeat = the bridge is not running
POLL_S = 1.0
DRILL_TIMEOUT_S = 5          # proof drill "timeout"
KILL_GRACE_S = 10            # SIGTERM -> SIGKILL on the time limit
CORRUPT = '{"status": "OK", "readings": [ <corrupt drill'          # drill "corrupt": not valid JSON
NO_BRIDGE = "Claude bridge not running on the VPS"
FILE_MODE, DIR_MODE = 0o660, 0o2770                                  # group-shared with the bridge user (setgid dirs)


def scrubbed_env(base: Mapping[str, str], *, home: str) -> dict[str, str]:
    """The environment of a run: ENV_ALLOW names from `base` only, HOME forced to `home`; never an API key."""
    env = {k: str(base[k]) for k in ENV_ALLOW if k in base and k != "HOME"}
    env["HOME"] = str(home)
    return env


def command(job_dir: Path, prompt: str, s: CCSettings) -> list[str]:
    """argv: [sudo -n -u <run_as> <runner> <job_dir> --] claude -p <prompt> --output-format json --model <m>
    --max-turns <n> --allowedTools ... --disallowedTools ... (no sudo part when run_as is None)."""
    argv = [s.claude_bin, "-p", prompt, "--output-format", "json", "--model", s.model, "--max-turns", str(int(s.max_turns)),
            "--permission-mode", "dontAsk", "--strict-mcp-config",
            "--allowedTools", *ALLOWED_TOOLS, "--disallowedTools", *DISALLOWED_TOOLS]
    if s.via == "sudo" and s.run_as:
        return ["sudo", "-n", "-u", s.run_as, s.runner, str(job_dir), "--", *argv]
    return argv


# ------------------------------------------------------------------------------------------------ files
def _chmod(p: Path, mode: int) -> None:
    try:
        os.chmod(p, mode)
    except OSError:                                   # a file the run user owns: its own umask (007) applies
        pass


def _mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    _chmod(p, DIR_MODE)
    return p


def _write(p: Path, data: str | bytes) -> None:
    """Replace `p` (unlink first: a file left by the run user is replaced, not written through) and make it group rw."""
    tmp = p.with_name(f".{p.name}.tmp")
    if isinstance(data, bytes):
        tmp.write_bytes(data)
    else:
        tmp.write_text(data, encoding="utf-8")
    _chmod(tmp, FILE_MODE)
    try:
        p.unlink()
    except FileNotFoundError:
        pass
    os.replace(tmp, p)


def _json_default(o: Any) -> Any:
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, (bytes, bytearray)):
        return f"<{len(o)} bytes>"
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def _dump(p: Path, obj: Any) -> None:
    _write(p, json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default) + "\n")


def _num(x: Any) -> str:
    try:
        return repr(float(x)) if x is not None and x != "" else ""
    except (TypeError, ValueError):
        return ""


def closed_rows(tf: str, src: list[dict], as_of: Any, count: int = 0, close_at: datetime | None = None) -> list[dict]:
    """The bars run.read's frame shows for `tf` (frames.build: started at or before as_of, the last `count`), without the
    live last bar, as the source dicts (their volume kept) with "t" parsed. Bar 0 here = bar 0 of the model's table."""
    rows = sorted(({**c, "t": frames._ts(c.get("t", c.get("timestamp")))} for c in src), key=lambda r: r["t"])
    if as_of is None:
        return rows[-count:] if count > 0 else rows
    now = frames._ts(as_of)
    rows = [r for r in rows if r["t"] <= now]
    rows = rows[-count:] if count > 0 else rows
    if rows and frames.build(tf, rows[-1:], as_of, 1, close_at=close_at).live:
        rows = rows[:-1]
    return rows


def _bars_csv(rows: list[dict], futures_volume: bool) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(BAR_COLUMNS)
    for n, r in enumerate(rows):
        vol = r.get("volume", r.get("v")) if futures_volume else None
        w.writerow([n, r["t"].isoformat(), _num(r["open"]), _num(r["high"]), _num(r["low"]), _num(r["close"]), _num(vol)])
    return out.getvalue()


def write_job(job_dir: Path, *, instrument: str, candles: Mapping[str, list[dict]], as_of: datetime | None, mode: str,
              data: Mapping[str, Any] | None, plan: Mapping[str, Any] | None, plan_status: str | None,
              correction: Mapping[str, Any] | None, break_event: Mapping[str, Any] | None,
              futures_volume: bool = True, close_at: datetime | None = None) -> None:
    """The read's inputs as files (BAR_FILES with closed bars only, CHAIN when data has rows, PLAN_PREV, POSITIONS,
    SETTINGS, EVENT). No secrets; nothing outside job_dir. `candles` are cut to the bars the read shows by `read()`;
    here only bars after as_of and a live last bar are left out. `futures_volume`: write the candles' "volume" (the
    near-month futures volume for an index, as the caller puts it on the candles); empty when the candles carry none."""
    _mkdir(job_dir)
    for key, src in (candles or {}).items():
        tf = frames.norm_tf(key)
        if tf not in BAR_FILES:
            continue
        _write(job_dir / BAR_FILES[tf], _bars_csv(closed_rows(tf, list(src or []), as_of, 0, close_at), futures_volume))
    d = dict(data or {})
    chain = d.get("chain")
    if isinstance(chain, dict) and chain.get("rows"):
        _dump(job_dir / CHAIN, chain)
    p = dict(plan or {})
    if isinstance(p.get("json"), dict):                     # a stored plan row {json, status, ...}
        plan_status = plan_status or p.get("status")
        p = p["json"]
    _dump(job_dir / PLAN_PREV, {"plan": p or None, "status": plan_status})
    _dump(job_dir / POSITIONS, d.get("trades") or [])
    _dump(job_dir / SETTINGS, d.get("settings") or {})
    c = dict(correction or {})
    _dump(job_dir / EVENT, {"instrument": str(instrument).upper(), "mode": str(mode or "FULL").upper(),
                            "break_event": dict(break_event) if break_event else None,
                            "correction": c.get("text") if c else None,
                            "as_of": frames._ts(as_of).isoformat() if as_of is not None else None})


# ------------------------------------------------------------------------------------------------ task.md
_IMG_LABELS = ((re.compile(r"^Image \d+: \S+ (\w+)$"), lambda m: CHART.format(tf=m.group(1))),
               (re.compile(r"^Reference (R\d+)\b"), lambda m: f"reference_{m.group(1)}.{{ext}}"),
               (re.compile(r"^Owner chart example (\d+)\b"), lambda m: f"owner_example_{m.group(1)}.{{ext}}"),
               (re.compile(r"^Owner chart$"), lambda m: "owner_chart.{ext}"))
_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}


def _get(b: Any, k: str, default: Any = None) -> Any:
    return b.get(k, default) if isinstance(b, Mapping) else getattr(b, k, default)


def _blocks(content: Any) -> list:
    return [{"type": "text", "text": content}] if isinstance(content, str) else list(content or [])


def _image_name(prev_text: str | None, media: str, used: set[str]) -> str:
    ext = _EXT.get(media, "png")
    name = None
    for rx, fn in _IMG_LABELS:
        m = rx.match((prev_text or "").strip())
        if m:
            name = fn(m).format(ext=ext)
            break
    if name is None or name in used:
        n = 1
        while f"image_{n}.{ext}" in used:
            n += 1
        name = f"image_{n}.{ext}"
    used.add(name)
    return name


def job_files(job_dir: Path) -> list[str]:
    skip = {TASK, ANSWER, META, REQUEST, RESULT, CLAIMED}
    return sorted(p.name for p in job_dir.iterdir()
                  if p.is_file() and not p.name.startswith((".", "call")) and p.name not in skip)


def render_task(job_dir: Path, req: Mapping[str, Any], call_no: int) -> str:
    """task.md for one model call: the request's system prompt + its messages in order (image blocks saved as PNG files in
    job_dir and named), the job folder's file list, the skill note, and the output contract: write ANSWER (the JSON the
    prompt's output section asks for, nothing else)."""
    used: set[str] = set()
    parts: list[str] = []
    for n, m in enumerate(req.get("messages") or [], 1):
        role = _get(m, "role")
        prev_text: str | None = None
        out: list[str] = []
        for b in _blocks(_get(m, "content")):
            kind = _get(b, "type")
            if kind == "text":
                prev_text = str(_get(b, "text") or "")
                out.append(prev_text)
            elif kind == "image":
                src = _get(b, "source") or {}
                media = str(_get(src, "media_type") or "image/png")
                name = _image_name(prev_text, media, used)
                _write(job_dir / name, base64.standard_b64decode(_get(src, "data") or ""))
                out.append(f"[Image file: {name} - look at it with the Read tool]")
                prev_text = None
        text = "\n\n".join(out)
        if role == "assistant":
            parts.append("## Your previous plan.json\n\n```json\n" + text.strip() + "\n```")
        elif n == 1:
            parts.append("## The read (charts, tables and inputs)\n\n" + text)
        else:
            parts.append("## Follow-up from ATP (answer this now)\n\n" + text)
    system = "\n\n".join(str(_get(b, "text") or "") for b in _blocks(req.get("system")) if _get(b, "type") == "text")
    files_list = "\n".join(f"- `{f}`" for f in job_files(job_dir))
    head = f"""# AMW A1 read - task (call {call_no})

## How to work in this job folder
- You work only inside this folder. These files hold the read's inputs:
{files_list}
- `bars_<tf>.csv`: closed bars only (columns {", ".join(BAR_COLUMNS)}). The bar numbers are the same as in the OHLC
  tables below (bar 0 = the first bar shown); the tables can add one live, still-forming bar at the end.
  For an index the volume column is the near-month futures volume; it is empty when no volume was given.
- `plan_prev.json`: the plan of record and its status. `positions.json`: open positions. `settings.json`: the owner's
  settings. `event.json`: why this read runs (mode, event, correction text). `chain.json`: the option chain, when given.
- `chart_<tf>.png`: the clean bar-numbered charts named in the read below.
- The AMW A1 skill ({SKILL_NAME}) is installed. You may run its Python scripts with python3 on the CSV files (for
  example its OHLC pipeline, which draws one PNG per timeframe; see the skill's SKILL.md and references/ohlc-pipeline.md),
  writing every output inside this folder. Look at the chart PNGs and at your own PNGs with the Read tool before you
  answer, and do the skill's review pass.
- No network, no other folders.

## Output contract
- Write your answer to `{ANSWER}` in this folder: exactly the one JSON object the instructions' output section asks
  for, with nothing before or after it (no prose, no code fences). Write nothing else to `{ANSWER}`.
- Do not change the input files. Your final chat reply may be one short line.

## Instructions (system)

{system}

"""
    task = head + "\n\n".join(parts) + "\n"
    _write(job_dir / TASK, task)
    return task


# ------------------------------------------------------------------------------------------------ the CLI result
_LIMIT = re.compile(r"hit your (?:\w+ )*limit|usage limit|session limit|weekly limit|spend limit|rate[_ ]limit"
                    r"|limit reached|limit_reached", re.IGNORECASE)
_RESET_EPOCH = re.compile(r"limit reached\|(\d{9,})")
_RESET = re.compile(r"resets?\s+(?:at\s+)?([^·\n\"]+?)(?:\s*[·\n\"]|$)", re.IGNORECASE)
_AUTH = re.compile(r"not logged in|please run /login|run /login|login expired|invalid api key|oauth token"
                   r"|token (?:has )?expired|failed to authenticate|authentication_failed|authentication failed"
                   r"|credit balance is too low|signed out|sign in again", re.IGNORECASE)


def _result_json(stdout: str) -> dict | None:
    text = (stdout or "").strip()
    if not text:
        return None
    for chunk in [text, *reversed(text.splitlines())]:
        try:
            obj = json.loads(chunk)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(obj, dict) and (obj.get("type") == "result" or "subtype" in obj or "is_error" in obj):
            return obj
        if isinstance(obj, list):                    # stream-like array: the last result message
            res = [o for o in obj if isinstance(o, dict) and o.get("type") == "result"]
            if res:
                return res[-1]
    return None


def _short(text: str, n: int = 240) -> str:
    return " ".join(str(text or "").split())[:n]


def classify(exit_code: int | None, stdout: str, stderr: str, *, timed_out: bool = False, limit_s: float = 0,
             call: int = 0) -> dict:
    """One CLI run -> its record {call, seconds, turns, usage, subtype, exit, session_id, cost_usd_reported, is_error,
    result}; raises the matching Claude*Error when the run gave no usable answer."""
    j = _result_json(stdout)
    run = {"call": call, "seconds": round(float((j or {}).get("duration_ms") or 0) / 1000.0, 1),
           "turns": int((j or {}).get("num_turns") or 0),
           "usage": {k: v for k, v in ((j or {}).get("usage") or {}).items() if isinstance(v, (int, float))},
           "subtype": (j or {}).get("subtype"), "exit": exit_code, "session_id": (j or {}).get("session_id"),
           "cost_usd_reported": (j or {}).get("total_cost_usd"), "is_error": bool((j or {}).get("is_error")),
           "result": _short((j or {}).get("result") or "", 300)}
    if timed_out:
        raise ClaudeTimeoutError(f"time limit of {int(limit_s)} s reached", run=run)
    failed = j is None or run["is_error"] or (exit_code not in (0, None))
    if failed:
        errs = [str(x) for x in (j or {}).get("errors") or []]
        pool = "\n".join([str((j or {}).get("result") or ""), *errs, str(stderr or ""),
                          "" if j is not None else str(stdout or "")])
        status = (j or {}).get("api_error_status")
        if _LIMIT.search(pool) or status == 429:
            m = _RESET.search(pool)
            reset = m.group(1).strip() if m else None
            if reset is None:                               # the older CLI form: "Claude AI usage limit reached|<epoch>"
                e = _RESET_EPOCH.search(pool)
                reset = e.group(1) if e else None
            raise ClaudeLimitError(f"Claude plan usage limit reached{f' (resets {reset})' if reset else ''}: "
                                   f"{_short(pool, 160)}", reset_at=reset, run=run)
        if _AUTH.search(pool) or status in (401, 403):
            raise ClaudeAuthError(f"Claude Code is not signed in: {_short(pool, 160)}", run=run)
        if j is None:
            raise ClaudeCrashError(f"no CLI result (exit {exit_code}): {_short(stderr or stdout, 200)}", run=run)
        if run["subtype"] not in ("success", "error_max_turns"):
            raise ClaudeCrashError(f"{run['subtype']} (exit {exit_code}): {_short(pool, 200)}", run=run)
        if run["subtype"] == "success":
            raise ClaudeCrashError(f"CLI error (exit {exit_code}): {_short(pool, 200)}", run=run)
    return run


def run_subprocess(argv: list[str], *, cwd: Path, env: Mapping[str, str], timeout: float) -> tuple[int, str, str, bool]:
    """Run the CLI in its own process group; on the time limit the whole group is stopped (SIGTERM, then SIGKILL).
    Returns (exit, stdout, stderr, timed_out)."""
    p = subprocess.Popen(argv, cwd=str(cwd), env=dict(env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                out, err = p.communicate(timeout=KILL_GRACE_S)
                break
            except subprocess.TimeoutExpired:
                out, err = "", ""
        return p.returncode if p.returncode is not None else -9, out or "", err or "", True


# ------------------------------------------------------------------------------------------------ the client
@dataclass
class _Block:
    text: str
    type: str = "text"


@dataclass
class _Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class _Message:
    content: list
    model: str
    stop_reason: str = "end_turn"
    usage: _Usage = field(default_factory=_Usage)         # plan billing: no API tokens / cost


class _Stream:
    def __init__(self, msg: _Message) -> None:
        self.msg = msg

    def __enter__(self) -> _Stream:  # noqa: PYI034
        return self

    def __exit__(self, *a: object) -> None:
        return None

    def get_final_message(self) -> _Message:
        return self.msg


class _Messages:
    def __init__(self, client: JobClient) -> None:
        self.client = client

    def stream(self, **req: Any) -> _Stream:
        return _Stream(self.client.call(req))

    def create(self, **req: Any) -> _Message:
        return self.client.call(req)


class JobClient:
    """Stands in for the anthropic client inside run.read: each messages call = one `claude -p` run in the job folder.
    `runs` collects per call {call, seconds, turns, usage, subtype, exit, session_id, cost_usd_reported}."""

    poll_s = POLL_S
    grace_s = BRIDGE_GRACE_S
    pickup_s = BRIDGE_PICKUP_S

    def __init__(self, job_dir: Path, s: CCSettings, *, runner: Callable[..., Any] | None = None,
                 drill: str | None = None) -> None:
        self.job_dir, self.s, self.runner, self.drill = job_dir, s, runner, drill
        self.runs: list[dict] = []
        self.failure: dict | None = None
        # a second run.read in the same folder (ATP's one transient retry) goes on numbering the calls
        self.offset = len(list(job_dir.glob("call*_cli.json"))) if job_dir.is_dir() else 0

    @property
    def beta(self) -> Any:
        return SimpleNamespace(messages=_Messages(self))

    @property
    def messages(self) -> _Messages:
        return _Messages(self)

    def time_limit(self) -> int:
        return DRILL_TIMEOUT_S if self.drill == "timeout" else int(self.s.time_limit_s)

    def _archive(self, k: int) -> None:
        for name in (TASK, ANSWER, REQUEST, RESULT, CLAIMED):
            p = self.job_dir / name
            if p.exists():
                os.replace(p, self.job_dir / f"call{k}_{name}")

    def call(self, req: Mapping[str, Any]) -> _Message:
        k = self.offset + len(self.runs) + 1
        if k > 1:
            self._archive(k - 1)                    # the previous call's task.md / plan.json -> call<k-1>_*
        render_task(self.job_dir, req, k)
        t0 = time.monotonic()
        try:
            if self.s.via == "bridge":
                code, out, err, timed_out = self._bridge(k)
            else:
                code, out, err, timed_out = self._local()
            _write(self.job_dir / f"call{k}_cli.json", out or "")
            run = classify(code, out, err, timed_out=timed_out, limit_s=self.time_limit(), call=k)
            answer = self.job_dir / ANSWER
            if run["subtype"] == "error_max_turns" and not answer.is_file():
                raise ClaudeCrashError(f"max turns ({self.s.max_turns}) reached without {ANSWER}", run=run)
        except ClaudeCodeError as e:
            self.runs.append({**({"call": k} | e.run), "wall_seconds": round(time.monotonic() - t0, 1),
                              "error": f"{type(e).__name__}: {e.reason}"})
            self.failure = {"kind": e.kind, "reason": e.reason, "reset_at": e.reset_at}
            raise
        run["wall_seconds"] = round(time.monotonic() - t0, 1)
        self.runs.append(run)
        if self.drill == "corrupt":
            _write(answer, CORRUPT)
        text = answer.read_text(encoding="utf-8") if answer.is_file() else ""
        return _Message(content=[_Block(text=text)], model=self.s.model)

    def _local(self) -> tuple[int | None, str, str, bool]:
        home = self.s.home
        if self.drill == "signout":
            home = str(_mkdir(self.job_dir / "home_signout"))
        env = scrubbed_env(os.environ, home=home)
        argv = command(self.job_dir, PROMPT, self.s)
        fn = self.runner or run_subprocess
        try:
            got = fn(argv, cwd=self.job_dir, env=env, timeout=self.time_limit())
        except subprocess.TimeoutExpired:
            return -9, "", "", True
        if isinstance(got, subprocess.CompletedProcess):
            return got.returncode, got.stdout or "", got.stderr or "", False
        code, out, err, *rest = got
        return code, out or "", err or "", bool(rest and rest[0])

    def bridge_alive(self) -> bool:
        """The host bridge's heartbeat (<jobs_root>/.bridge.json, "ts" in Unix seconds) is fresh."""
        try:
            hb = json.loads((Path(self.s.jobs_root) / HEARTBEAT).read_text(encoding="utf-8"))
            ts = hb.get("ts")
            t = float(ts) if isinstance(ts, (int, float)) else datetime.fromisoformat(str(ts)).timestamp()
        except (OSError, ValueError, TypeError, AttributeError):
            return False
        return time.time() - t <= HEARTBEAT_MAX_AGE_S

    def _bridge(self, k: int) -> tuple[int | None, str, str, bool]:
        limit = self.time_limit()
        result, claimed = self.job_dir / RESULT, self.job_dir / CLAIMED
        for p in (self.job_dir / REQUEST, result, claimed):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
        if not self.bridge_alive():
            raise ClaudeCrashError(NO_BRIDGE, run={"call": k})
        _dump(self.job_dir / REQUEST, {"prompt": PROMPT, "model": self.s.model, "max_turns": int(self.s.max_turns),
                                       "time_limit_s": limit, "drill": self.drill})
        start = time.monotonic()
        while True:
            if result.is_file():
                try:
                    got = json.loads(result.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    got = None
                if isinstance(got, dict):
                    return (got.get("exit"), str(got.get("stdout") or ""), str(got.get("stderr") or ""),
                            bool(got.get("timed_out")))
            waited = time.monotonic() - start
            if not claimed.exists() and (waited > self.pickup_s or not self.bridge_alive()):
                raise ClaudeCrashError(NO_BRIDGE, run={"call": k})
            if waited > limit + self.grace_s:
                raise ClaudeTimeoutError(f"time limit of {limit} s reached (no bridge result)", run={"call": k})
            time.sleep(self.poll_s)


# ------------------------------------------------------------------------------------------------ the read
_READ_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BAD_OUTPUT = "plan.json invalid after one retry"


def _windowed(candles: Mapping[str, list[dict]], as_of: Any, settings: Any, close_at: datetime | None) -> dict:
    """The bars each timeframe's frame shows in run.read (the same count), so the CSV bar numbers match the tables."""
    out = {}
    for key, src in (candles or {}).items():
        tf = frames.norm_tf(key)
        if tf is None:
            continue
        count = int(settings.bars.get(tf, settings.default_bars))
        rows = sorted(({**c, "t": frames._ts(c.get("t", c.get("timestamp")))} for c in src or []), key=lambda r: r["t"])
        if as_of is not None:
            rows = [r for r in rows if r["t"] <= frames._ts(as_of)]
        out[tf] = rows[-count:] if count > 0 else rows
    return out


def _sum_usage(runs: list[dict]) -> dict:
    tot: dict[str, float] = {}
    for r in runs:
        for k, v in (r.get("usage") or {}).items():
            if isinstance(v, (int, float)):
                tot[k] = tot.get(k, 0) + v
    return tot


def read(instrument: str, candles: Mapping[str, list[dict]], as_of: Any, *, read_id: str,
         cc: CCSettings | None = None, runner: Callable[..., Any] | None = None, drill: str | None = None,
         **kw: Any) -> dict:
    """run.read's result dict (kw = run.read's keywords except `client`) plus res["cc"] = {"job_dir", "runs", "seconds",
    "turns", "usage", "skill_version", "failure": None | {"kind", "reason", "reset_at"}}. A schema failure after the one retry
    adds the log line "model call failed: ClaudeBadOutputError: <reason>" so ATP takes the engine read. `drill` (proof
    only): "signout" | "timeout" | "corrupt"."""
    s = cc or CCSettings()
    if s.via not in _MODES:
        raise ValueError(f"CCSettings.via must be one of {_MODES}")
    rid = str(read_id)
    if not _READ_ID.match(rid) or ".." in rid:
        raise ValueError("read_id must be a plain folder name")
    kw.pop("client", None)                                          # never the API client on this backend
    job_dir = _mkdir(Path(s.jobs_root) / rid)
    settings = kw.get("settings") or run_mod.Settings()
    close_at = kw.get("close_at")
    write_job(job_dir, instrument=instrument, candles=_windowed(candles, as_of, settings, close_at), as_of=as_of,
              mode=str(kw.get("mode") or "FULL"), data=kw.get("data"), plan=kw.get("plan"),
              plan_status=kw.get("plan_status"), correction=kw.get("correction"), break_event=kw.get("break_event"),
              close_at=close_at)
    client = JobClient(job_dir, s, runner=runner, drill=drill)
    t0 = time.monotonic()
    res = run_mod.read(instrument, dict(candles), as_of, client=client, **kw)
    failure = client.failure if not res.get("ok") else None
    if not res.get("ok") and "could not be read twice" in str(res.get("note") or ""):
        res.setdefault("log", []).append(f"model call failed: ClaudeBadOutputError: {BAD_OUTPUT}")
        failure = {"kind": ClaudeBadOutputError.kind, "reason": BAD_OUTPUT, "reset_at": None}
    res["cc"] = {"job_dir": str(job_dir), "runs": client.runs,
                 "seconds": round(sum(float(r.get("wall_seconds") or r.get("seconds") or 0) for r in client.runs), 1),
                 "turns": sum(int(r.get("turns") or 0) for r in client.runs), "usage": _sum_usage(client.runs),
                 "skill_version": skill_version(s), "failure": failure, "drill": drill, "via": s.via,
                 "read_seconds": round(time.monotonic() - t0, 1)}
    _dump(job_dir / META, res["cc"])
    return res


def skill_version(s: CCSettings) -> str | None:
    """The pinned skill's version (plugin.json / SKILL.md of s.skill_dir), shown in every read's footer."""
    base = Path(s.skill_dir)
    for p in (base / "plugin.json", base / ".claude-plugin" / "plugin.json", base.parent.parent / ".claude-plugin" /
              "plugin.json", base.parent / ".claude-plugin" / "plugin.json"):
        try:
            v = json.loads(p.read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError, AttributeError):
            continue
        if v:
            return str(v)
    try:
        text = (base / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if m:
        v = re.search(r"^\s*version:\s*[\"']?([\w.+-]+)", m.group(1), re.MULTILINE)
        if v:
            return v.group(1)
    try:
        v2 = (base / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return v2 or None


def prune(jobs_root: Path, keep_days: int, now: datetime) -> int:
    """Delete job folders older than keep_days; returns how many."""
    root = Path(jobs_root)
    if not root.is_dir() or keep_days < 0:
        return 0
    cut = now.timestamp() - keep_days * 86400
    n = 0
    for p in root.iterdir():
        if p.name.startswith(".") or p.is_symlink() or not p.is_dir():
            continue
        try:
            if p.stat().st_mtime < cut:
                shutil.rmtree(p)
                n += 1
        except OSError:
            continue
    return n
