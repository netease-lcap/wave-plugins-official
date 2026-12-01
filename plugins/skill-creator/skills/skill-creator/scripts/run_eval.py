#!/usr/bin/env python3
"""Run trigger evaluation for a skill description (Wave port).

Tests whether a skill's description makes the model trigger — i.e. call the
`Skill` tool for it — on a set of queries, and reports a trigger rate per query.

How one skill is isolated: wave's `--skills <names>` allowlist (a wave
extension; Claude Code has no equivalent) narrows the session's available
skills down to the candidate alone, so the description under test is the only
thing in the list the model can trigger. Each query runs in its own throwaway
project whose `.wave/skills/<unique>/SKILL.md` carries that description, with
`--no-session-persistence` so a batch of hundreds of runs leaves no transcripts
and no session entries behind.

Trigger detection reads wave's own stream-json events (`tool/begin` /
`tool/delta` / `tool/start`), not Claude Code's `stream_event` envelope — see
`docs/specs/automation/headless-eval.md` in wave-agent for the event shapes.
"""

import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from scripts.utils import parse_skill_md

# Tools whose arguments can name the skill under test: `Skill` is the direct
# trigger, `Read` is how a model sometimes reaches for a SKILL.md by path.
TRIGGER_TOOLS = ("Skill", "Read")

# A trigger test only needs the first couple of model requests: either the model
# reaches for the skill early or it never will. Capping the runs keeps a
# non-triggering query from spending its whole timeout wallowing, and
# `--max-turns` (a wave flag) reports the stop as `error_max_turns`, which the
# detector reads as "did not trigger".
DEFAULT_MAX_TURNS = 6


class TriggerDetector:
    """Feeds one run's stream-json events and answers "did it trigger?"."""

    def __init__(self, target: str):
        self.target = target
        # tool_use_id -> tool name, for the calls we are still watching
        self.watching: dict[str, str] = {}
        # tool_use_id -> accumulated parameter JSON (streamed deltas)
        self.pending: dict[str, str] = {}
        self.triggered = False

    def feed(self, event: dict) -> bool:
        """Consume one event; returns True once the target skill was triggered."""
        if self.triggered:
            return True
        if event.get("type") != "tool":
            return False

        subtype = event.get("subtype")
        tool_use_id = event.get("tool_use_id") or ""
        name = event.get("name") or ""

        if subtype == "begin":
            # The tool appeared, its parameters are still streaming in.
            if name in TRIGGER_TOOLS:
                self.watching[tool_use_id] = name
                self.pending[tool_use_id] = ""
            return False

        if subtype == "delta":
            if tool_use_id in self.watching:
                self.pending[tool_use_id] += event.get("input_delta") or ""
                if self.target in self.pending[tool_use_id]:
                    self.triggered = True
            return self.triggered

        if subtype == "start":
            # Parameters are complete: judge on the parsed input, which is what
            # the model actually asked for.
            if tool_use_id in self.watching:
                self.watching.pop(tool_use_id, None)
                self.pending.pop(tool_use_id, None)
                if _matches(name, event.get("input") or {}, self.target):
                    self.triggered = True
            elif name in TRIGGER_TOOLS and _matches(name, event.get("input") or {}, self.target):
                self.triggered = True
            return self.triggered

        if subtype == "end":
            self.watching.pop(tool_use_id, None)
            self.pending.pop(tool_use_id, None)
        return False


def _matches(tool_name: str, tool_input: dict, target: str) -> bool:
    """Whether this tool call names the skill under test."""
    if tool_name == "Skill":
        return target in str(tool_input.get("skill_name") or "")
    if tool_name == "Read":
        return target in str(tool_input.get("file_path") or "")
    return False


def write_candidate_skill(project: Path, name: str, description: str) -> None:
    """Drop the candidate skill into the throwaway project's `.wave/skills/`."""
    skill_dir = project / ".wave" / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    # YAML block scalar: descriptions routinely contain quotes and colons.
    indented = "\n  ".join(description.split("\n"))
    (skill_dir / "SKILL.md").write_text(
        f"---\n"
        f"name: {name}\n"
        f"description: |\n"
        f"  {indented}\n"
        f"---\n\n"
        f"# {name}\n\n"
        f"{description}\n"
    )


def _drain(stdout, events: "queue.Queue[str | None]") -> None:
    """Reader thread: pushes stdout lines, then None at EOF.

    A thread instead of `select` because select on pipes is POSIX-only and half
    of the people running this skill are on Windows.
    """
    try:
        for line in stdout:
            events.put(line)
    finally:
        events.put(None)


