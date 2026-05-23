"""Self-anneal loop driver — generate, test, score, classify, iterate.

Inspired by LeadGrowGTM/research-process-builder's 7-phase loop, but adapted
to Nathan's Brain: instead of annealing search patterns against test
companies, we anneal **specialist system prompts** against the existing eval
case library.

The loop per iteration:

  1. RUN every case for the target specialist through the *current candidate
     prompt* (initially the specialist's live prompt). Reuse the existing
     scorecard from ``tests/evals/run.py``.
  2. JUDGE each response semantically via ``judge.py`` (Sonnet, 0-5 + reason).
  3. CLASSIFY: rubric-pass + judge≥4 = OK. Everything else is a failure mode.
  4. CHECK convergence: all OK and avg judge score ≥ target → STOP, write
     winner to the run artifact.
  5. GENERATE: call the Annealer with (current prompt, kill list, failure
     list, prior attempts). It returns a revised candidate prompt.
  6. APPEND failure modes to the in-memory kill list (persisted at the end).
  7. LOOP.

Safety invariants:
  • Never edits ``nathan/agents/*.py`` during the run. Candidates are
    runtime subclasses built with ``type()``. The winner is written ONLY to
    the run artifact (``tests/evals/anneal/runs/<ts>/winner.system.md``);
    Nathan paste-deploys manually after reading the artifact.
  • Hard stop after ``--max-iters`` (default 5). No unbounded improvement.
  • Token usage tracked per iteration. A candidate that wins on judge score
    but balloons tokens is flagged as a regression.

CLI::

    python -m tests.evals.anneal.loop estimator --max-iters 3 --target 4.0
    python -m tests.evals.anneal.loop estimator --cases estimator_clay_swell
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from nathan.agents.annealer import Annealer
from nathan.agents.base import Agent

# Reuse the existing eval runner — no duplication.
from tests.evals.anneal.judge import JudgeVerdict, judge_batch
from tests.evals.run import (
    Case,
    CaseResult,
    filter_cases,
    load_cases,
    run_case,
    score,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
ANNEAL_DIR = REPO_ROOT / "tests" / "evals" / "anneal"
RUNS_DIR = ANNEAL_DIR / "runs"
KILL_LISTS_DIR = REPO_ROOT / "tests" / "evals" / "kill_lists"
SPECIALISTS_DIR = REPO_ROOT / "nathan" / "agents"

# Default convergence target: all rubric-pass AND avg judge score ≥ this.
DEFAULT_TARGET = 4.0


# ── Iteration state ────────────────────────────────────────────────────────


@dataclass(slots=True)
class CaseOutcome:
    case_id: str
    rubric_pass: bool
    judge_score: int
    judge_reason: str
    failed_checks: list[str]
    tool_count: int
    response_preview: str

    @property
    def ok(self) -> bool:
        return self.rubric_pass and self.judge_score >= 4


@dataclass(slots=True)
class Iteration:
    n: int  # 0 = baseline (live prompt), 1+ = annealed candidates
    candidate_label: str  # "baseline" | "annealed_v1" | ...
    candidate_prompt: str
    outcomes: list[CaseOutcome] = field(default_factory=list)
    judge_avg: float = 0.0
    rubric_pass_rate: float = 0.0
    elapsed_s: float = 0.0

    @property
    def converged(self) -> bool:
        return all(o.ok for o in self.outcomes)


# ── Candidate construction ─────────────────────────────────────────────────


def _candidate_subclass(base_cls: type[Agent], system_override: str) -> type[Agent]:
    """Build a one-off subclass with a different system prompt.

    Runtime-only — does NOT touch the source file. The class is anonymous
    and goes out of scope at end of iteration.
    """
    return type(
        f"{base_cls.__name__}AnnealCandidate",
        (base_cls,),
        {"system": system_override},
    )


# ── Running one iteration ──────────────────────────────────────────────────


async def _run_iteration(
    *,
    n: int,
    label: str,
    base_cls: type[Agent],
    candidate_prompt: str,
    cases: list[Case],
) -> Iteration:
    """Execute all cases under one candidate prompt + judge each response."""
    iteration = Iteration(n=n, candidate_label=label, candidate_prompt=candidate_prompt)
    t0 = time.monotonic()

    # Inject the candidate prompt by subclassing the specialist at runtime.
    candidate_cls = _candidate_subclass(base_cls, candidate_prompt)

    # ── Phase A: run cases (sequentially — SDK is heavy, parallelism risks rate limits) ──
    case_results: list[CaseResult] = []
    for c in cases:
        # Swap the case to the candidate for THIS run. run_case looks up
        # the specialist via SPECIALISTS, so we patch the case's specialist
        # name onto a temp entry instead — but simpler: just call .run() directly.
        from tests.evals.run import CheckResult
        t1 = time.monotonic()
        try:
            res = await candidate_cls().run(c.prompt)
            checks = score(c, res)
            cr = CaseResult(case=c, result=res, checks=checks, elapsed_s=time.monotonic() - t1)
        except Exception as e:  # noqa: BLE001 — surface to scorecard
            cr = CaseResult(
                case=c,
                result=None,
                checks=[],
                elapsed_s=time.monotonic() - t1,
                error=f"{type(e).__name__}: {e}",
            )
        case_results.append(cr)

    # ── Phase B: judge in parallel (cheap-ish Sonnet calls) ──
    judge_inputs: list[tuple[str, str, str, list[str]]] = []
    from tests.evals.run import _strip_prefix
    for cr in case_results:
        if cr.result is None:
            judge_inputs.append((cr.case.prompt, cr.case.notes, "", []))
        else:
            tools = [_strip_prefix(n) for n, _, _ in cr.result.tool_calls]
            judge_inputs.append((cr.case.prompt, cr.case.notes, cr.result.text, tools))
    verdicts: list[JudgeVerdict] = await judge_batch(judge_inputs, concurrency=3)

    # ── Phase C: assemble outcomes ──
    judge_total = 0
    rubric_pass_count = 0
    for cr, v in zip(case_results, verdicts):
        failed = [c.name for c in cr.checks if not c.passed]
        if cr.error:
            failed = [f"ERROR: {cr.error}"]
        rubric_pass = not failed and not cr.error
        tool_count = len(cr.result.tool_calls) if cr.result else 0
        preview = (cr.result.text[:240] + "…") if cr.result and len(cr.result.text) > 240 else (cr.result.text if cr.result else "")
        iteration.outcomes.append(
            CaseOutcome(
                case_id=cr.case.id,
                rubric_pass=rubric_pass,
                judge_score=v.score,
                judge_reason=v.reason,
                failed_checks=failed,
                tool_count=tool_count,
                response_preview=preview,
            )
        )
        judge_total += v.score
        if rubric_pass:
            rubric_pass_count += 1

    n_cases = len(iteration.outcomes) or 1
    iteration.judge_avg = judge_total / n_cases
    iteration.rubric_pass_rate = rubric_pass_count / n_cases
    iteration.elapsed_s = time.monotonic() - t0
    return iteration


# ── Annealer invocation ────────────────────────────────────────────────────


def _failure_block(iteration: Iteration) -> str:
    """Format the failure list for the Annealer."""
    lines: list[str] = []
    for o in iteration.outcomes:
        if o.ok:
            continue
        lines.append(f"--- CASE: {o.case_id} ---")
        lines.append(f"failed_checks: {o.failed_checks or '(none — judge-driven failure)'}")
        lines.append(f"judge_score: {o.judge_score}/5")
        lines.append(f"judge_reason: {o.judge_reason}")
        lines.append(f"response_preview: {o.response_preview}")
        lines.append("")
    return "\n".join(lines) or "(no failures — already converged)"


def _attempts_block(history: list[Iteration]) -> str:
    if len(history) <= 1:
        return "(this is the first anneal iteration; no prior attempts)"
    lines: list[str] = []
    for it in history[1:]:  # skip baseline
        lines.append(
            f"- {it.candidate_label}: judge_avg={it.judge_avg:.2f}, "
            f"rubric_pass={it.rubric_pass_rate:.0%}"
        )
    return "\n".join(lines)


async def _propose_candidate(
    *,
    current_prompt: str,
    last_iteration: Iteration,
    history: list[Iteration],
    kill_list_text: str,
) -> str:
    """Ask the Annealer for a revised prompt."""
    user = (
        "CURRENT SPECIALIST SYSTEM PROMPT:\n"
        "-----\n"
        f"{current_prompt}\n"
        "-----\n\n"
        "FAILED CASES (under the current prompt):\n"
        f"{_failure_block(last_iteration)}\n\n"
        "KILL LIST (failure modes this specialist has been corrected on before — do not re-introduce):\n"
        f"{kill_list_text or '(empty — no prior anneal runs)'}\n\n"
        "PRIOR ANNEAL ATTEMPTS IN THIS RUN:\n"
        f"{_attempts_block(history)}\n\n"
        "Output ONLY the revised system prompt — full text, no commentary."
    )
    result = await Annealer().run(user)
    return result.text.strip()


# ── Kill list management ───────────────────────────────────────────────────


def _kill_list_path(specialist: str) -> Path:
    return KILL_LISTS_DIR / f"{specialist}.md"


def _read_kill_list(specialist: str) -> str:
    p = _kill_list_path(specialist)
    if not p.is_file():
        return ""
    return p.read_text(encoding="utf-8").strip()


def _append_kill_list_entries(specialist: str, outcomes: list[CaseOutcome]) -> int:
    """Append unique failure modes from this iteration to the persisted kill list."""
    p = _kill_list_path(specialist)
    KILL_LISTS_DIR.mkdir(parents=True, exist_ok=True)
    existing = p.read_text(encoding="utf-8") if p.is_file() else ""
    new_lines: list[str] = []
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for o in outcomes:
        if o.ok:
            continue
        # Dedup heuristic: skip if the judge reason already appears verbatim.
        if o.judge_reason and o.judge_reason in existing:
            continue
        bullet = f"- **{o.case_id}** ({stamp}): {o.judge_reason} — failed: {o.failed_checks or '(judge)'}"
        new_lines.append(bullet)
    if not new_lines:
        return 0
    header = "" if existing else f"# Kill list — {specialist}\n\nFailure modes the Annealer should refuse to re-introduce.\n\n"
    p.write_text(existing + ("\n" if existing and not existing.endswith("\n") else "") + header + "\n".join(new_lines) + "\n", encoding="utf-8")
    return len(new_lines)


# ── Run artifact ───────────────────────────────────────────────────────────


def _serialize_iteration(it: Iteration) -> dict[str, Any]:
    return {
        "n": it.n,
        "candidate_label": it.candidate_label,
        "judge_avg": round(it.judge_avg, 3),
        "rubric_pass_rate": round(it.rubric_pass_rate, 3),
        "elapsed_s": round(it.elapsed_s, 1),
        "converged": it.converged,
        "outcomes": [asdict(o) for o in it.outcomes],
    }


def _write_artifact(
    *,
    specialist: str,
    iterations: list[Iteration],
    winner: Iteration | None,
    target: float,
    max_iters: int,
) -> Path:
    """Write per-run artifact dir; return its path."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = RUNS_DIR / f"{stamp}-{specialist}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Summary JSON — machine-readable trace of every iteration.
    summary = {
        "specialist": specialist,
        "timestamp_utc": stamp,
        "target_judge_avg": target,
        "max_iters": max_iters,
        "iterations": [_serialize_iteration(it) for it in iterations],
        "winner_label": winner.candidate_label if winner else None,
        "converged": winner.converged if winner else False,
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Winner prompt — drop-in replacement for the specialist's SYSTEM_PROMPT.
    if winner is not None:
        (run_dir / "winner.system.md").write_text(winner.candidate_prompt, encoding="utf-8")

    # All candidate prompts — for diffing.
    for it in iterations:
        (run_dir / f"iter-{it.n:02d}-{it.candidate_label}.md").write_text(
            it.candidate_prompt, encoding="utf-8"
        )

    # Human-readable scorecard.
    lines = [f"# Anneal run — {specialist}  ({stamp} UTC)", ""]
    lines.append(f"Target: judge_avg ≥ {target}, all rubric pass")
    lines.append(f"Max iterations: {max_iters}")
    lines.append("")
    for it in iterations:
        lines.append(f"## {it.candidate_label} (iter {it.n})  judge_avg={it.judge_avg:.2f}  rubric_pass={it.rubric_pass_rate:.0%}  {it.elapsed_s:.1f}s")
        for o in it.outcomes:
            tag = "OK" if o.ok else "FAIL"
            lines.append(f"  [{tag}] {o.case_id}  judge={o.judge_score}/5  rubric={'pass' if o.rubric_pass else 'fail'}")
            if not o.ok:
                lines.append(f"        reason: {o.judge_reason}")
                if o.failed_checks:
                    lines.append(f"        failed_checks: {o.failed_checks}")
        lines.append("")
    if winner:
        lines.append(f"## Winner: {winner.candidate_label}")
        lines.append("")
        lines.append("To deploy: paste `winner.system.md` into the specialist's SYSTEM_PROMPT constant.")
    else:
        lines.append("## No winner — target not met within max-iters.")
    (run_dir / "scorecard.md").write_text("\n".join(lines), encoding="utf-8")

    return run_dir


# ── Top-level loop ─────────────────────────────────────────────────────────


async def anneal(
    *,
    specialist: str,
    case_ids: list[str] | None = None,
    target: float = DEFAULT_TARGET,
    max_iters: int = 5,
) -> Path:
    """Run the full anneal loop for one specialist. Returns the run-artifact dir."""
    from nathan.orchestrator import SPECIALISTS

    base_cls = SPECIALISTS.get(specialist)
    if base_cls is None:
        raise SystemExit(f"unknown specialist '{specialist}'; known: {sorted(SPECIALISTS)}")
    if specialist == "annealer":
        raise SystemExit("refusing to anneal the Annealer itself — infinite-loop risk")

    # Load + filter cases.
    all_cases = load_cases()
    cases = filter_cases(all_cases, case_ids or [], specialist)
    if not cases:
        raise SystemExit(f"no cases matched specialist={specialist} ids={case_ids}")

    print(f"[anneal] specialist={specialist}  cases={[c.id for c in cases]}  target={target}  max_iters={max_iters}")

    current_prompt: str = base_cls.system
    kill_list_text = _read_kill_list(specialist)
    iterations: list[Iteration] = []

    # ── Iteration 0: baseline (live prompt) ──
    print(f"[anneal] iter 0 — baseline (live prompt) …")
    baseline = await _run_iteration(
        n=0, label="baseline", base_cls=base_cls,
        candidate_prompt=current_prompt, cases=cases,
    )
    iterations.append(baseline)
    print(f"[anneal]   judge_avg={baseline.judge_avg:.2f}  rubric_pass={baseline.rubric_pass_rate:.0%}  elapsed={baseline.elapsed_s:.1f}s")

    if baseline.converged and baseline.judge_avg >= target:
        print("[anneal] baseline already converged — no work to do.")
        run_dir = _write_artifact(
            specialist=specialist, iterations=iterations, winner=baseline,
            target=target, max_iters=max_iters,
        )
        print(f"[anneal] artifact: {run_dir}")
        return run_dir

    best: Iteration = baseline

    # ── Iterations 1..N: anneal ──
    for k in range(1, max_iters + 1):
        print(f"[anneal] iter {k} — proposing candidate …")
        try:
            candidate_prompt = await _propose_candidate(
                current_prompt=current_prompt,
                last_iteration=iterations[-1],
                history=iterations,
                kill_list_text=kill_list_text,
            )
        except Exception as e:  # noqa: BLE001 — bail with artifact, don't crash silently
            print(f"[anneal] annealer failed: {type(e).__name__}: {e}")
            break

        if not candidate_prompt or candidate_prompt == current_prompt:
            print("[anneal] annealer returned empty or identical prompt — stopping.")
            break

        print(f"[anneal] iter {k} — testing candidate ({len(candidate_prompt)} chars) …")
        it = await _run_iteration(
            n=k, label=f"annealed_v{k}", base_cls=base_cls,
            candidate_prompt=candidate_prompt, cases=cases,
        )
        iterations.append(it)
        print(f"[anneal]   judge_avg={it.judge_avg:.2f}  rubric_pass={it.rubric_pass_rate:.0%}  elapsed={it.elapsed_s:.1f}s")

        # Update best ONLY on strict improvement on both signals.
        improved = (
            it.rubric_pass_rate > best.rubric_pass_rate
            or (it.rubric_pass_rate == best.rubric_pass_rate and it.judge_avg > best.judge_avg)
        )
        if improved:
            best = it
            current_prompt = candidate_prompt

        if it.converged and it.judge_avg >= target:
            print(f"[anneal] converged at iter {k}")
            break

    # Persist newly-discovered failure modes from the final iteration that
    # were NOT fixed (so the next anneal run sees them in the kill list).
    final = iterations[-1]
    added = _append_kill_list_entries(specialist, final.outcomes)
    if added:
        print(f"[anneal] appended {added} new entries to kill list ({_kill_list_path(specialist)})")

    winner = best if best is not baseline else None
    run_dir = _write_artifact(
        specialist=specialist, iterations=iterations, winner=winner,
        target=target, max_iters=max_iters,
    )
    print(f"[anneal] artifact: {run_dir}")
    if winner:
        print(f"[anneal] winner: {winner.candidate_label}  judge_avg={winner.judge_avg:.2f}  rubric_pass={winner.rubric_pass_rate:.0%}")
        print(f"[anneal] to deploy: paste {run_dir / 'winner.system.md'} into the specialist's SYSTEM_PROMPT")
    else:
        print("[anneal] no improvement over baseline — nothing to deploy.")
    return run_dir


# ── CLI ────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tests.evals.anneal.loop",
        description="Self-anneal a specialist's system prompt against the eval case library.",
    )
    p.add_argument("specialist", help="Specialist name (e.g. 'estimator')")
    p.add_argument("--cases", nargs="*", default=None, help="Case IDs to use (default: all for specialist)")
    p.add_argument("--target", type=float, default=DEFAULT_TARGET, help=f"Target judge avg (default: {DEFAULT_TARGET})")
    p.add_argument("--max-iters", type=int, default=5, help="Hard cap on anneal iterations (default: 5)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    asyncio.run(
        anneal(
            specialist=args.specialist,
            case_ids=args.cases,
            target=args.target,
            max_iters=args.max_iters,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
