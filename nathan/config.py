"""Per-agent configuration: model, effort, max_tokens.

Reading the values from env vars where present lets Nathan tweak the model
mix without touching code. Defaults reflect the tiering decisions in
ARCHITECTURE.md (Opus 4.7 where intelligence matters, Sonnet 4.6 elsewhere).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load .env early so every import below sees the values.
load_dotenv()


# ── Models ──────────────────────────────────────────────────────────────────
# Use exact Anthropic model IDs. Do NOT append date suffixes to these aliases.

OPUS = "claude-opus-4-7"
SONNET = "claude-sonnet-4-6"
HAIKU = "claude-haiku-4-5"


@dataclass(frozen=True, slots=True)
class AgentConfig:
    """Per-agent runtime config: model + effort + token budget."""

    model: str
    effort: str  # "low" | "medium" | "high" | "xhigh" | "max"
    max_tokens: int
    # Whether to enable adaptive thinking. Off by default on Opus 4.7;
    # turn on for agents whose work benefits from reasoning.
    thinking: bool = True


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# Defaults follow ARCHITECTURE.md. Override any of these via env vars without
# editing code.
ORCHESTRATOR = AgentConfig(
    model=_env("NATHAN_ORCHESTRATOR_MODEL", OPUS),
    effort=_env("NATHAN_ORCHESTRATOR_EFFORT", "high"),
    max_tokens=16_000,
    thinking=True,
)

ESTIMATOR = AgentConfig(
    model=_env("NATHAN_ESTIMATOR_MODEL", OPUS),
    effort=_env("NATHAN_ESTIMATOR_EFFORT", "xhigh"),
    max_tokens=32_000,
    thinking=True,
)

EQUIPMENT = AgentConfig(
    model=_env("NATHAN_EQUIPMENT_MODEL", SONNET),
    effort=_env("NATHAN_EQUIPMENT_EFFORT", "medium"),
    max_tokens=16_000,
    thinking=True,
)

GROUNDWORK = AgentConfig(
    model=_env("NATHAN_GROUNDWORK_MODEL", SONNET),
    effort=_env("NATHAN_GROUNDWORK_EFFORT", "high"),
    max_tokens=16_000,
    thinking=True,
)

DRAWINGS = AgentConfig(
    model=_env("NATHAN_DRAWINGS_MODEL", OPUS),
    effort=_env("NATHAN_DRAWINGS_EFFORT", "xhigh"),
    max_tokens=32_000,
    thinking=True,
)

DOCUMENTS = AgentConfig(
    model=_env("NATHAN_DOCUMENTS_MODEL", SONNET),
    effort=_env("NATHAN_DOCUMENTS_EFFORT", "medium"),
    max_tokens=16_000,
    thinking=False,
)

MATH = AgentConfig(
    model=_env("NATHAN_MATH_MODEL", OPUS),
    effort=_env("NATHAN_MATH_EFFORT", "xhigh"),
    max_tokens=16_000,
    thinking=True,
)

BRAINSTORM = AgentConfig(
    model=_env("NATHAN_BRAINSTORM_MODEL", OPUS),
    effort=_env("NATHAN_BRAINSTORM_EFFORT", "high"),
    max_tokens=16_000,
    thinking=True,
)


# ── Filesystem ──────────────────────────────────────────────────────────────

DATA_DIR = Path(_env("NATHAN_DATA_DIR", "./data")).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
DOCUMENTS_DIR = DATA_DIR / "documents"
MEMORY_DIR = DATA_DIR / "memory"
UPLOADS_DIR = DATA_DIR / "uploads"


def ensure_dirs() -> None:
    """Create data directories if missing. Safe to call repeatedly."""
    for d in (DATA_DIR, PROJECTS_DIR, DOCUMENTS_DIR, MEMORY_DIR, UPLOADS_DIR):
        d.mkdir(parents=True, exist_ok=True)


# ── API key sanity check ────────────────────────────────────────────────────


def require_api_key() -> str:
    """Return the API key or raise with an actionable message."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or key.endswith("REPLACE_ME"):
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and paste "
            "your key from https://console.anthropic.com/, then re-run."
        )
    return key
