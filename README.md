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

# 3. Set your Anthropic API key
copy .env.example .env
# edit .env and paste your key from https://console.anthropic.com/

# 4. Talk to Nathan's Brain
nathan                      # interactive CLI
nathan "How much dirt do I need to remove from a 40x60 pad cut 3 feet deep?"
```

## Architecture

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full picture: model tiering, prompt-cached system prompts, multi-agent routing, and the tool layer.

## Tech stack

- **Python 3.11+** — best ecosystem for LLM agents, PDF/PPTX generation, scientific math
- **Anthropic SDK** (Claude Opus 4.7 / Sonnet 4.6 / Haiku 4.5) — tiered per agent for cost/quality balance
- **Adaptive thinking** + **prompt caching** baked in from day one
- **ReportLab** for PDFs, **python-pptx** for PowerPoint, **NumPy/SymPy** for math

## License

Private. © Nathan, all rights reserved.
