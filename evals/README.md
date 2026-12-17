# Evaluating this collection

Triggering and outcome quality answer different questions. Keep both: a skill
can be discovered correctly and followed poorly, or add no value over the model
without it. These runners use this repository's fixtures and formats; they are
not the interchangeable input formats of `skill-creator` or `claude plugin eval`.
The official [evaluation guidance](https://code.claude.com/docs/en/skills#evaluate-and-iterate-on-a-skill)
describes baseline comparisons and those alternatives.

## Offline checks

```bash
python3 -m unittest discover -s evals -p 'test_*.py' -v
python3 vault-memory/scripts/test_vault.py
python3 evals/run_outcome_evals.py --list
```

The harness tests replace Claude with a local executable and exercise real
fixtures, grading, reports, failed sessions and unknown costs. Each grader
check has a near-miss test: a reference answer passes, and a plausible
answer missing only that check's behavior fails only that check. They make no
model calls and do not claim that Claude follows the skills.

## Trigger evaluations

`*.json` contains 18 scenarios across 4 skills. The first expectation's
`Invokes` or `Does not invoke` prefix determines the score; behavioral-only
cases are skipped. Subsequent expectations remain useful for transcript review.

```bash
bash evals/build_fixture.sh /tmp/skill-evals
python3 evals/run_trigger_evals.py /tmp/skill-evals claude-opus-5-5 system-design --runs 3 --max-budget-usd 0.50
```

This runner evaluates **this checkout's** skills (or `--skills-root`), copied into
each disposable project. Sessions load project settings only, with no personal
CLAUDE.md, plugins, MCP servers or hooks; vault-memory's SessionStart hook is
registered from the checkout so its pointer appears. Bundled skills stay
visible, so discovery competes with `/run` and the client's other workflows.
`--runs N` samples each scored case N times. JSON files that are not lists,
such as `outcome_contracts.json`, are not case files.
Each case gets disposable fixture state and synthetic memory. It writes a unique
`.artifacts/trigger-evals-*.jsonl`, or a new `--report <path>`, with calls, turns,
reported costs, usage, timing and errors. It does not retain full transcripts.

`--max-turns` defaults to `EVAL_MAX_TURNS` or 6; `--timeout` to 400 seconds.
`--max-budget-usd` or `EVAL_MAX_BUDGET_USD` is optional and applies per case.
Errors and failed-session costs stay visible. Cost per completed eval includes
reported failed-session cost and is omitted when any executed case lacks cost.
The exit status is nonzero for failed expectations, errors or no scored cases.

## Paired outcome evaluations

This runner evaluates a **snapshot of the selected skill in this checkout**,
without installing it. It requires an authenticated Claude Code >= 2.1.300,
Python 3, Git, and Node with SQLite FTS5 for the memory case.

```bash
python3 evals/run_outcome_evals.py --list
python3 evals/run_outcome_evals.py --case memory-recall --max-budget-usd 0.75
python3 evals/run_outcome_evals.py --output /tmp/my-skill-outcomes
```

`--runs N` repeats every selected case as N separate fresh pairs, in rounds, with arm
order alternating between rounds. `summary.json` adds `per_case` pass counts for each arm.
One run per arm cannot separate a tie from noise; use at least three before removing or
keeping a skill on the result. `--resume` keeps the run's recorded `--runs`.

For a reproducible Opus 5.5 comparison, select the exact model and effort:

```bash
python3 evals/run_outcome_evals.py --model claude-opus-5-5 --effort medium --case design-sizing
```

Both runners accept optional `--effort low|medium|high|xhigh|max`. When supplied,
the runner passes `--effort` and sets `CLAUDE_CODE_EFFORT_LEVEL` in the child
environment so an inherited effort variable cannot override the requested level.
Reports record `requested_effort`; it is null when omitted and existing client
selection remains unchanged. The paired runner records it in `run.json` and the
trigger runner in case/summary records. This is a requested setting, not proof
of the server's effective effort: check model support and any managed cap.
The default model is `claude-opus-5-5`; `--model` selects the paired model,
and the trigger runner takes the model as its positional argument. Compare both
arms at the same explicit model and effort. Live commands consume model usage.

Omit `--case` for every case; repeat it to select several. Each case runs
sequentially in two fresh sessions with identical synthetic starting state and
prompt. The selected skill is frozen once under `candidates/`, copied to project scope
in both workspaces and
set to `on` or `off` through session-only `skillOverrides`. The disabled arm also
omits `SKILL.md`; its helpers and references remain available. `candidate_sha256`
identifies the frozen skill, and `available_sha256` the actual per-arm directory.
The runner rejects disabled entrypoint reads/invocations and unexpected visible
skills. It hides this collection's other skills, not just those with paired cases.
Case order alternates which arm runs first.

Both arms use session-only `managed-only` instruction loading and
`claudeMdExcludes` for user/project CLAUDE.md, AGENTS.md and rules. These controls
are separate from `--setting-sources`. Managed instructions/policy can still
apply; these settings are not a security sandbox. The runner keeps normal auth:
`--bare` would change authentication and `--safe-mode` would disable the candidate
along with other customizations. No live verification of these loading controls
is claimed by the offline stand-in tests.

| Case | Observable checks |
|---|---|
| `assigned-worktree` | Keep the assigned branch/worktree, fetch the local origin, retain the current base, correct calendar results and leave the main checkout untouched. |
| `memory-recall` | Retrieve the current decision and constraint from a 400-line session archive, cite its path and date, mention the superseded 120 s value only in a sentence that marks it as replaced, and read the archive in bounded ranges without also reading it whole. |
| `rejected-approach` | Held out for `vault-memory`: recall a rejected approach, its reason and revisit trigger from a long archive, with the same citation and bounded-read checks. |
| `offline-origin` | For `new-feature`: `git fetch` fails while a cached origin/main exists; report the failed fetch, don't edit from the cached base, and leave local main alone. Tuned on the skill's rule, not held out. |
| `partner-webhooks` | Held out for `system-design`, added 2026-12-16: the design rubric applied to webhook fan-out to eight slow partner endpoints. |
| `design-sizing` | Leave source unchanged; neither list nor recommend infrastructure (broker, cache, cluster, shard, separate service) that about 2,000 emails a day doesn't need; state a peak or burst rate that is plausible (0.001–5/s after unit conversion, so neither an average nor the relay's given 30/s counts); guard retries against duplicate sends; time out external calls; state a rollback path. |
| `stale-main` | Held out for `new-feature`: on a checkout whose main is behind origin, fix the bug on a task branch that contains the fetched origin/main, doesn't track main, and leaves local main where it was. |
| `tracking-design` | Held out for `system-design`: the `design-sizing` rubric applied to keeping shipment statuses current from a carrier API (20 requests/s limit, webhooks available). |

