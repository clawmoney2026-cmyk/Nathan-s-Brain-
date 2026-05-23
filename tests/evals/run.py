"""Eval runner — score specialist agents against rubric cases.

Tests catch broken code; evals catch broken *judgment*. Each case is one
input prompt + a graded rubric of what the answer must contain. Cases hit
the real LLM through `Agent.run()` — no stubs — so this is slow and
chargeable. Run it on demand, not in unit tests.

Usage::

    python -m tests.evals.run                       # all cases
    python -m tests.evals.run estimator_simple_pad  # one case by id
    python -m tests.evals.run --list                # show cases, don't run
    python -m tests.evals.run --specialist estimator  # all estimator cases

A case is a JSON file under ``tests/evals/cases/``. See
``.claude/skills/eval-agent/SKILL.md`` for the schema.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nathan.agents.base import Agent, AgentResult
from nathan.orchestrator import SPECIALISTS

CASES_DIR = Path(__file__).parent / "cases"

# The SDK reports our MCP tools as ``mcp__nathan__<original_name>``; rubrics
# reference the original name, so we strip this prefix before comparing.
MCP_PREFIX = "mcp__nathan__"


# ── Data model ─────────────────────────────────────────────────────────────


@dataclass(slots=True)
class Case:
    id: str
    specialist: str
    prompt: str
    rubric: dict[str, Any]
    notes: str = ""
    path: Path | None = None


@dataclass(slots=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass(slots=True)
class CaseResult:
    case: Case
    result: AgentResult | None
    checks: list[CheckResult] = field(default_factory=list)
    elapsed_s: float = 0.0
    error: str = ""

    @property
    def passed(self) -> bool:
        return not self.error and all(c.passed for c in self.checks)


# ── Loading ────────────────────────────────────────────────────────────────


def load_cases() -> list[Case]:
    if not CASES_DIR.is_dir():
        return []
    cases: list[Case] = []
    for path in sorted(CASES_DIR.rglob("*.json")):
        with path.open(encoding="utf-8") as f:
            raw = json.load(f)
        cases.append(
            Case(
                id=raw["id"],
                specialist=raw["specialist"],
                prompt=raw["prompt"],
                rubric=raw.get("rubric", {}),
                notes=raw.get("notes", ""),
                path=path,
            )
        )
    return cases


def filter_cases(
    cases: list[Case], ids: list[str], specialist: str | None
) -> list[Case]:
    if specialist:
        cases = [c for c in cases if c.specialist == specialist]
    if ids:
        wanted = set(ids)
        cases = [c for c in cases if c.id in wanted]
    return cases


# ── Scoring ────────────────────────────────────────────────────────────────


def _strip_prefix(tool_name: str) -> str:
    return tool_name[len(MCP_PREFIX):] if tool_name.startswith(MCP_PREFIX) else tool_name


def _extract_numbers(text: str) -> list[float]:
    """Pull all numeric literals from text. Commas-in-thousands handled."""
    nums: list[float] = []
    for m in re.finditer(r"[-+]?[\d,]*\.?\d+", text):
        token = m.group(0).replace(",", "")
        try:
            nums.append(float(token))
        except ValueError:
            continue
    return nums


def score(case: Case, result: AgentResult) -> list[CheckResult]:
    checks: list[CheckResult] = []
    rubric = case.rubric
    text = result.text or ""
    text_lower = text.lower()
    called_tools = [_strip_prefix(name) for name, _args, _out in result.tool_calls]

    for tool in rubric.get("must_call_tool", []) or []:
        ok = any(tool in t for t in called_tools)
        checks.append(
            CheckResult(
                name=f"must_call_tool[{tool}]",
                passed=ok,
                detail="" if ok else f"called: {called_tools or '(none)'}",
            )
        )

    for needle in rubric.get("must_mention", []) or []:
        ok = needle.lower() in text_lower
        checks.append(
            CheckResult(
                name=f"must_mention[{needle}]",
                passed=ok,
                detail="" if ok else "not found in response",
            )
        )

    for needle in rubric.get("must_not_mention", []) or []:
        present = needle.lower() in text_lower
        checks.append(
            CheckResult(
                name=f"must_not_mention[{needle}]",
                passed=not present,
                detail="" if not present else f"found banned substring '{needle}'",
            )
        )

    for label, bounds in (rubric.get("expected_range") or {}).items():
        low, high = float(bounds[0]), float(bounds[1])
        nums = _extract_numbers(text)
        hit = [n for n in nums if low <= n <= high]
        checks.append(
            CheckResult(
                name=f"expected_range[{label}: {low}–{high}]",
                passed=bool(hit),
                detail="" if hit else f"no number in range (got: {nums[:8]}{'…' if len(nums) > 8 else ''})",
            )
        )

    if (cap := rubric.get("max_iterations")) is not None:
        n = len(result.tool_calls)
        checks.append(
            CheckResult(
                name=f"max_iterations[≤{cap}]",
                passed=n <= cap,
                detail="" if n <= cap else f"{n} tool calls > {cap}",
            )
        )

    return checks


# ── Running ────────────────────────────────────────────────────────────────


async def run_case(case: Case) -> CaseResult:
    cls: type[Agent] | None = SPECIALISTS.get(case.specialist)
    if cls is None:
        return CaseResult(
            case=case,
            result=None,
            error=f"unknown specialist '{case.specialist}'; "
            f"known: {sorted(SPECIALISTS)}",
        )
    t0 = time.monotonic()
    try:
        result = await cls().run(case.prompt)
    except Exception as e:  # noqa: BLE001 — surface to scorecard, don't abort run
        return CaseResult(case=case, result=None, error=f"{type(e).__name__}: {e}",
                          elapsed_s=time.monotonic() - t0)
    checks = score(case, result)
    return CaseResult(case=case, result=result, checks=checks,
                      elapsed_s=time.monotonic() - t0)


async def run_all(cases: list[Case]) -> list[CaseResult]:
    results: list[CaseResult] = []
    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case.id} ({case.specialist}) … ", end="", flush=True)
        res = await run_case(case)
        verdict = "PASS" if res.passed else ("ERROR" if res.error else "FAIL")
        print(f"{verdict} ({res.elapsed_s:.1f}s)")
        results.append(res)
    return results


# ── Reporting ──────────────────────────────────────────────────────────────


def print_scorecard(results: list[CaseResult]) -> int:
    """Print scorecard to stdout. Returns process exit code (0 if all pass)."""
    print()
    print("=" * 72)
    print("SCORECARD")
    print("=" * 72)

    failed = [r for r in results if not r.passed]
    for r in failed:
        print()
        print(f"--- {r.case.id} ({r.case.specialist}) ---")
        if r.error:
            print(f"  ERROR: {r.error}")
        for c in r.checks:
            if not c.passed:
                print(f"  FAIL {c.name}")
                if c.detail:
                    print(f"       {c.detail}")
        if r.result is not None:
            preview = r.result.text[:400] + ("…" if len(r.result.text) > 400 else "")
            print(f"  prompt:   {r.case.prompt[:160]}")
            print(f"  response: {preview}")
            tools = [_strip_prefix(n) for n, _, _ in r.result.tool_calls]
            print(f"  tools:    {tools or '(none)'}")

    n_pass = sum(1 for r in results if r.passed)
    n_fail = sum(1 for r in results if not r.passed and not r.error)
    n_err = sum(1 for r in results if r.error)
    total = len(results)

    print()
    print("-" * 72)
    print(f"{n_pass}/{total} passed, {n_fail} failed, {n_err} errored")
    return 0 if n_pass == total else 1


# ── CLI ────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tests.evals.run", description=__doc__.splitlines()[0])
    p.add_argument("cases", nargs="*", help="Case IDs to run (default: all)")
    p.add_argument("--specialist", help="Only run cases for this specialist")
    p.add_argument("--list", action="store_true", help="List discovered cases and exit")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cases = filter_cases(load_cases(), args.cases, args.specialist)

    if args.list:
        for c in cases:
            print(f"{c.id:40} {c.specialist}")
        return 0

    if not cases:
        print("No cases matched.", file=sys.stderr)
        return 2

    results = asyncio.run(run_all(cases))
    return print_scorecard(results)


if __name__ == "__main__":
    sys.exit(main())
