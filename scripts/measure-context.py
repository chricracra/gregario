#!/usr/bin/env python3
"""Measures the fixed context cost of one request, with the same flags the bot uses (standard library only).

It runs a trivial question through `claude -p` several times and reads the real token usage reported by the API:
input + cache written + cache read = the size of the context sent with every step of the bot.
A run only counts if every MCP server that connected in some run also connected in that run
(a connector that is slow to start would make the number look better or worse than it is).
Limits: `-p` does not load the Telegram channel plugin and has no conversation, so this is the FIXED cost per request,
not the growth of a real chat. Run via scripts/measure-context.sh.
For tests: CLAUDE_BIN replaces the claude program.
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("GREGARIO_ROOT") or Path(__file__).resolve().parent.parent)
PROMPT = "Reply with the single word: ok"
SECRET_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")


def claude_command():
    binary = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not binary:
        sys.exit("claude not found in the PATH")
    return binary


def run_claude(args, flags, timeout):
    env = {k: v for k, v in os.environ.items() if k not in SECRET_VARS}
    return subprocess.run([claude_command(), "-p", *args, "--no-session-persistence", *flags], capture_output=True, text=True,
                          timeout=timeout, stdin=subprocess.DEVNULL, env=env, cwd=str(ROOT))


def one_run(flags, timeout):
    """Returns a dict with the context size and the MCP server statuses, or None if the run failed."""
    proc = run_claude([PROMPT, "--output-format", "stream-json", "--verbose"], flags, timeout)
    info = {"servers": {}, "tools": None, "skills": None, "agents": [], "model": None, "total": None}
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            info["servers"] = {s.get("name"): s.get("status") for s in event.get("mcp_servers", [])}
            info["tools"] = len(event.get("tools", []))
            info["skills"] = len(event.get("skills", []) or [])
            info["agents"] = event.get("agents", [])
            info["model"] = event.get("model")
        elif event.get("type") == "result":
            usage = event.get("usage") or {}
            info["total"] = sum(int(usage.get(k, 0) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            info["output"] = int(usage.get("output_tokens", 0) or 0)
            info["cost"] = event.get("total_cost_usd")
    return info if info["total"] is not None else None


def mark_validity(attempts):
    """A run is valid when every server that connected in at least one run is connected in it."""
    connected = {name for r in attempts for name, status in r["servers"].items() if status == "connected"}
    for r in attempts:
        r["missing"] = sorted(name for name in connected if r["servers"].get(name) != "connected")
        r["valid"] = not r["missing"]
    return connected


def measure(flags, runs, timeout):
    """Takes runs until `runs` valid ones are collected (at most 2*runs+2 attempts)."""
    attempts = []
    for _ in range(2 * runs + 2):
        result = one_run(flags, timeout)
        if result:
            attempts.append(result)
        connected = mark_validity(attempts)
        if sum(1 for r in attempts if r["valid"]) >= runs:
            break
    connected = mark_validity(attempts)
    return attempts, [r for r in attempts if r["valid"]], sorted(connected)


def context_report(flags, timeout):
    """The category table of /context (informational: the numbers vary a little between runs)."""
    proc = run_claude(["/context", "--output-format", "text"], flags, timeout)
    rows = [l for l in proc.stdout.splitlines()
            if re.match(r"\| (System prompt|System tools|MCP server instructions|MCP tools|Custom agents|Memory files|Skills|Messages) ", l)]
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="Measures the fixed context cost of one request")
    parser.add_argument("--runs", type=int, default=3, help="valid runs to take the median of (default 3)")
    parser.add_argument("--timeout", type=int, default=150, help="seconds per run")
    parser.add_argument("--no-report", action="store_true", help="skip the /context category table")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--label", default="", help="label shown in the output")
    parser.add_argument("flags", nargs="*", help="flags passed to claude (after --)")
    args = parser.parse_args(argv)
    collected, valid, connected = measure(args.flags, args.runs, args.timeout)
    totals = [r["total"] for r in valid]
    result = {"label": args.label, "flags": args.flags, "median": int(statistics.median(totals)) if totals else None,
              "valid_runs": len(valid), "all_runs": [r["total"] for r in collected], "discarded": [r["total"] for r in collected if not r["valid"]],
              "connected_servers": connected, "model": (valid or collected or [{}])[0].get("model"),
              "tools": (valid or collected or [{}])[0].get("tools"), "skills": (valid or collected or [{}])[0].get("skills"),
              "agents": (valid or collected or [{}])[0].get("agents")}
    if not args.no_report:
        result["context_rows"] = context_report(args.flags, args.timeout)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0 if totals else 1
    print("Gregario context measurement%s" % (" (%s)" % args.label if args.label else ""))
    print("flags: %s" % (" ".join(args.flags) or "(none)"))
    if not totals:
        print("No valid run: nothing could be measured.")
        return 1
    print("model: %s | tools: %s | skills: %s | agents: %s" % (result["model"], result["tools"], result["skills"], ", ".join(result["agents"] or [])))
    print("MCP servers connected in every counted run: %s" % (", ".join(connected) or "none"))
    for r in collected:
        print("  run: %6d tokens%s" % (r["total"], "" if r["valid"] else "  (discarded: not connected: %s)" % ", ".join(r["missing"])))
    print("MEDIAN context per request: %d tokens (%d valid runs)" % (result["median"], len(valid)))
    if result.get("context_rows"):
        print("\n/context categories (indicative):")
        print("\n".join(result["context_rows"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