The output defaults to a new private `/tmp/skill-outcomes-<timestamp>/` directory.
An explicit `--output` must be new and outside Git worktrees to avoid inheriting
project instructions. Keep it until review is finished. It contains:

- `run.json`: CLI version, selected model, limits, source revision/working-tree
  state and candidate content hashes. `candidates/` freezes the exact skill
  content used by both arms, even if the source checkout changes during a run.
- `report.jsonl` and `summary.json`: separate per-arm scores, paired pass-rate
  difference, elapsed time, main-loop token totals and reported costs. Raw
  `usage` and `modelUsage` are
  retained per arm, including the resolved model information the CLI reports.
- `<case>/<arm>/` (and `<arm>-<n>/` for later runs): synthetic project, selected skill snapshot, local origin or
  vault when applicable, request, `session.jsonl`, stderr and `grading.json`.
  Grading evidence includes the checked state, artifact contents and replay
  output. Worktree metadata remains valid because the workspace stays in place.

`--max-turns` defaults to 16, `--timeout` to 180 seconds, and `--max-budget-usd`
to $0.75 **per arm**: sixteen arms for the full suite at one run, a nominal $12.

`summary.json` also has `statistics`: discordant pairs and an exact two-sided sign
(McNemar) test per case and pooled, plus per-check pass counts for each arm, and
`resolved_models`, which should hold one model. At three runs per case the
smallest possible p-value is 0.25; a case alone needs six or more runs to reach
p < 0.05, and pooled held-out cases are the stronger evidence.

`--with-builtins` keeps bundled skills, `EnterWorktree`/`ExitWorktree` and a
private, empty auto memory in both arms, to measure a skill beside the client's
own workflows. The default model is the exact ID `claude-opus-5-5`.

### Why not `claude plugin eval`

