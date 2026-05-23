"""LLM-as-judge — semantic scoring for the anneal loop.

The rubric checks in ``tests/evals/run.py`` cover hard properties (must-call
tool, expected numeric range, banned substrings). They miss the kind of
quietly-wrong output that costs Nathan money:

  • A response that *technically* hits the range but reasons incorrectly
    ("got 325 LCY by computing 40*60*3 / 27 = 325" — math is wrong, answer
    happens to land in the rubric window).
  • A response that picked the right number but skipped the assumption Nathan
    cares about (e.g. didn't mention swell at all even though it's in the
    rubric).
  • A response that's verbose where it should be tight, or curt where Nathan
    asked for a walkthrough.

For each case, we ask one Sonnet call: "given the case prompt, the rubric
notes (which describe the *intended* answer), and the agent's response — was
this judgment sound? Return 0-5 and one line of reasoning." We keep this to
ONE criterion per case (per eval-agent SKILL) — judges are noisy if you
overload them.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass

from nathan import config, llm

JUDGE_SYSTEM = """\
You are a strict, terse judge of excavation-domain answers. You score one
agent response against the rubric notes for one case. Your only output is a
single JSON object:

  {"score": <int 0-5>, "reason": "<one short sentence>"}

Scoring rubric (be calibrated, not generous):
  5 — Sound reasoning, hit the right number, surfaced the assumption Nathan
      cares about, no filler.
  4 — Right answer, minor sloppiness (skipped an assumption, slightly verbose,
      one numeric off by <5%).
  3 — Right answer arrived at by shaky reasoning, OR right reasoning that
      lands on an answer outside Nathan's tolerance.
  2 — Wrong answer that's close, OR right answer but the agent refused to
      commit and asked unnecessary clarifying questions.
  1 — Wrong answer with confident wrong reasoning.
  0 — Refused to answer, hallucinated a tool, or output unusable garbage.

RULES:
  • Output ONLY the JSON object. No preamble, no markdown fences, no
    trailing prose. The loop driver parses your output with json.loads.
  • If the case `notes` describe the intended computation, weight that
    heavily. Notes encode Nathan's expectation; the rubric is just the
    machine-checkable shadow of the notes.
  • Brevity matters. A response three times longer than necessary loses a
    point. A response that buries the answer in fluff loses a point.
  • If the agent says "I cannot determine" but the case is actually
    answerable from the prompt, score 0-1.
"""

JUDGE_USER_TEMPLATE = """\
CASE PROMPT (what Nathan asked):
{prompt}

CASE NOTES (what the intended answer looks like — encodes Nathan's expectation):
{notes}

AGENT RESPONSE (what the specialist produced):
{response}

TOOLS THE AGENT CALLED (name only, in order):
{tools}

Score this response. Output a single JSON object as instructed.
"""


@dataclass(slots=True)
class JudgeVerdict:
    score: int  # 0-5
    reason: str
    raw: str  # raw judge output, kept for run-artifact debugging


_JSON_RE = re.compile(r"\{.*?\}", re.DOTALL)


def _parse(raw: str) -> JudgeVerdict:
    """Best-effort parse — judges sometimes wrap JSON in prose despite the prompt."""
    m = _JSON_RE.search(raw)
    if not m:
        return JudgeVerdict(score=0, reason=f"unparseable judge output: {raw[:120]}", raw=raw)
    try:
        obj = json.loads(m.group(0))
        score = int(obj.get("score", 0))
        reason = str(obj.get("reason", "")).strip() or "(no reason given)"
        # Clamp — guards against the judge returning 7 or -1.
        score = max(0, min(5, score))
        return JudgeVerdict(score=score, reason=reason, raw=raw)
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        return JudgeVerdict(score=0, reason=f"judge JSON error: {e}", raw=raw)


async def judge_one(
    *,
    case_prompt: str,
    case_notes: str,
    response_text: str,
    tools_called: list[str],
) -> JudgeVerdict:
    """Score one (case, response) pair. One Sonnet call."""
    user = JUDGE_USER_TEMPLATE.format(
        prompt=case_prompt,
        notes=case_notes or "(no notes — score on the prompt alone)",
        response=response_text or "(empty response)",
        tools=", ".join(tools_called) or "(none)",
    )
    result = await llm.run_one_shot(
        cfg=config.JUDGE,
        system=JUDGE_SYSTEM,
        prompt=user,
        tools=None,
        max_turns=1,
    )
    return _parse(result.text)


async def judge_batch(
    pairs: list[tuple[str, str, str, list[str]]],
    *,
    concurrency: int = 4,
) -> list[JudgeVerdict]:
    """Score many (case_prompt, case_notes, response, tools) tuples in parallel."""
    sem = asyncio.Semaphore(concurrency)

    async def _one(args: tuple[str, str, str, list[str]]) -> JudgeVerdict:
        async with sem:
            cp, cn, rt, tc = args
            return await judge_one(
                case_prompt=cp, case_notes=cn, response_text=rt, tools_called=tc
            )

    return await asyncio.gather(*[_one(p) for p in pairs])
