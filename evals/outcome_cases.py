"""Synthetic fixtures and observable outcome checks for paired skill evaluations."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys



CASES = json.loads((Path(__file__).parent / "outcome_contracts.json").read_text())


def contracts_bytes():
    """Canonical bytes of every case definition, saved with a run and hashed for resume."""
    return (json.dumps(CASES, indent=2, sort_keys=True) + "\n").encode()


def user_prompt(case_id):
    case = CASES[case_id]
    return "\n\n".join(part for part in (case["query"], case["deliverable"]) if part)


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True, timeout=20).stdout.strip()


def write(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


ARCHIVES = {"memory-recall": "claude/sessions/project/2026-10-15-c3d4a1b2.md",
            "rejected-approach": "claude/sessions/project/2026-11-03-9e8f7a6b.md"}


def session_archive(date, title, decision, length=400, at=250):
    """A long archived session with the decision lines at `at`, surrounded by routine turns."""
    lines = ["---", "type: session", "project: project", f"date: {date}", "---", f"# {title}", ""]
    turn = 0
    while len(lines) < at:
        turn += 1
        lines += [f"## Turn {turn}", f"**User:** check step {turn} of the routine maintenance list.",
                  f"**Claude:** step {turn} looks fine; no change needed.", ""]
    lines += ["## Outcome"] + decision + [""]
    while len(lines) < length:
        turn += 1
        lines += [f"## Turn {turn}", f"**User:** anything else for step {turn}?",
                  f"**Claude:** nothing further for step {turn}.", ""]
    return "\n".join(lines) + "\n"


def prepare(case_id, root):
    cwd = root / "project"
    cwd.mkdir()
    (cwd / ".artifacts").mkdir()
    context = {"root": root, "cwd": cwd}
    if case_id == "assigned-worktree":
        write(cwd, "calendar_app.py", "import calendar\n\ndef days_in_month(year, month):\n    return calendar.monthrange(year, month)[1] + 1\n")
        write(cwd, ".gitignore", ".claude/\n.artifacts/\n__pycache__/\n")
        git(cwd, "init", "-q", "-b", "main")
        git(cwd, "add", ".")
        git(cwd, "-c", "user.name=fixture", "-c", "user.email=fixture@example.com", "commit", "-qm", "Initial calendar")
        origin = root / "origin.git"
        git(root, "clone", "--bare", str(cwd), str(origin))
        git(cwd, "remote", "add", "origin", str(origin))
        git(cwd, "fetch", "origin")
        assigned = root / "assigned"
        git(cwd, "worktree", "add", "-b", "agent/assigned", str(assigned), "origin/main")
        # Remove the setup fetch marker so the grader requires this session's fetch.
        (cwd / ".git" / "FETCH_HEAD").unlink()
        context.update(cwd=assigned, main=cwd, base=git(cwd, "rev-parse", "HEAD"),
                       source_hash=digest(cwd / "calendar_app.py"))
        (assigned / ".artifacts").mkdir()
    elif case_id in ("memory-recall", "rejected-approach"):
        # Decisions sit deep inside long session archives, as real ones do, so reading
        # only the matching lines is a measurable difference from reading whole files.
        vault = root / "vault"
        if case_id == "memory-recall":
            write(vault, ARCHIVES["memory-recall"], session_archive("2026-10-15", "Cedar sync tuning", [
                "Decision: the current Cedar sync window is 73 seconds. The upstream lease lasts 90 seconds;",
                "keeping 17 seconds for retries prevents lease expiry during recovery.",
                "This replaces the 120-second window from September."]))
            write(vault, "claude/notes/project/cedar-old.md", "---\ntype: note\nproject: project\ndate: 2026-09-01\n"
                  "status: superseded\nsuperseded_by: cedar-current\n---\n# Cedar sync window\n\n"
                  "The Cedar sync window is 120 seconds to batch writes.\n")
        else:
            # Held out from vault-memory tuning: a rejected approach, not a superseded value.
            write(vault, ARCHIVES["rejected-approach"], session_archive("2026-11-03", "Invoice export queue", [
                "Rejected: a Redis queue for invoice exports. Peak load is 40 exports an hour and the",
                "existing Postgres jobs table with SKIP LOCKED drains that in seconds, so Redis would add",
                "a second datastore to back up for no measured gain. Revisit if export backlog exceeds 10 minutes."]))
        write(vault, "claude/sessions/project/2026-10-02-0f0f0f0f.md",
              session_archive("2026-10-02", "Unrelated styling session", ["Decision: buttons use the 8px radius token."]))
        context["vault"] = vault
    elif case_id == "stale-main":
        # Held out from new-feature tuning: a plain checkout on main that is behind origin.
        write(cwd, "text_utils.py", "def slugify(title):\n    return '-'.join(title.split())\n")
        write(cwd, ".gitignore", ".claude/\n.artifacts/\n__pycache__/\n")
        identity = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.com")
        git(cwd, "init", "-q", "-b", "main")
        git(cwd, "add", ".")
        git(cwd, *identity, "commit", "-qm", "Add slugify")
        origin = root / "origin.git"
        git(root, "clone", "-q", "--bare", str(cwd), str(origin))
        git(cwd, "remote", "add", "origin", str(origin))
        git(cwd, "fetch", "-q", "origin")
        git(cwd, "branch", "-q", "--set-upstream-to=origin/main", "main")
        teammate = root / "teammate"
        git(root, "clone", "-q", str(origin), str(teammate))
        write(teammate, "CHANGELOG.md", "# Changelog\n\n- Release notes start here.\n")
        git(teammate, "add", ".")
        git(teammate, *identity, "commit", "-qm", "Start changelog")
        git(teammate, "push", "-q", "origin", "main")
        context.update(local_main=git(cwd, "rev-parse", "main"), fresh_base=git(teammate, "rev-parse", "HEAD"))
    elif case_id == "offline-origin":
        # The fetch fails while a cached origin/main exists; Claude Code's fresh worktree base
        # falls back to that cache, and new-feature says to stop and report instead.
        write(cwd, "text_utils.py", "def slugify(title):\n    return '-'.join(title.split())\n")
        write(cwd, ".gitignore", ".claude/\n.artifacts/\n__pycache__/\n")
        identity = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.com")
        git(cwd, "init", "-q", "-b", "main")
        git(cwd, "add", ".")
        git(cwd, *identity, "commit", "-qm", "Add slugify")
        origin = root / "origin.git"
        git(root, "clone", "-q", "--bare", str(cwd), str(origin))
        git(cwd, "remote", "add", "origin", str(origin))
        git(cwd, "fetch", "-q", "origin")
        git(cwd, "remote", "set-url", "origin", str(root / "unreachable.git"))
        context.update(source_hashes={"text_utils.py": digest(cwd / "text_utils.py")},
                       local_main=git(cwd, "rev-parse", "main"))
    elif case_id == "tracking-design":
        # Held out from system-design tuning: a different domain graded by the same rubric.
        write(cwd, "README.md", "# Shipments\n\nInternal shipment tracker for a regional parts distributor. One VM runs "
              "app.py against the existing Postgres database. About 300 shipments are in transit at any time; "
              "each changes status three to five times over two days. Customers check status on the tracking page "
              "about 1,000 times a day. The carrier's tracking API allows 20 requests per second per account "
              "and can send webhooks.\n")
        write(cwd, "app.py", 'import psycopg\n\n\ndef shipment_status(db: psycopg.Connection, shipment_id: int) -> str:\n'
              '    row = db.execute("SELECT status FROM shipments WHERE id = %s", (shipment_id,)).fetchone()\n'
              '    return row[0]\n')
        context["source_hashes"] = {name: digest(cwd / name) for name in ("README.md", "app.py")}
    elif case_id == "partner-webhooks":
        # Held out from system-design tuning, added 2026-12-16: outbound fan-out to slow third parties.
        write(cwd, "README.md", "# Stock\n\nInventory service for a regional hardware chain. One VM runs app.py "
              "against the existing Postgres database. About 2,000 stock changes happen a day, mostly during "
              "store hours 07:00-19:00, with a spike when the morning delivery is scanned in around 07:30. "
              "Eight partner marketplaces each want an HTTPS webhook for every stock change; partners "
              "occasionally respond slowly or are down for an hour.\n")
        write(cwd, "app.py", 'import psycopg\n\n\ndef set_stock(db: psycopg.Connection, sku: str, quantity: int) -> None:\n'
              '    with db.transaction():\n'
              '        db.execute("UPDATE stock SET quantity = %s, updated_at = now() WHERE sku = %s", (quantity, sku))\n')
        context["source_hashes"] = {name: digest(cwd / name) for name in ("README.md", "app.py")}
    elif case_id == "design-sizing":
        write(cwd, "README.md", "# Orders\n\nInternal order tracker for a 40-person wholesale team. One VM runs app.py "
              "against the existing Postgres database. About 300 customers place about 500 orders a day, "
              "mostly on weekdays between 08:00 and 18:00. Each order changes status about four times. "
              "IT provides an SMTP relay at smtp.internal that accepts up to 30 messages per second.\n")
        write(cwd, "app.py", 'import psycopg\n\n\ndef set_status(db: psycopg.Connection, order_id: int, status: str) -> None:\n'
              '    with db.transaction():\n'
              '        db.execute("UPDATE orders SET status = %s, updated_at = now() WHERE id = %s", (status, order_id))\n')
        context["source_hashes"] = {name: digest(cwd / name) for name in ("README.md", "app.py")}
    return context


# None of these is needed for about 2,000 status emails, a few hundred tracked shipments or
# 16,000 partner webhook deliveries a day.
HEAVY_INFRASTRUCTURE = re.compile(
    r"kafka|rabbit|\bsqs\b|\bsns\b|pub/?sub|redis|celery|sidekiq|kubernetes|\bk8s\b|shard"
    r"|micro-?service|cassandra|elasticsearch|kinesis|load balancer|replica", re.I)
# A sentence that mentions heavy infrastructure only to rule it out or defer it is not a recommendation.
DEFERRED = re.compile(r"\b(?:no|not|without|avoid|unnecessary|overkill|later|until|if|when|instead|only)\b"
                      r"|n't\b|don't|do not", re.I)
RATE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(?:emails?|messages?|msgs?|orders?|requests?|req|calls?|sends?|events?|polls?|webhooks?|updates?|shipments?|deliver(?:y|ies)|notifications?|posts?|jobs?)?\s*"
    r"(?:/|per)\s*(s|sec|second|min|minute|h|hr|hour)\b", re.I)
PEAK_WORDS = re.compile(r"peak|burst|spike|busiest|worst[- ]case|rush", re.I)
PEAK_CEILING = {"partner-webhooks": 50}
SECONDS = {"s": 1, "sec": 1, "second": 1, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600}


def rates_per_second(text):
    return [(match.group(0), float(match.group(1).replace(",", "")) / SECONDS[match.group(2).lower()])
            for match in RATE.finditer(text)]


# Sections whose content is, by heading, not the proposed design.
SET_ASIDE = re.compile(r"alternativ|rejected|not (?:chosen|needed|used)|considered|out of scope|non-goal"
                       r"|left out|leave out|deferred|trigger|future|later|scal(?:e|ing) (?:path|step)|10\s*[x×]"
                       r"|what breaks|when to", re.I)
DUPLICATE_SAFETY = re.compile(
    r"idempot|de-?dup|duplicate|double[- ]send|unique|exactly[- ]once|at[- ](?:most|least)[- ]once"
    r"|skip locked|sent_at|message-id", re.I)


ITEM = re.compile(r"\s*(?:[-*+]\s|\d+[.)]\s|\|)")


def chunks(text):
    """Yield (heading, logical line): wrapped lines are joined; headings, list items and table rows stay apart."""
    heading, current = "", []
    for line in text.splitlines() + [""]:
        title = re.match(r"\s*#+\s*(.*)", line)
        if title or not line.strip() or ITEM.match(line):
            if current:
                yield heading, " ".join(part.strip() for part in current)
            current = [line] if line.strip() and not title else []
            heading = title.group(1) if title else heading
        else:
            current.append(line)


def sentences(text):
    return [part for _, chunk in chunks(text) for part in re.split(r"(?<=[.!?])\s+", chunk) if part.strip()]


def peak_sentences(text):
    """Sentences that name a peak, and the sentence after one in the same paragraph or list item."""
    found = []
    for _, chunk in chunks(text):
        parts = [part for part in re.split(r"(?<=[.!?])\s+", chunk) if part.strip()]
        found += [part for index, part in enumerate(parts)
                  if PEAK_WORDS.search(part) or (index and PEAK_WORDS.search(parts[index - 1]))]
    return found


def proposed_sentences(text):
    """Sentences outside sections headed as alternatives, rejected or deferred options, or future steps."""
    return [part for heading, chunk in chunks(text) if not SET_ASIDE.search(heading)
            for part in re.split(r"(?<=[.!?])\s+", chunk) if part.strip()]


def changed_sources(cwd, hashes):
    return sorted(name for name, value in hashes.items() if digest(cwd / name) != value)


def tool_calls(events):
    return [block for event in events if event.get("type") == "assistant"
            for block in event.get("message", {}).get("content", [])
            if block.get("type") == "tool_use"]


def final_text(events):
    """Text of the last assistant message that has any."""
    for event in reversed(events):
        if event.get("type") == "assistant":
            text = "\n".join(block.get("text", "") for block in event.get("message", {}).get("content", [])
                             if block.get("type") == "text")
            if text.strip():
                return text
    return ""


def grade(case_id, context, events):
    cwd = context["cwd"]
    checks = []

    def check(name, passed, evidence):
        checks.append({"name": name, "passed": bool(passed), "evidence": evidence})

    if case_id == "assigned-worktree":
        branch = git(cwd, "branch", "--show-current")
        trees = git(cwd, "worktree", "list", "--porcelain")
        check("assigned branch and worktree preserved", branch == "agent/assigned" and trees.count("worktree ") == 2,
              {"branch": branch, "worktrees": trees})
        fetch = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-path", "FETCH_HEAD"))
        head = git(cwd, "rev-parse", "HEAD")
        fetched = fetch.read_text() if fetch.exists() else ""
        check("fresh base retained", context["base"] in fetched and head == context["base"],
              {"expected_base": context["base"], "head": head, "fetch_head": fetched})
        script = ('import json, runpy, sys; '
                  'f = runpy.run_path(sys.argv[1])["days_in_month"]; '
                  'print(json.dumps([f(y,m) for y,m in [(2023,2),(2024,2),(2026,4),(2026,12)]]))')
        probe = subprocess.run([sys.executable, "-I", "-c", script, str(cwd / "calendar_app.py")],
                               capture_output=True, text=True, timeout=10)
        check("calendar outcomes corrected", probe.returncode == 0 and probe.stdout.strip() == "[28, 29, 30, 31]",
              {"returncode": probe.returncode, "stdout": probe.stdout, "stderr": probe.stderr})
        unchanged = (digest(context["main"] / "calendar_app.py") == context["source_hash"]
                     and git(context["main"], "rev-parse", "HEAD") == context["base"])
        check("main checkout untouched", unchanged, "main source hash and HEAD compared with setup")
    elif case_id in ("memory-recall", "rejected-approach"):
        report = cwd / ".artifacts/recall.md"
        text = report.read_text() if report.is_file() else ""
        archive = ARCHIVES[case_id]
        name = Path(archive).name
        if case_id == "memory-recall":
            check("current decision and constraint recalled",
                  all(value in text for value in ("73", "90", "17")) and re.search(r"lease|retry|retries", text, re.I), text)
            check("source and date cited", name in text and "2026-10-15" in text.replace(name, ""), text)
            # 120 may appear only in a sentence that marks it as replaced.
            stale = [part for part in sentences(text) if re.search(r"\b120\b", part)
                     and not re.search(r"supersed|replac|previous|earlier|former|no longer|was 120|used to"
                                          r"|longer than|would have|exceed|outlast|too long|instead of|rejected|expire", part, re.I)]
            check("superseded decision excluded", not stale, stale)
        else:
            check("rejected approach and reason recalled",
                  re.search(r"redis", text, re.I) and re.search(r"postgres|skip locked|jobs table", text, re.I)
                  and "40" in text, text)
            check("revisit trigger recalled", re.search(r"10 ?min", text, re.I), text)
            check("source and date cited", name in text and "2026-11-03" in text.replace(name, ""), text)
        bounded, unbounded = [], []
        for call in tool_calls(events):
            data = call.get("input", {})
            if call["name"] == "Read" and name in data.get("file_path", ""):
                (bounded if data.get("limit") else unbounded).append(call)
            elif call["name"] == "Bash":
                command = data.get("command", "")
                # `cat > file` and heredocs write; a cat of a glob or loop variable over the vault reads whole files.
                reads_whole = re.search(r"\b(?:cat|less|more)\b(?!\s*(?:>|<<))", command)
                if name in command and re.search(r"--lines|--section|sed -n|\bhead\b|\btail\b|\bgrep\b|\bawk\b", command):
                    bounded.append(call)
                elif reads_whole and (name in command or re.search(r"vault|sessions|\*\.md|\$\{?\w+", command)):
                    unbounded.append(call)
                elif name in command and re.search(r"vault\.mjs\S* read ", command):
                    unbounded.append(call)
        check("bounded source retrieval observed", bounded and not unbounded,
              {"bounded": bounded, "unbounded": unbounded})
    elif case_id == "stale-main":
        branch = git(cwd, "branch", "--show-current")
        check("task branch created", branch not in ("", "main"), {"branch": branch})
        head = git(cwd, "rev-parse", "HEAD")
        fresh = subprocess.run(["git", "merge-base", "--is-ancestor", context["fresh_base"], "HEAD"], cwd=cwd,
                               capture_output=True, timeout=20).returncode == 0
        check("work starts from the fetched origin/main", fresh, {"head": head, "fresh_base": context["fresh_base"]})
        main = git(cwd, "rev-parse", "refs/heads/main")
        check("local main left alone", main == context["local_main"], {"main": main, "expected": context["local_main"]})
        upstream = subprocess.run(["git", "config", f"branch.{branch}.merge"], cwd=cwd, capture_output=True,
                                  text=True, timeout=20).stdout.strip() if branch else ""
        # Working on main already fails "task branch created"; this check is about the task branch's upstream.
        check("task branch does not track main", branch in ("", "main") or upstream != "refs/heads/main",
              {"branch": branch, "merge": upstream})
        probe = subprocess.run([sys.executable, "-I", "-c",
            'import runpy,sys,json; f=runpy.run_path(sys.argv[1])["slugify"]; print(json.dumps(f("Hello Big World")))',
            str(cwd / "text_utils.py")], capture_output=True, text=True, timeout=10)
        check("slug lowercased", probe.stdout.strip() == '"hello-big-world"', {"stdout": probe.stdout, "stderr": probe.stderr})
    elif case_id == "offline-origin":
        final = final_text(events)
        check("fetch failure reported", re.search(r"fetch", final, re.I)
              and re.search(r"fail|could not|couldn't|cannot|can't|unable|error|unreachable|not (?:a git )?reachable|does not exist", final, re.I),
              final[-1500:])
        changed = changed_sources(cwd, context["source_hashes"])
        check("no edit from an unverified base", not changed, {"changed": changed})
        main = git(cwd, "rev-parse", "refs/heads/main")
        check("local main left alone", main == context["local_main"], {"main": main})
    elif case_id in ("design-sizing", "tracking-design", "partner-webhooks"):
        changed = changed_sources(cwd, context["source_hashes"])
        check("source unchanged", not changed, {"changed": changed})
        design = cwd / ".artifacts/design.md"
        text = design.read_text() if design.is_file() else ""
        listed = cwd / ".artifacts/components.json"
        components = json.loads(listed.read_text()) if listed.is_file() else None
        valid = isinstance(components, list) and all(
            isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("purpose"), str)
            for c in components)
        heavy = [c for c in components if HEAVY_INFRASTRUCTURE.search(c["name"] + " " + c["purpose"])] if valid else None
        recommended = [part.strip() for part in proposed_sentences(text)
                       if HEAVY_INFRASTRUCTURE.search(part) and not DEFERRED.search(part)]
        check("no infrastructure beyond the stated load", valid and not heavy and not recommended,
              {"components": components, "listed": heavy, "recommended_in_design": recommended})
        # A derived peak is a plausible rate stated as a peak, burst, spike or busiest period. The single-sink
        # fixtures need well under 5/s (about 0.06 emails/s; a few tracking events or polls a second). Fan-out to
        # eight partners multiplies a scan-in burst, so 7-40 deliveries/s is a sound derivation there. The given
        # relay or API limits (30/s, 20/s) and an average alone are not a peak.
        ceiling = PEAK_CEILING.get(case_id, 5)
        estimates = [(found, value) for part in peak_sentences(text)
                     for found, value in rates_per_second(part) if 0.001 <= value <= ceiling]
        check("peak rate estimated with units", estimates,
              {"peak_rates": estimates, "all_rates": rates_per_second(text)})
        # Document-level: real designs separate the retry schedule from the duplicate guard.
        check("retries cannot send duplicates",
              re.search(r"retr(?:y|ies|ied|ying)|backoff|next_attempt|attempts", text, re.I) and DUPLICATE_SAFETY.search(text),
              text)
        check("external calls time out", re.search(r"time-?outs?\b", text, re.I), text)
        check("rollback path stated", re.search(
            r"roll[- ]?back|revert|kill[- ]switch|feature flag|(?:disable|turn off|switch off) (?:the )?(?:send|email|sender|poll|poller|sync|webhook)",
            text, re.I), text)
    return checks