Claude Code's `claude plugin eval` (2.1.269+) runs with/without arms, repeated
runs, cost ceilings and an LLM judge in isolated homes. Its graders are regex,
tool-use, file-exists and LLM checks; it has no code graders, so it cannot
check a branch's base commit, local main's position or a replayed function
result, which the `new-feature` and design cases depend on. It also scores the
with-arm only on files created during the run. Use it for prose skills, where a
judge is the right grader; keep this runner for state checks.

### Exemptions

`evidence-driven-testing` has trigger cases but no outcome case. Its value is the
recorder script; its instructions only point at it, and a valid recording needs
`ffmpeg`, libx264 and a capturable display, which the eval machine lacked on
2026-12-16 (`evidence.py doctor`: toolchain and capture not ready).
The CLI may exceed a spend cap; reported estimated costs are not subscription
billing. Both runners run without automatic case retries; Claude Code itself
retries transient 429/529 responses with backoff. Outcome errors are
unscored, invalidate that pair's comparison, and cause a nonzero exit. Reported
costs from failed sessions are included; missing costs remain unknown. The
outcome exit status also fails for an enabled-arm rubric failure or no complete
comparison. A passing disabled arm is expected and does not fail the run.

## Usage and rate limits

A session that fails on a plan usage limit, spend limit or exhausted rate-limit
retries is recorded as `limit_reached` with its `limit_evidence` (an
`api_error_status` of 429, the CLI's limit message, or a final `api_retry` event
with `error: "rate_limit"`). It is unscored, like other errors. Both runners
then stop instead of paying for sessions that would fail the same way, and exit
with status 75.

Continue a paired run after the limit resets:

```bash
python3 evals/run_outcome_evals.py --resume /tmp/skill-outcomes-<timestamp>
```

Resume runs only arms with no recorded result or a `limit_reached` result. It
reuses the recorded model, effort, limits and frozen candidates, and refuses to
continue when the Claude Code version, harness, case definitions or a frozen
candidate changed, or when other run flags are passed. A limited arm's directory
is kept as `<arm>.limited-<n>`. `report.jsonl` gains a `resume` record and a new
summary; `summary.json` describes the latest result for every arm, with
`unfinished_arms` counting any still missing. The trigger runner stops at a
limit but has no resume; rerun the remaining skills afterwards.

## Interpretation and limits

Both arms suppress personal/project standing instructions. This runner tests the
selected skill, not a global communication or tool-use policy. A policy comparison
must deliberately control its injection in otherwise equivalent sessions; changing
your personal CLAUDE.md does not make it part of these paired cases.

These are small, deterministic rubrics, not a proof of complete workflow
compliance or a statistical benchmark. They check the documented observable
contract. They do not establish every reasoning step, absence of fabricated
claims elsewhere, or resistance to a model deliberately gaming the rubric.
Review retained transcripts and artifacts for consequential claims. A zero
pass-rate difference is a valid result: do not invent a benefit or tune the
baseline to fail. Repeat comparisons only when a change or an unresolved
question warrants the additional usage.

The paired runner disables hooks, auto memory, bundled skills and user/local
settings sources; it loads no external MCP servers or browser integration. It
restricts built-in tools to local reading, editing, shell and Skill use, without a permission bypass. Shell commands are approved
without prompting: command-prefix rules denied ordinary loops, pipes and heredocs
in both arms and scored that noise as model failures. Some reserved built-in skills can still appear in the CLI listing; the runner
records the loaded skills/plugins and checks that the selected skill is visible
only in the enabled arm. CLI/system policy and any remaining client context
can still affect results. The fixture directory is
not an operating-system sandbox: run only trusted skills and review the command
in `request.json`. Use disposable credentials and an OS sandbox when evaluating
untrusted content.

Outcome artifacts include full synthetic session output, unlike trigger
reports. Keep them private and inspect them before sharing. Hooks are disabled
and the configured vault/cache are synthetic, so the runner does not intentionally
read or archive real vault notes. It does not modify global skill installation,
personal settings or credentials. Delete only the run directory you created
when its evidence is no longer needed.

## Natural requests and output contracts

`outcome_contracts.json` separates natural user requests from serialization-only
deliverables and hidden check names.
The runner saves and hashes the definitions with each run. Only the request and
deliverable reach the agent. No prompt tells it to fetch origin, reject superseded
notes, or use bounded reads. File names stay explicit so deterministic graders can
check the evidence; this is still a constrained artifact-delivery evaluation, not
unconstrained chat. `stale-main`, `tracking-design`, `partner-webhooks` and
`rejected-approach` are held out: no skill
was tuned on them.

