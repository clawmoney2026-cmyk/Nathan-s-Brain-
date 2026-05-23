"""Claude Agent SDK wrapper — auth via Claude Code OAuth (Max plan).

This module previously used the pay-per-token Anthropic API. It now talks to
Claude via ``claude-agent-sdk``, which delegates auth to the locally-installed
Claude Code binary. If Claude Code is logged into a Max account, Max quota is
used; no API key, no pay-per-token billing.

What the wrapper centralises:

1. **Adaptive thinking** — Claude decides per-request when to think.
2. **Per-agent model + effort** tiering, driven by ``AgentConfig``.
3. **Tool adaptation** — converts our `Tool` dataclass into an SDK MCP tool
   wrapped in an in-process server.
4. **Permission handling** — sets ``bypassPermissions`` and a tight
   ``allowed_tools`` allowlist so the model can only call OUR tools.
5. **Setting isolation** — ``setting_sources=[]`` keeps the user's Claude
   Code settings (skills, slash commands, etc.) from bleeding into Nathan's
   Brain agents.

If you need something the wrapper doesn't expose, drop down to
``claude_agent_sdk.query(...)`` / ``ClaudeSDKClient`` directly.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SdkMcpTool,
    SystemMessage,
    TextBlock,
    ThinkingConfigAdaptive,
    ToolUseBlock,
    create_sdk_mcp_server,
    query,
)
from claude_agent_sdk import tool as sdk_tool

if TYPE_CHECKING:
    from nathan.agents.base import Tool
    from nathan.config import AgentConfig


# ── Tool adaptation ────────────────────────────────────────────────────────


def to_sdk_tool(t: Tool) -> SdkMcpTool:
    """Convert a Nathan `Tool` (sync or async ``func``) into an SDK MCP tool.

    The SDK expects an async function taking a single dict arg and returning
    ``{"content": [{"type": "text", "text": "..."}]}``. We wrap our existing
    ``func`` and JSON-encode any non-string return value.
    """

    async def impl(args: dict[str, Any]) -> dict[str, Any]:
        try:
            result: Any = t.func(**(args or {}))
            if inspect.isawaitable(result):
                result = await result  # type: ignore[assignment]
        except Exception as e:  # noqa: BLE001 — surface to the model
            return {
                "content": [{"type": "text", "text": f"ERROR: {type(e).__name__}: {e}"}],
                "isError": True,
            }
        text = (
            result
            if isinstance(result, str)
            else json.dumps(result, indent=2, default=str)
        )
        return {"content": [{"type": "text", "text": text}]}

    # Apply the @tool decorator programmatically.
    return sdk_tool(t.name, t.description, t.input_schema)(impl)


# ── Options builder ────────────────────────────────────────────────────────


def build_options(
    *,
    cfg: AgentConfig,
    system: str,
    tools: list[Tool] | None = None,
    max_turns: int = 30,
) -> ClaudeAgentOptions:
    """Construct `ClaudeAgentOptions` for a given agent + tool list."""
    mcp_servers: dict[str, Any] = {}
    allowed_tools: list[str] = []
    if tools:
        sdk_tools = [to_sdk_tool(t) for t in tools]
        mcp_servers = {
            "nathan": create_sdk_mcp_server("nathan", "1.0.0", sdk_tools),
        }
        allowed_tools = [f"mcp__nathan__{t.name}" for t in tools]

    return ClaudeAgentOptions(
        system_prompt=system,
        model=cfg.model,
        effort=cfg.effort,  # type: ignore[arg-type]  # Literal['low','medium','high','xhigh','max']
        # ThinkingConfigAdaptive is a TypedDict — must construct with type='adaptive'
        # so the SDK transport finds the required "type" key.
        thinking=ThinkingConfigAdaptive(type="adaptive") if cfg.thinking else None,
        max_turns=max_turns,
        mcp_servers=mcp_servers,
        allowed_tools=allowed_tools,
        # We trust our own MCP tools; skip the user-approval prompt.
        permission_mode="bypassPermissions",
        # Don't load the user's Claude Code skills / slash commands / settings
        # — Nathan's Brain agents should be reproducible and isolated.
        setting_sources=[],
    )


# ── Result type ────────────────────────────────────────────────────────────


@dataclass(slots=True)
class RunResult:
    """Final state of one agent run (one-shot or one multi-turn turn)."""

    text: str
    stop_reason: str
    tool_calls: list[tuple[str, dict[str, Any], str]]


# ── Message-stream consumer (shared by one-shot & multi-turn paths) ────────


def _accumulate(message: Any, text_parts: list[str], tool_calls: list[tuple[str, dict, str]]) -> str | None:
    """Update accumulators from one streamed message; return stop_reason if final."""
    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, TextBlock):
                text_parts.append(block.text)
            elif isinstance(block, ToolUseBlock):
                tool_calls.append((block.name, dict(block.input or {}), ""))
        return None
    if isinstance(message, ResultMessage):
        return getattr(message, "subtype", None) or "end_turn"
    # SystemMessage, UserMessage, StreamEvent, RateLimitEvent — ignored for v0.1
    return None


def _finalize(text_parts: list[str], stop_reason: str, tool_calls: list[tuple[str, dict, str]]) -> RunResult:
    return RunResult(
        text="\n".join(text_parts).strip(),
        stop_reason=stop_reason,
        tool_calls=tool_calls,
    )


# ── One-shot agent call ────────────────────────────────────────────────────


async def run_one_shot(
    *,
    cfg: AgentConfig,
    system: str,
    prompt: str,
    tools: list[Tool] | None = None,
    max_turns: int = 30,
) -> RunResult:
    """Run an agent on a single prompt and return its final result.

    Use this for stateless specialist calls (Estimator, Equipment, …). For
    multi-turn conversations (the orchestrator session), use
    `nathan.orchestrator.Session` which holds a `ClaudeSDKClient` open.
    """
    options = build_options(cfg=cfg, system=system, tools=tools, max_turns=max_turns)

    text_parts: list[str] = []
    tool_calls: list[tuple[str, dict, str]] = []
    stop_reason = "unknown"

    async for message in query(prompt=prompt, options=options):
        sr = _accumulate(message, text_parts, tool_calls)
        if sr is not None:
            stop_reason = sr

    return _finalize(text_parts, stop_reason, tool_calls)
