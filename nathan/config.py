"""Per-agent configuration: model, effort, max_tokens.

Auth is handled by ``claude-agent-sdk`` via the locally-installed Claude
Code binary — there is no API key in this codebase. If you're logged into
Claude Code with a Max account (``claude login``), Max quota is used.

Reading model/effort values from env vars where present lets Nathan tweak
the mix without touching code. Defaults reflect the tiering decisions in
ARCHITECTURE.md (Opus 4.7 where intelligence matters, Sonnet 4.6 elsewhere).
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load .env early so env-var overrides apply.
load_dotenv()


# ── Models ──────────────────────────────────────────────────────────────────
# Use exact Anthropic model IDs. Do NOT append date suffixes to these aliases.

OPUS = "claude-opus-4-7"
SONNET = "claude-sonnet-4-6"
HAIKU = "claude-haiku-4-5"


@dataclass(frozen=True, slots=True)
class AgentConfig:
    """Per-agent runtime config: model + effort + thinking toggle.

    `max_tokens` was meaningful when we drove the API directly. The Agent SDK
    manages output length itself, so we just keep the field for future use
    (e.g. as a hint to the model in the system prompt).
    """

    model: str
    effort: str  # "low" | "medium" | "high" | "xhigh" | "max"
    max_tokens: int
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

# Meta-specialist: rewrites other specialists' system prompts. Needs the most
# careful reasoning we have — a bad rewrite poisons every downstream eval run.
ANNEALER = AgentConfig(
    model=_env("NATHAN_ANNEALER_MODEL", OPUS),
    effort=_env("NATHAN_ANNEALER_EFFORT", "xhigh"),
    max_tokens=32_000,
    thinking=True,
)

# Judge for semantic scoring in the anneal loop. Sonnet is fast and stable
# enough for one-criterion-per-case verdicts; Opus would burn budget here.
JUDGE = AgentConfig(
    model=_env("NATHAN_JUDGE_MODEL", SONNET),
    effort=_env("NATHAN_JUDGE_EFFORT", "medium"),
    max_tokens=4_000,
    thinking=False,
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


# ── Claude Code availability ────────────────────────────────────────────────


def require_claude_code() -> str:
    """Return the path to the `claude` binary or raise with a helpful message."""
    path = shutil.which("claude")
    if path:
        return path
    raise RuntimeError(
        "Claude Code is not installed or not on PATH.\n\n"
        "Nathan's Brain authenticates via Claude Code (Max plan) — no API key.\n"
        "Install: npm install -g @anthropic-ai/claude-code\n"
        "Then: claude login  (log in with your Max-plan Anthropic account)"
    )
