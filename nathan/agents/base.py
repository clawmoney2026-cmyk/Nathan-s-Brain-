"""Base agent — handles the tool-use loop so each specialist stays small.

A specialist agent is just:

    class Estimator(Agent):
        name = "estimator"
        cfg = config.ESTIMATOR
        system = SYSTEM_PROMPT
        tools = [calc_cut_fill_volume, apply_soil_swell, ...]

The tool-use loop, history accumulation, and result formatting are all in
the base class. Specialists only contribute *knowledge* (system prompt) and
*capabilities* (tool functions).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from anthropic.types import MessageParam

from nathan import llm
from nathan.config import AgentConfig


@dataclass(slots=True)
class Tool:
    """A Python function exposed to an agent.

    `func` does the work; `schema` is the JSON-schema Claude sees when
    deciding whether and how to call it.
    """

    name: str
    description: str
    input_schema: dict
    func: Callable[..., Any]

    def as_anthropic_tool(self) -> dict:
        """Render in the shape the Anthropic API expects."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def call(self, **kwargs: Any) -> str:
        """Invoke and stringify the result for the tool_result block."""
        result = self.func(**kwargs)
        if isinstance(result, str):
            return result
        return json.dumps(result, indent=2, default=str)


@dataclass(slots=True)
class AgentResult:
    """Final state of a single agent turn."""

    text: str
    stop_reason: str
    tool_calls: list[tuple[str, dict, str]] = field(default_factory=list)


class Agent:
    """Subclass to make a specialist agent."""

    # Concrete subclasses set these.
    name: ClassVar[str] = "agent"
    cfg: ClassVar[AgentConfig]
    system: ClassVar[str] = ""
    tools: ClassVar[list[Tool]] = []
    # Max trips through the tool loop before bailing out.
    max_iterations: ClassVar[int] = 10

    def run(self, prompt: str, history: list[MessageParam] | None = None) -> AgentResult:
        """Run the agent until it stops calling tools or hits the cap."""
        messages: list[MessageParam] = list(history or [])
        messages.append({"role": "user", "content": prompt})

        tool_schemas = [t.as_anthropic_tool() for t in self.tools] if self.tools else None
        tools_by_name = {t.name: t for t in self.tools}
        tool_calls_log: list[tuple[str, dict, str]] = []

        for _ in range(self.max_iterations):
            response = llm.call(
                cfg=self.cfg,
                system=self.system,
                messages=messages,
                tools=tool_schemas,
            )

            # Always echo the assistant turn back into history so tool_use IDs
            # are preserved for the next tool_result message.
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                return AgentResult(
                    text=llm.extract_text(response),
                    stop_reason=response.stop_reason or "end_turn",
                    tool_calls=tool_calls_log,
                )

            # Execute every tool_use block in this turn and feed the results
            # back in a single user message (the API requires one tool_result
                # per tool_use, all in the same turn).
            tool_results = []
            for use in llm.extract_tool_calls(response):
                tool = tools_by_name.get(use.name)
                if tool is None:
                    result = f"ERROR: no tool named {use.name!r} on this agent."
                else:
                    try:
                        result = tool.call(**(use.input or {}))
                    except Exception as e:  # noqa: BLE001 — surface to model
                        result = f"ERROR: {type(e).__name__}: {e}"
                tool_calls_log.append((use.name, dict(use.input or {}), result))
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": use.id,
                        "content": result,
                    }
                )
            messages.append({"role": "user", "content": tool_results})

        # Iteration cap — return whatever we have.
        return AgentResult(
            text=(
                "[Agent stopped after hitting the tool-use iteration cap "
                f"({self.max_iterations}). Last text: "
                f"{llm.extract_text(response)}]"
            ),
            stop_reason="iteration_cap",
            tool_calls=tool_calls_log,
        )
