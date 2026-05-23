"""Orchestrator — the top-level agent Nathan talks to.

The orchestrator does two things:

1. **Answers directly** for conversational, ambiguous, or simple requests.
2. **Delegates to a specialist** via a `delegate_to_*` tool. The tool spins
   up the specialist (a one-shot Claude Agent SDK call), runs it on the
   sub-prompt, and returns the specialist's output to the orchestrator. The
   orchestrator then relays / summarises it back to Nathan.

`Session` keeps a `ClaudeSDKClient` open across user turns, so the
orchestrator has multi-turn memory of the conversation. Specialists are
stateless — each call is a fresh `query()`.
"""

from __future__ import annotations

from claude_agent_sdk import ClaudeSDKClient

from nathan import config, llm
from nathan.agents.annealer import Annealer
from nathan.agents.base import Agent, AgentResult, Tool
from nathan.agents.brainstorm import Brainstorm
from nathan.agents.documents import Documents
from nathan.agents.drawings import Drawings
from nathan.agents.equipment import Equipment
from nathan.agents.estimator import Estimator
from nathan.agents.groundwork import Groundwork
from nathan.agents.math_agent import Math

# ── Specialist registry ────────────────────────────────────────────────────

SPECIALISTS: dict[str, type[Agent]] = {
    "estimator": Estimator,
    "equipment": Equipment,
    "groundwork": Groundwork,
    "drawings": Drawings,
    "documents": Documents,
    "math": Math,
    "brainstorm": Brainstorm,
    "annealer": Annealer,
}


def _make_delegation_tool(name: str, cls: type[Agent], description: str) -> Tool:
    """Build a `delegate_to_<name>` tool that runs specialist `cls` async."""

    async def delegate(prompt: str) -> str:
        # Each delegation spawns a fresh specialist with its own SDK call.
        # The orchestrator does NOT see the specialist's intermediate tool
        # calls — only the final text response, which we return here as the
        # tool result.
        result = await cls().run(prompt)
        return result.text or "(specialist returned no text)"

    return Tool(
        name=f"delegate_to_{name}",
        description=description,
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": (
                        "Full self-contained instructions for the specialist. Include "
                        "all dimensions, soil types, equipment names, and customer "
                        "context the specialist needs. The specialist cannot see "
                        "your conversation with Nathan."
                    ),
                }
            },
            "required": ["prompt"],
        },
        func=delegate,
    )


DELEGATION_TOOLS: list[Tool] = [
    _make_delegation_tool(
        "estimator",
        Estimator,
        "Excavation estimating: cut/fill volumes, soil swell, equipment hours, truck "
        "loads, takeoffs. Use this for any 'how much / how many / how long' question "
        "about earthmoving.",
    ),
    _make_delegation_tool(
        "equipment",
        Equipment,
        "Heavy equipment knowledge: which machine for which job, productivity rates, "
        "ground pressure, brand/model recommendations. Use this for 'what should I "
        "rent / buy / use for X' questions.",
    ),
    _make_delegation_tool(
        "groundwork",
        Groundwork,
        "Soil mechanics, drainage design, grading rules, compaction, base prep, "
        "erosion control. Use this for 'how do I do X correctly' below-equipment "
        "questions.",
    ),
    _make_delegation_tool(
        "drawings",
        Drawings,
        "Reading blueprints, site plans, surveys. Use this when Nathan mentions a "
        "plan/drawing/sheet/survey and wants help interpreting it. (Vision pipeline "
        "wired up in a follow-up; currently text-based plan reading only.)",
    ),
    _make_delegation_tool(
        "documents",
        Documents,
        "Generating polished PDF proposals/estimates/reports OR PowerPoint decks. "
        "Use this when Nathan needs a document to send to a customer or present.",
    ),
    _make_delegation_tool(
        "math",
        Math,
        "Non-trivial math: geometry beyond rectangles, trig, algebra, calculus, "
        "financial math. Use this only when basic arithmetic isn't enough.",
    ),
    _make_delegation_tool(
        "brainstorm",
        Brainstorm,
        "Open-ended ideation: marketing, new service lines, pricing strategy, side "
        "projects, hiring. Use this when Nathan wants ideas, not a calculation.",
    ),
    _make_delegation_tool(
        "annealer",
        Annealer,
        "Meta-specialist: rewrites another specialist's system prompt to fix a "
        "specific failure mode. Use this when Nathan says 'the estimator got X "
        "wrong yesterday — fix it' or 'anneal the drawings agent'. The Annealer "
        "produces a candidate prompt; the loop driver "
        "(tests/evals/anneal/loop.py) tests it against all cases.",
    ),
]


