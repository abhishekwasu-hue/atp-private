# AMW-CC shared interface (owner order 15, section 8: fixed by the lead before the workstreams start)

## Seam
ATP `backend/app/amw_vision/live.py`, the two `P.run.read(INSTRUMENT, candles, as_of, **kw)` calls (the read and its one
transient retry). With `vision_backend`:
- `api`: unchanged (BYOK client).
- `claude_code`: `P.cc.read(INSTRUMENT, candles, as_of, read_id=key, cc=<CCSettings from the owner settings>, drill=job.get("drill"), **kw_without_client)`,
  where `P.cc` = `atp_private.amw_vision.claude_code` (None when the private package is older: then the read is skipped with a log line,
  never the API). No BYOK key / spend check for this backend.
- `engine`: no model call; `FB.fallback(..., kind="engine", reason="vision_backend = engine")`.
The result dict is run.read's; everything after the call is unchanged.

## Private module `atp_private/amw_vision/claude_code.py` (signatures in the file)
- `read()` makes `<jobs_root>/<read_id>/`, calls `write_job`, then `run.read(..., client=JobClient(job_dir, cc, ...))`.
- `JobClient.beta.messages.stream(**req)` -> context manager -> `get_final_message()` -> a message object with
  `.content=[text block with the plan.json text]`, `.stop_reason="end_turn"`, `.usage` (zeros: plan billing, no API cost),
  `.model=cc.model`. Each call: archive the previous call's `task.md` / `plan.json` as `call<k>_task.md` / `call<k>_plan.json`,
  `render_task`, run `command()` with `scrubbed_env()` and `timeout=time_limit_s`, read the CLI JSON result
  (`--output-format json`: type, subtype, is_error, result, num_turns, duration_ms, usage, session_id, total_cost_usd), then
  `plan.json`. Missing `plan.json` -> return its text as empty (the existing parser + schema retry handle it).
- Errors raised inside the call (run.read logs them as `model call failed: <Name>: <reason>`):
  `ClaudeLimitError` (usage limit; `reset_at` when the CLI names it), `ClaudeAuthError` (signed out / login needed / auth),
  `ClaudeTimeoutError` (time limit), `ClaudeCrashError` (non-zero exit, unreadable CLI output, max turns without plan.json).
- After run.read: not ok + note "could not be read twice" -> append log line
  `model call failed: ClaudeBadOutputError: plan.json invalid after one retry` (engine read in ATP).
- `res["cc"] = {"job_dir", "runs", "seconds", "turns", "usage", "skill_version", "failure"}`; `meta.json` in the job folder
  holds the same.
