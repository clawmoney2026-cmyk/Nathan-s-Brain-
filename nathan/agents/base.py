"""Base agent class.

Specialists subclass `Agent`, contribute a system prompt + a list of `Tool`s,
and the base class delegates the actual run to `nathan.llm.run_one_shot`,
which uses the Claude Agent SDK (running off your Max plan, not the API).

A specialist looks like:

    class Estimator(Agent):
        name = "estimator"
        cfg = config.ESTIMATOR
        system = SYSTEM_PROMPT
        tools = [calc_cut_fill_volume, apply_soil_swell, ...]
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from nathan.config import AgentConfig


# ── Tool definition ────────────────────────────────────────────────────────


@dataclass(slots=True)
class Tool:
    """A Python function exposed to an agent.

    `func` does the work; `input_schema` is the JSON-schema Claude sees when
    deciding whether and how to call it. `func` may be sync or async — the
    SDK adapter (`nathan.llm.to_sdk_tool`) handles both.
    """

    name: str
    description: str
    input_schema: dict[str, Any]
    func: Callable[..., Any]


# ── Agent run result ───────────────────────────────────────────────────────


@dataclass(slots=True)
class AgentResult:
    """What an agent run returns to whoever called it."""

    text: str
    stop_reason: str
    tool_calls: list[tuple[str, dict[str, Any], str]] = field(default_factory=list)


# ── Base class ─────────────────────────────────────────────────────────────


class Agent:
    """Subclass to define a specialist agent."""

    # Concrete subclasses set these.
    name: ClassVar[str] = "agent"
    cfg: ClassVar[AgentConfig]
    system: ClassVar[str] = ""
    tools: ClassVar[list[Tool]] = []
    # Cap on agent-loop iterations inside the SDK. 30 is generous for chains
    # like "delegate to estimator → delegate to documents".
    max_iterations: ClassVar[int] = 30

    async def run(self, prompt: str) -> AgentResult:
        """Run the agent on a single prompt. Async — wrap in asyncio.run for CLI."""
        # Lazy import to avoid a circular dependency between agents.base and llm.
        from nathan import llm

        result = await llm.run_one_shot(
            cfg=self.cfg,
            system=self.system,
            prompt=prompt,
            tools=self.tools,
            max_turns=self.max_iterations,
        )
        return AgentResult(
            text=result.text,
            stop_reason=result.stop_reason,
            tool_calls=result.tool_calls,
        )

    def run_sync(self, prompt: str) -> AgentResult:
        """Sync wrapper for the CLI / scripts. Spawns its own event loop."""
        return asyncio.run(self.run(prompt))