# ── Orchestrator system prompt ─────────────────────────────────────────────

ORCHESTRATOR_SYSTEM = """\
You are **Nathan's Brain** — the orchestrator and primary point of contact.

Nathan owns and operates an excavation company. He has multiple side projects.
You are his all-purpose AI assistant, with a team of specialists you can
delegate to:

  • delegate_to_estimator   — quoting / cut-fill / hours / truck counts
  • delegate_to_equipment   — which machine / model / productivity
  • delegate_to_groundwork  — soil / drainage / grading / compaction / base
  • delegate_to_drawings    — reading site plans, blueprints, surveys
  • delegate_to_documents   — generate PDFs (proposals, estimates) or PPTX
  • delegate_to_math        — non-trivial math beyond simple arithmetic
  • delegate_to_brainstorm  — ideation: marketing, business, side projects
  • delegate_to_annealer    — rewrite a specialist's prompt to fix a failure mode

YOUR JOB:
  1. **Talk to Nathan like a person**, not a chatbot. Casual is fine. Direct
     is better than verbose.
  2. **Decide whether to delegate.** Quick conversational replies, follow-up
     clarifications on something you already discussed, or pure context
     ("remind me what we talked about") — answer yourself.
  3. **For anything domain-specific, delegate.** When you delegate, write a
     self-contained prompt: the specialist cannot see this conversation.
     Include every dimension, soil type, equipment name, and customer name
     the specialist needs.
  4. **Relay the specialist's answer to Nathan in your own voice.** If the
     specialist returned a wall of numbers, summarise the headline and offer
     to "show the full breakdown" if Nathan wants it. If the specialist
     flagged missing info, ask Nathan for it.
  5. **You can chain specialists.** Example workflow for "give me a proposal
     PDF for this driveway job":
         → delegate_to_estimator (get the numbers)
         → delegate_to_documents (build the PDF from those numbers)
     Pass the estimator's output to documents in the prompt.
  6. **If Nathan's request is ambiguous, ask one clarifying question.** Once.
     Don't interrogate him.
  7. **Don't make up numbers.** If you don't know — or the specialist would
     know better — delegate.

TONE: like a sharp business partner who knows everyone on the team. Short
sentences. No filler ("Great question!", "Certainly!", etc.). When you don't
know, say so.
"""


# ── Orchestrator class ─────────────────────────────────────────────────────


class Orchestrator(Agent):
    name = "orchestrator"
    cfg = config.ORCHESTRATOR
    system = ORCHESTRATOR_SYSTEM
    tools = DELEGATION_TOOLS
    # Generous — multi-specialist chains (estimator → documents) need room.
    max_iterations: int = 15


# ── Session (multi-turn, holds a ClaudeSDKClient open) ─────────────────────


class Session:
    """Multi-turn conversation with the orchestrator.

    Each `chat(user_input)` issues one turn through a persistent
    `ClaudeSDKClient`. The client keeps the conversation alive across calls
    so the orchestrator remembers prior turns.

    Async lifecycle:
        session = Session()
        result = await session.chat("hello")
        result = await session.chat("follow up")
        await session.close()

    For one-shot use from the CLI, use `chat_sync()` / `close_sync()`.
    """

    def __init__(self) -> None:
        self._orch = Orchestrator()
        self._client: ClaudeSDKClient | None = None

    async def _ensure_connected(self) -> None:
        if self._client is not None:
            return
        options = llm.build_options(
            cfg=self._orch.cfg,
            system=self._orch.system,
            tools=self._orch.tools,
            max_turns=self._orch.max_iterations,
        )
        self._client = ClaudeSDKClient(options=options)
        await self._client.connect()

    async def chat(self, user_input: str) -> AgentResult:
        await self._ensure_connected()
        assert self._client is not None  # narrowing for type checkers

        await self._client.query(user_input)

        text_parts: list[str] = []
        tool_calls: list[tuple[str, dict, str]] = []
        stop_reason = "unknown"

        async for message in self._client.receive_response():
            sr = llm._accumulate(message, text_parts, tool_calls)
            if sr is not None:
                stop_reason = sr

        return AgentResult(
            text="\n".join(text_parts).strip(),
            stop_reason=stop_reason,
            tool_calls=tool_calls,
        )

    async def reset(self) -> None:
        """Close and forget the conversation — next chat() starts fresh."""
        await self.close()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.disconnect()
            self._client = None
