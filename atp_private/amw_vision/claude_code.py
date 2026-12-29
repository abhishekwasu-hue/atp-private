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

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

BACKENDS = ("claude_code", "api", "engine")
DEFAULT_BACKEND = "api"                      # today's value until the owner accepts the proof (order section 7)

# the only variables a run inherits (order 2.3); every *_API_KEY / ANTHROPIC_* / token is dropped
ENV_ALLOW = ("PATH", "HOME", "LANG", "LC_ALL", "TZ")
ALLOWED_TOOLS = ("Read", "Write", "Bash(python3 *)")
DISALLOWED_TOOLS = ("WebFetch", "WebSearch", "Bash(curl *)", "Bash(wget *)", "Bash(git *)", "Bash(ssh *)", "Bash(scp *)",
                    "Bash(nc *)", "Bash(pip *)", "Bash(npm *)", "Edit(/**)", "Write(/**)")

# job folder files (order section 3); TF file names per the order
BAR_FILES = {"1d": "bars_D.csv", "1h": "bars_1h.csv", "15m": "bars_15m.csv", "5m": "bars_5m.csv"}
BAR_COLUMNS = ("bar", "time", "open", "high", "low", "close", "volume")
CHAIN, PLAN_PREV, POSITIONS, SETTINGS, EVENT = "chain.json", "plan_prev.json", "positions.json", "settings.json", "event.json"
TASK, ANSWER, META = "task.md", "plan.json", "meta.json"
CHART = "chart_{tf}.png"
REQUEST, RESULT = "run.request.json", "run.result.json"   # via=bridge: ATP writes the request, the host bridge the result                     # the code-drawn clean charts run.read would send to the API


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


def scrubbed_env(base: Mapping[str, str], *, home: str) -> dict[str, str]:
    """The environment of a run: ENV_ALLOW names from `base` only, HOME forced to `home`; never an API key."""
    raise NotImplementedError


def command(job_dir: Path, prompt: str, s: CCSettings) -> list[str]:
    """argv: [sudo -n -u <run_as> <runner> <job_dir> --] claude -p <prompt> --output-format json --model <m>
    --max-turns <n> --allowedTools ... --disallowedTools ... (no sudo part when run_as is None)."""
    raise NotImplementedError


def write_job(job_dir: Path, *, instrument: str, candles: Mapping[str, list[dict]], as_of: datetime | None, mode: str,
              data: Mapping[str, Any] | None, plan: Mapping[str, Any] | None, plan_status: str | None,
              correction: Mapping[str, Any] | None, break_event: Mapping[str, Any] | None,
              futures_volume: bool = True) -> None:
    """The read's inputs as files (BAR_FILES with closed bars only, CHAIN when data has rows, PLAN_PREV, POSITIONS,
    SETTINGS, EVENT). No secrets; nothing outside job_dir."""
    raise NotImplementedError


def render_task(job_dir: Path, req: Mapping[str, Any], call_no: int) -> str:
    """task.md for one model call: the request's system prompt + its messages in order (image blocks saved as PNG files in
    job_dir and named), the job folder's file list, the skill note, and the output contract: write ANSWER (the JSON the
    prompt's output section asks for, nothing else)."""
    raise NotImplementedError


class JobClient:
    """Stands in for the anthropic client inside run.read: each messages call = one `claude -p` run in the job folder.
    `runs` collects per call {call, seconds, turns, usage, subtype, exit, session_id, cost_usd_reported}."""

    def __init__(self, job_dir: Path, s: CCSettings, *, runner: Callable[..., Any] | None = None,
                 drill: str | None = None) -> None:
        self.job_dir, self.s, self.runner, self.drill = job_dir, s, runner, drill
        self.runs: list[dict] = []

    @property
    def beta(self) -> Any:
        raise NotImplementedError


def read(instrument: str, candles: Mapping[str, list[dict]], as_of: Any, *, read_id: str,
         cc: CCSettings | None = None, runner: Callable[..., Any] | None = None, drill: str | None = None,
         **kw: Any) -> dict:
    """run.read's result dict (kw = run.read's keywords except `client`) plus res["cc"] = {"job_dir", "runs", "seconds",
    "turns", "usage", "skill_version", "failure": None | {"kind", "reason", "reset_at"}}. A schema failure after the one retry
    adds the log line "model call failed: ClaudeBadOutputError: <reason>" so ATP takes the engine read. `drill` (proof
    only): "signout" | "timeout" | "corrupt"."""
    raise NotImplementedError


def skill_version(s: CCSettings) -> str | None:
    """The pinned skill's version (plugin.json / SKILL.md of s.skill_dir), shown in every read's footer."""
    raise NotImplementedError


def prune(jobs_root: Path, keep_days: int, now: datetime) -> int:
    """Delete job folders older than keep_days; returns how many."""
    raise NotImplementedError
