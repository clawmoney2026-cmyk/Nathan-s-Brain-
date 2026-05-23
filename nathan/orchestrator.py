"""Orchestrator — the top-level agent Nathan actually talks to.

The orchestrator does two things:

1. **Answers directly** for conversational, ambiguous, or simple requests.
   ("Hey, what should I quote for moving a small driveway?" → ask Estimator.
   "Good morning" → answer directly. "What did we talk about yesterday?" →
   answer directly, no specialist needed.)

2. **Routes to a specialist** by calling a `delegate_to_*` tool. The tool
   spins up the specialist agent, runs it on the sub-prompt, and returns the
   specialist's output to the orchestrator. The orchestrator then summarises
   or relays it back to Nathan.

This shape gives us a clean, debuggable trace: Nathan's input → orchestrator
chooses a specialist → specialist runs (with its own tools) → orchestrator
relays the result.
"""

from __future__ import annotations

from anthropic.types import MessageParam

from nathan import config, llm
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
}


def _make_delegation_tool(name: str, cls: type[Agent], description: str) -> Tool:
    """Build a ``delegate_to_X`` tool that hands a sub-prompt to specialist ``cls``."""

    def delegate(prompt: str) -> str:
        result = cls().run(prompt)
        return result.text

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
                        "context the specialist needs to do the job. The specialist "
                        "cannot see prior conversation."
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
    # Allow more iterations than the default — multi-specialist workflows
    # (estimator → documents) cost ≥ 2 tool calls.
    max_iterations: int = 8


# ── Session helper ─────────────────────────────────────────────────────────


class Session:
    """Holds conversation history across turns.

    The orchestrator agent is stateless per call; the Session keeps the
    user-orchestrator message log alive so Nathan can reference prior turns.
    Specialists are stateless across calls — they get a fresh prompt each
    delegation.
    """

    def __init__(self) -> None:
        self.orchestrator = Orchestrator()
        self.history: list[MessageParam] = []

    def chat(self, user_input: str) -> AgentResult:
        result = self.orchestrator.run(user_input, history=self.history)
        # Append the turn so the next call carries context. We re-append the
        # user message + a synthetic assistant message containing only the
        # final text, dropping intermediate tool calls — Nathan doesn't need
        # the delegation noise in the conversation log.
        self.history.append({"role": "user", "content": user_input})
        self.history.append({"role": "assistant", "content": result.text or "(no text)"})
        return result

    def reset(self) -> None:
        self.history.clear()
