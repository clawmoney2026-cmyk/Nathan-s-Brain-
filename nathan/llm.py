"""Thin Anthropic client wrapper.

The wrapper exists to centralise three things every agent does the same way:

1. **Prompt caching** — every agent has a stable system prompt. We mark it
   with ``cache_control: {type: "ephemeral"}`` so we only pay full input
   price on the first call inside a 5-minute window.
2. **Adaptive thinking** — Claude decides per-request when to think.
3. **Streaming for large outputs** — non-streaming requests at high
   ``max_tokens`` hit SDK HTTP timeouts, so we stream and collect the final
   message.

If you need behaviour the wrapper doesn't expose (e.g. raw event streams for
a TUI later), drop down to ``client.messages.stream(...)`` directly.
"""

from __future__ import annotations

import anthropic
from anthropic.types import MessageParam, TextBlock, ToolUseBlock

from nathan.config import AgentConfig, require_api_key

# One client per process. Anthropic's SDK is thread-safe.
_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    """Lazily construct the shared Anthropic client."""
    global _client
    if _client is None:
        # Will raise with a helpful message if the key is missing.
        require_api_key()
        _client = anthropic.Anthropic()
    return _client


def _system_blocks(system: str) -> list[dict]:
    """Wrap a system prompt string in a cacheable text block.

    Prompt caching is a prefix match — anything *after* this block (i.e. the
    user-turn messages) is volatile and will not be cached. That's the design.
    """
    return [
        {
            "type": "text",
            "text": system,
            "cache_control": {"type": "ephemeral"},
        }
    ]


def _build_kwargs(
    *,
    cfg: AgentConfig,
    system: str,
    messages: list[MessageParam],
    tools: list[dict] | None,
) -> dict:
    """Assemble the create() kwargs for a given agent."""
    kwargs: dict = {
        "model": cfg.model,
        "max_tokens": cfg.max_tokens,
        "system": _system_blocks(system),
        "messages": messages,
        "output_config": {"effort": cfg.effort},
    }
    if cfg.thinking:
        # Adaptive thinking is the only on-mode on Opus 4.7 and the
        # recommended mode on 4.6 family. Display defaults to "omitted" on
        # 4.7 — we don't need the reasoning surfaced in v0.1.
        kwargs["thinking"] = {"type": "adaptive"}
    if tools:
        kwargs["tools"] = tools
    return kwargs


def call(
    *,
    cfg: AgentConfig,
    system: str,
    messages: list[MessageParam],
    tools: list[dict] | None = None,
) -> anthropic.types.Message:
    """One-shot agent call. Streams under the hood for large outputs."""
    kwargs = _build_kwargs(cfg=cfg, system=system, messages=messages, tools=tools)

    # Stream if we're at risk of HTTP timeout on a non-streaming call
    # (max_tokens > ~16K is the rough cliff per the SDK guidance).
    if cfg.max_tokens > 16_000:
        with client().messages.stream(**kwargs) as stream:
            return stream.get_final_message()
    return client().messages.create(**kwargs)


def extract_text(message: anthropic.types.Message) -> str:
    """Pull the user-visible text from a response, skipping thinking blocks."""
    parts: list[str] = []
    for block in message.content:
        if isinstance(block, TextBlock):
            parts.append(block.text)
    return "\n".join(parts).strip()


def extract_tool_calls(message: anthropic.types.Message) -> list[ToolUseBlock]:
    """Extract any tool_use blocks from a response."""
    return [b for b in message.content if isinstance(b, ToolUseBlock)]
