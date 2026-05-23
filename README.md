# Nathan's Brain

An advanced multi-agent AI operating system built for **Nathan** — owner of an excavation company and multiple side projects. Nathan's Brain understands earthwork, equipment, blueprints, and groundwork, and can also draft documents, build presentations, run estimating math, and brainstorm across his whole business.

## What it does

Nathan's Brain is a **personal assistant + multi-agent orchestrator**. A top-level orchestrator routes each request to the right specialist agent:

| Agent | Role |
|---|---|
| **Estimator** | Excavation estimating — cut/fill volumes, material takeoffs, equipment hours, labor, pricing |
| **Equipment** | Heavy equipment knowledge — excavators, dozers, skid steers, loaders; capabilities, productivity rates |
| **Groundwork** | Soil mechanics, drainage, grading, compaction, base preparation, erosion control |
| **Drawings** | Reads blueprints, site plans, and survey drawings (vision) |
| **Documents** | Generates polished PDF proposals, estimates, and PowerPoint presentations |
| **Math** | Heavy-duty calculations — geometry, unit conversion, volume formulas, financial math |
| **Brainstorm** | Open-ended ideation for side projects, marketing, business strategy |

Every agent has access to **excavation-domain tools** (cut/fill calculators, soil swell factors, equipment productivity tables) and **document tools** (PDF + PPTX generation).

## Status

🚧 **Day 1 scaffold** — runnable CLI, orchestrator + first specialists wired up. Capabilities will be filled in iteratively.

## Quick start

```powershell
# 1. Install Python 3.11+ and `uv` (or use plain pip)
# 2. Install dependencies
uv sync                     # or: pip install -e .

# 3. Install Claude Code and log in with your Max-plan account
#    (no Anthropic API key needed — auth routes through Claude Code OAuth)
npm install -g @anthropic-ai/claude-code
claude login

# 4. (Optional) copy .env.example to .env to override default model / effort
copy .env.example .env

# 5. Talk to Nathan's Brain
nathan                      # interactive CLI
nathan "How much dirt do I need to remove from a 40x60 pad cut 3 feet deep?"
```

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full picture: model tiering, prompt-cached system prompts, multi-agent routing, and the tool layer.

## Tech stack

- **Python 3.11+** — best ecosystem for LLM agents, PDF/PPTX generation, scientific math
- **`claude-agent-sdk`** over Claude Code OAuth — runs off Max-plan quota; no API key, no pay-per-token billing
- **Claude Opus 4.7 / Sonnet 4.6 / Haiku 4.5** — tiered per agent for cost/quality balance
- **Adaptive thinking** + **prompt caching** handled by the SDK
- **ReportLab** for PDFs, **python-pptx** for PowerPoint, **NumPy/SymPy** for math

## Development

- **Evals**: `python -m tests.evals.run` runs the rubric-based scorecard against every specialist. Cases live under [tests/evals/cases/](./tests/evals/cases/). See the `eval-agent` skill for the workflow.
- **Self-anneal**: `python -m tests.evals.anneal.loop <specialist>` rewrites a specialist's system prompt to fix failing cases without regressing the rest. Candidates are written to `tests/evals/anneal/runs/`; Nathan paste-deploys winners manually.
- **Brand**: customer-facing visual style (PDFs, emails) is sourced from [nathan/knowledge/brand.py](./nathan/knowledge/brand.py). Don't hardcode colors anywhere else.

## License

Private. © Nathan, all rights reserved.
