"""Measure skill triggering for this checkout in disposable, isolated fixtures.

    evals/build_fixture.sh /tmp/skill-evals
    python3 evals/run_trigger_evals.py /tmp/skill-evals [model] [skill ...]

Each case copies this checkout's skills into a disposable project and runs with
project settings only: no personal CLAUDE.md, plugins, MCP servers or hooks
except vault-memory's own SessionStart hook. Bundled skills stay on, so a case
measures discovery against the client's own workflows. Reports contain
metadata, not full transcripts. Trigger scores do not measure workflow compliance.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

from claude_session import EFFORT_LEVELS, LIMIT_ERROR, positive_number, run_session


EVALS = Path(__file__).resolve().parent
DEFAULT_MODEL = "claude-opus-5-5"


def case_files():
    """Trigger case files hold a JSON list; other JSON here (outcome contracts) is not a case file."""
    for path in sorted(EVALS.glob("*.json")):
        cases = json.loads(path.read_text())
        if isinstance(cases, list):
            yield path.stem, cases


def isolated_settings(case_root, cwd, vault, skills_root):
    # Mirrors the paired runner's isolation, but keeps bundled skills visible and
    # registers vault-memory's start hook from this checkout so its pointer appears.
    hook = skills_root / "vault-memory" / "scripts" / "vault.mjs"
    settings = {
        "autoMemoryEnabled": False,
        "claudeMdExcludes": ["**/CLAUDE.md", "**/CLAUDE.local.md", "**/AGENTS.md", "**/.claude/rules/**"],
        "pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "managed-only"}}},
        "env": {"AGENT_VAULT": str(vault), "VAULT_MEMORY_EXCLUDE": "",
                "XDG_CACHE_HOME": str(Path(case_root) / "cache")},
    }
    if hook.is_file():
        settings["hooks"] = {"SessionStart": [{"hooks": [
            {"type": "command", "command": f"node {hook} hook", "timeout": 30}]}]}
    return settings


def run_case(query, skill, args):
    with tempfile.TemporaryDirectory(prefix="skill-eval-") as case_root:
        name = "agent-skills" if skill == "vault-memory" else "webapp"
        cwd = Path(case_root) / name
        shutil.copytree(args.fixture_root / name, cwd)
        for entry in sorted(args.skills_root.glob("*/SKILL.md")):
            shutil.copytree(entry.parent, cwd / ".claude" / "skills" / entry.parent.name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        vault = cwd if skill == "vault-memory" else Path(case_root) / "vault"
        settings = isolated_settings(case_root, cwd, vault, args.skills_root)
        command = [
            "claude", "-p", query, "--model", args.model,
            "--max-turns", str(args.max_turns),
            "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--setting-sources", "project", "--settings", json.dumps(settings),
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-chrome",
            "--permission-mode", "default", "--permission-prompts", "none",
        ]
        if args.max_budget_usd is not None:
            command += ["--max-budget-usd", str(args.max_budget_usd)]
        env = dict(os.environ, **settings["env"])
        if args.effort is not None:
            command += ["--effort", args.effort]
            env["CLAUDE_CODE_EFFORT_LEVEL"] = args.effort
        record, _ = run_session(command, cwd=cwd, timeout=args.timeout, env=env)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_root", type=Path)
    parser.add_argument("model", nargs="?", default=DEFAULT_MODEL)
    parser.add_argument("skills", nargs="*")
    parser.add_argument("--skills-root", type=Path, default=EVALS.parent,
                        help="Folder whose */SKILL.md skills are copied into each case (default: this checkout)")
    parser.add_argument("--runs", type=int, default=1,
                        help="Fresh sessions per case; one sample cannot separate a miss from noise")
    parser.add_argument("--effort", choices=EFFORT_LEVELS,
                        help="Pin requested effort; otherwise keep client defaults")
    parser.add_argument("--max-turns", type=int, default=os.environ.get("EVAL_MAX_TURNS", "6"))
    parser.add_argument("--timeout", type=positive_number, default=400)
    parser.add_argument("--max-budget-usd", type=positive_number,
                        default=os.environ.get("EVAL_MAX_BUDGET_USD"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    parser.add_argument("--report", type=Path,
                        default=Path(".artifacts") / f"trigger-evals-{stamp}.jsonl")
    args = parser.parse_args()
    if args.max_turns < 1:
        parser.error("--max-turns must be a positive integer")
    if args.runs < 1:
        parser.error("--runs must be a positive integer")
    args.skills_root = args.skills_root.resolve()

    cases = []
    for skill, entries in case_files():
        if args.skills and skill not in args.skills:
            continue
        for index, case in enumerate(entries, 1):
            for run in range(1, args.runs + 1):
                cases.append((skill, index, run, case))
    if not cases:
        parser.error("no matching eval cases")

    args.report.parent.mkdir(parents=True, exist_ok=True)
    counts = dict(passed=0, failed=0, errors=0, skipped=0)
    observed_cost, cost_reported = 0.0, 0
    limited = None
    with args.report.open("x", encoding="utf-8") as report:
        for skill, index, run, case in cases:
            expected = case["expected_behavior"][0]
            should = (True if expected.startswith("Invokes") else
                      False if expected.startswith("Does not invoke") else None)
            record = dict(type="case", skill=skill, case=index, run=run, model=args.model,
                          requested_effort=args.effort,
                          expected_trigger=should, max_turns=args.max_turns,
                          max_budget_usd=args.max_budget_usd, timeout=args.timeout)
            if should is None:
                if run > 1:
                    continue
                counts["skipped"] += 1
                record.update(status="skipped", error="no_trigger_expectation")
            else:
                record.update(run_case(case["query"], skill, args))
                if record["error"]:
                    counts["errors"] += 1
                    record["status"] = "error"
                else:
                    hit = (skill in record["invoked"]) == should
                    counts["passed" if hit else "failed"] += 1
                    record["status"] = "pass" if hit else "fail"
                cost = record["total_cost_usd"]
                if isinstance(cost, (int, float)) and math.isfinite(cost) and cost >= 0:
                    observed_cost += cost
                    cost_reported += 1
            report.write(json.dumps(record) + "\n")
            report.flush()
            detail = record.get("error") or f"got={record.get('invoked') or '-'}"
            print(f"{record['status'].upper():7} {skill:28} {detail} | {case['query'][:55]}", flush=True)
            if record.get("error") == LIMIT_ERROR:
                # Later cases would fail the same way; stop instead of paying for them.
                limited = record
                break

        completed = counts["passed"] + counts["failed"]
        executed = completed + counts["errors"]
        missing = executed - cost_reported
        summary = dict(
            type="summary", **counts, executed=executed, model=args.model, runs=args.runs,
            stopped_at_limit=bool(limited),
            requested_effort=args.effort,
            observed_cost_usd=round(observed_cost, 8) if cost_reported else None,
            cost_reported_cases=cost_reported, cost_missing_cases=missing,
            cost_per_completed_eval_usd=(round(observed_cost / completed, 8)
                                         if completed and not missing else None),
        )
        report.write(json.dumps(summary) + "\n")
    print(f"\n{counts['passed']}/{completed} trigger expectations met "
          f"({counts['errors']} errored, {counts['skipped']} skipped; model={args.model})")
    cost_label = f"${observed_cost:.6f}" if cost_reported else "unknown"
    print(f"Reported estimated cost: {cost_label}; {missing} cases missing cost. Report: {args.report}")
    if limited:
        print(f"Stopped at a usage or rate limit ({limited['limit_evidence']}); rerun after it resets.",
              file=sys.stderr)
        return 75
    return int(bool(counts["failed"] or counts["errors"] or not completed))


if __name__ == "__main__":
    raise SystemExit(main())