- Job folder files: `bars_D.csv bars_1h.csv bars_15m.csv bars_5m.csv` (columns bar,time,open,high,low,close,volume; closed bars;
  index volume = the near-month futures volume ATP's supply already puts on the candles), `chain.json` (when data has chain rows),
  `plan_prev.json` ({plan, status}), `positions.json` (data["trades"]), `settings.json` (data["settings"]), `event.json`
  ({mode, break_event, correction text, as_of}), `task.md`, `chart_<tf>.png`, `plan.json` (Claude's answer), `meta.json`.
  The plan.json schema = the existing prompt's output section; the drawing items (labels / lines / zones / levels) are part of
  that JSON and drawn by output.mechanical + draw (no separate draw_<tf>.json needed).
- Drills (proof only, job field `drill`): `signout` (run with an empty HOME -> real auth error), `timeout` (time limit 5 s),
  `corrupt` (plan.json overwritten with invalid JSON after each call -> one retry, then bad_output).

## ATP side names
- `app/amw_vision/live_store.py` `LiveSettings`: `backend: str = "api"`, `cc_model: str = "opus"`, `cc_max_turns: int = 40`,
  `cc_time_limit_min: int = 15`, `cc_keep_days: int = 14`; stored keys in the `vision` sub-dict: `vision_backend`, `cc_model`,
  `cc_max_turns`, `cc_time_limit_min`, `cc_keep_days`. Owner only: `S.backend_for(ls, owner_org: bool) -> str` returns "api"
  for a non-owner org and `claude_code` is refused there (A1).
- `app/amw_vision/fallback.py` (A3): kinds `cc_limit`, `cc_auth`, `cc_timeout`, `cc_crash`, `cc_bad_output`, `engine`
  (from the error names `ClaudeLimitError` ... `ClaudeBadOutputError`, checked BEFORE the anthropic status mapping); none is
  TRANSIENT; Telegram reasons per order section 5 ("Claude limit reached - engine read; next Claude read after <reset>",
  "Claude Code needs a new login on the VPS", time limit / crash reason, "plan.json invalid after one retry - engine read").
- `app/amw_vision/cc_backend.py` (A3): `settings_of(ls) -> CCSettings`, `cost_line(res, day, ls) -> str`
  ("Claude plan: n reads, m min today" + caps; no rupee / $ cost), `async record(s, key, res) -> None` (duration, turns,
  usage, skill version, job folder per read), `async maybe_prune(s, now, ls) -> int` (once a day).
- Job override (proof): `job["backend"]` ("claude_code" honoured for the owner only), `job["drill"]`.
- Proof script (A5): `backend/scripts/amw_cc_proof.py` (queues FULL / CHECK / REVISE / BREAK with backend claude_code, and the drills).
- VPS (A4): `deploy/amwcc/` (setup script, `amwcc-run` wrapper, Claude Code settings.json, sudoers line), runbook
  `docs/deploy/AMW_CC_RUNBOOK.md`; jobs root `/var/lib/amwcc/jobs` (group shared with the ATP service user, setgid).

## Change 1 (lead, after A4's finding): the ATP worker runs in Docker (user appuser) -> host bridge
- `CCSettings.via`: "bridge" (default, production) | "sudo" (host-run ATP) | "direct" (tests / local).
- bridge: the job folder root `/var/lib/amwcc/jobs` is mounted into the worker at the same path (rw, group amwjobs).
  JobClient writes `<job>/run.request.json` = {"prompt", "model", "max_turns", "time_limit_s", "drill"} - NEVER argv or
  tool flags; the root-owned host service `amwcc-bridge` (deploy/amwcc/) validates the job dir (direct child of the root, not
  a symlink), builds the claude argv ITSELF from a root-owned copy of the fixed tool lists (the same values as
  ALLOWED_TOOLS / DISALLOWED_TOOLS, installed by setup.sh from the repo), clamps max_turns / time_limit_s to its own maximum,
  runs `runuser -u amwcc -- /usr/local/bin/amwcc-run <job> -- <argv>` with the time limit, and writes `<job>/run.result.json`
  = {"exit", "stdout", "stderr", "seconds", "timed_out"}. JobClient polls for run.result.json until time_limit_s + a grace,
  then raises ClaudeTimeoutError (bridge not answering -> ClaudeCrashError "Claude bridge not running on the VPS").
- `command()` stays the argv builder for "sudo" / "direct" and is what the bridge mirrors (one test compares them).
- Drills pass through the request: signout -> the bridge runs with HOME = an empty dir in the job folder; timeout -> 5 s.

## Change 2 (lead, from A4's doc check)
- DISALLOWED_TOOLS: drop "Edit(/**)" and "Write(/**)" (a single "/" is relative to the settings source and deny beats allow:
  they could block plan.json). The folder limit comes from amwcc's settings.json (deploy/amwcc): working-directory read /
  write limits + the skill dir as an additional directory, dontAsk / deny instead of prompting, bypass mode disabled.
- Tool lists: setup.sh parses ALLOWED_TOOLS / DISALLOWED_TOOLS from claude_code.py (ast, no import) into /etc/amwcc/tools.json.
- Bridge runs as amwcc (not root). JobClient: job folder 2770, files 0660; before each call unlink run.request.json,
  run.result.json, run.claimed; write run.request.json atomically (temp + rename); the bridge writes run.claimed, then
  run.result.json; heartbeat <jobs_root>/.bridge.json {"pid","ts"} every 10 s - ts older than 60 s -> ClaudeCrashError
  "Claude bridge not running on the VPS" at once. prune skips dot names.
- skill_version: <skill_dir>/plugin.json "version" (setup copies it there).