def run_single_query(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    model: str | None = None,
    cli: str = "wave",
    max_turns: int | None = DEFAULT_MAX_TURNS,
) -> bool:
    """Run one query against the candidate description; True if it triggered."""
    unique_id = uuid.uuid4().hex[:8]
    clean_name = f"{skill_name}-skill-{unique_id}"
    project = Path(tempfile.mkdtemp(prefix=f"wave-trigger-{unique_id}-"))

    try:
        write_candidate_skill(project, clean_name, skill_description)

        cmd = [
            cli,
            "-p",
            query,
            "--output-format",
            "stream-json",
            "--include-partial-messages",
            "--skills",
            clean_name,
            "--no-session-persistence",
            # The run is already confined to a throwaway directory; asking for
            # permission in print mode would just stall the batch.
            "--permission-mode",
            "bypassPermissions",
        ]
        if model:
            cmd.extend(["--model", model])
        if max_turns:
            cmd.extend(["--max-turns", str(max_turns)])

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            cwd=str(project),
        )

        events: "queue.Queue[str | None]" = queue.Queue()
        reader = threading.Thread(
            target=_drain, args=(process.stdout, events), daemon=True
        )
        reader.start()

        detector = TriggerDetector(clean_name)
        deadline = time.time() + timeout
        try:
            while time.time() < deadline:
                try:
                    line = events.get(timeout=1.0)
                except queue.Empty:
                    continue
                if line is None:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if detector.feed(event):
                    return True
                if event.get("type") == "result":
                    break
        finally:
            # Kill on every exit path (match, result, timeout, exception).
            if process.poll() is None:
                process.kill()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass

        return detector.triggered
    finally:
        shutil.rmtree(project, ignore_errors=True)


def run_eval(
    eval_set: list[dict],
    skill_name: str,
    description: str,
    num_workers: int,
    timeout: int,
    runs_per_query: int = 1,
    trigger_threshold: float = 0.5,
    model: str | None = None,
    cli: str = "wave",
    max_turns: int | None = DEFAULT_MAX_TURNS,
) -> dict:
    """Run the full eval set and return results."""
    results = []

    with ProcessPoolExecutor(max_workers=num_workers) as executor:
        future_to_info = {}
        for item in eval_set:
            for run_idx in range(runs_per_query):
                future = executor.submit(
                    run_single_query,
                    item["query"],
                    skill_name,
                    description,
                    timeout,
                    model,
                    cli,
                    max_turns,
                )
                future_to_info[future] = (item, run_idx)

        query_triggers: dict[str, list[bool]] = {}
        query_items: dict[str, dict] = {}
        for future in as_completed(future_to_info):
            item, _ = future_to_info[future]
            query = item["query"]
            query_items[query] = item
            if query not in query_triggers:
                query_triggers[query] = []
            try:
                query_triggers[query].append(future.result())
            except Exception as e:
                print(f"Warning: query failed: {e}", file=sys.stderr)
                query_triggers[query].append(False)

    for query, triggers in query_triggers.items():
        item = query_items[query]
        trigger_rate = sum(triggers) / len(triggers)
        should_trigger = item["should_trigger"]
        if should_trigger:
            did_pass = trigger_rate >= trigger_threshold
        else:
            did_pass = trigger_rate < trigger_threshold
        results.append({
            "query": query,
            "should_trigger": should_trigger,
            "trigger_rate": trigger_rate,
            "triggers": sum(triggers),
            "runs": len(triggers),
            "pass": did_pass,
        })

    passed = sum(1 for r in results if r["pass"])
    total = len(results)

    return {
        "skill_name": skill_name,
        "description": description,
        "results": results,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Run trigger evaluation for a skill description")
    parser.add_argument("--eval-set", required=True, help="Path to eval set JSON file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--description", default=None, help="Override description to test")
    parser.add_argument("--num-workers", type=int, default=10, help="Number of parallel workers")
    parser.add_argument("--timeout", type=int, default=60, help="Timeout per query in seconds")
    parser.add_argument("--runs-per-query", type=int, default=3, help="Number of runs per query")
    parser.add_argument("--trigger-threshold", type=float, default=0.5, help="Trigger rate threshold")
    parser.add_argument("--model", default=None, help="Model for the eval runs (default: user's configured model)")
    parser.add_argument("--cli", default=os.environ.get("WAVE_CLI", "wave"), help="Wave CLI executable (default: wave, or $WAVE_CLI)")
    parser.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS, help=f"Cap model requests per run (wave --max-turns, default {DEFAULT_MAX_TURNS})")
    parser.add_argument("--verbose", action="store_true", help="Print progress to stderr")
    args = parser.parse_args()

    eval_set = json.loads(Path(args.eval_set).read_text())
    skill_path = Path(args.skill_path)

    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    name, original_description, content = parse_skill_md(skill_path)
    description = args.description or original_description

    if args.verbose:
        print(f"Evaluating: {description}", file=sys.stderr)

    output = run_eval(
        eval_set=eval_set,
        skill_name=name,
        description=description,
        num_workers=args.num_workers,
        timeout=args.timeout,
        runs_per_query=args.runs_per_query,
        trigger_threshold=args.trigger_threshold,
        model=args.model,
        cli=args.cli,
        max_turns=args.max_turns,
    )

    if args.verbose:
        summary = output["summary"]
        print(f"Results: {summary['passed']}/{summary['total']} passed", file=sys.stderr)
        for r in output["results"]:
            status = "PASS" if r["pass"] else "FAIL"
            rate_str = f"{r['triggers']}/{r['runs']}"
            print(f"  [{status}] rate={rate_str} expected={r['should_trigger']}: {r['query'][:70]}", file=sys.stderr)

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