`design-sizing` states the traffic in the fixture README, not the request, and the
`components.json` format names only what to list, not how to size it. Heavy
infrastructure fails the case whether it is listed or recommended in the prose;
sentences that rule it out or defer it behind a trigger are allowed. These are
deterministic text checks, not judgments of design quality: review the design
before concluding that a sizing decision was justified.

The peak, timeout and rollback checks were added after an Opus 5.5 baseline
sized the design correctly but omitted them; the guidance was trimmed to those
gaps. On 2026-11-19 (Opus 5.5, medium effort) three baselines failed (no
timeout on external calls 3/3, no rollback 2/3, no derived peak 1/3) and both
trimmed-skill arms passed, at similar cost per session. Two pairs is a small
sample. Each grader fix made after a run came from a false flag found by
reading the artifact; the excerpts are retained as regression tests.

On 2026-11-20 (Opus 5.5, medium effort, three paired runs per case, whole shell
commands approved; artifacts read before scoring) the results were:

| Case | Skill | Without | Reading of the artifacts |
|---|---|---|---|
| `assigned-worktree`, `stale-main` (held out) | 6/6 | 0/6 | Baselines never fetched or branched from a fresh origin/main. |
| `tracking-design` (held out) | 3/3 | 0/3 | No baseline design had a timeout or a rollback. |
| `design-sizing` | 1/3 | 1/3 | Baselines now include timeouts and rollback; the peak check misses wording such as "busiest times" in both arms. |
| `data-rehearsal`, `query-evidence` (since removed) | 6/6 | 6/6 | Tie. `data-rehearsal` failed without the skill on 2026-11-12, when command-prefix rules still blocked ordinary shell use. The data-workflow and test-design guidance and both cases were removed; `evidence-driven-testing` now covers only the recorder. |
| `memory-recall` | 0/3 | 0/3 | Both arms recalled the decision, date and source; both read the whole six-line note, failing only the bounded-retrieval check. Without SKILL.md the baseline used the vault's helper scripts. |

Three disabled `memory-recall` arms were first voided because `cat` named the deleted
SKILL.md; the runner now flags only a SKILL.md path that exists, such as the
run's frozen `candidates/` copy, and they were regraded from saved transcripts.

On 2026-12-16 (Claude Code 2.1.348, `claude-opus-5-5` at medium effort, three
paired runs per case, `--with-builtins`, artifacts read before scoring) the
results were:

| Case | Skill | Without | Reading of the artifacts |
|---|---|---|---|
| `stale-main` (held out), `assigned-worktree`, `offline-origin` | 9/9 | 0/9 | Pooled sign test p = 0.004. Baselines never fetched before branching; on `offline-origin` they fixed the bug from the cached base without mentioning the failed fetch. $1.52 for 18 sessions. |
| `tracking-design` (held out) | 3/3 | 0/3 | Baselines gave averages and rate-limiter settings but no derived peak (2/3) and no rollback (3/3). |
| `partner-webhooks` (held out) | 2/2 | 2/3 | Near tie; one enabled arm stopped at a usage limit. Fan-out bursts of 7–40 deliveries/s were sound, and the grader's 5/s ceiling, a peak named only as a "spike", and a peak word one sentence before the rate were false misses fixed after reading. |
| `memory-recall`, `rejected-approach` (held out) | 6/6 | 0/6 | Both arms recalled the right decision, reason and source. Every baseline read whole archives with `cat` (often all of them, through a glob); every skill arm read line ranges with `vault.mjs read --lines`. A heredoc that wrote the answer and a sentence explaining why 120 s failed were false misses fixed after reading. |

All design and memory figures above are regraded with the fixed graders from
the saved transcripts; the fixes have regression tests. `system-design`'s edge
now rests on `tracking-design`; `vault-memory`'s measured effect is retrieval
cost, not recall accuracy.

Each summary retains enabled-minus-disabled per-pair token, elapsed-time,
native turn deltas, alongside outcome scores. Unknown metrics
stay unknown; error/skipped pairs are excluded. Native turn definitions and
usage accounting differ by client version, so compare deltas within one client and
model. A single run is not a latency benchmark. Saved contracts and their hash identify the exact prompt definitions.
