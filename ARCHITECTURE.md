# Architecture

## The big picture

```
                ┌─────────────────────┐
   user input ─▶│  Orchestrator       │  Claude Opus 4.7 — routing + planning
                │  (router + planner) │
                └──────────┬──────────┘
                           │ dispatches to one or more specialists
        ┌──────────────────┼──────────────────┬──────────────────┐
        ▼                  ▼                  ▼                  ▼
   ┌─────────┐       ┌───────────┐      ┌──────────┐      ┌─────────────┐
   │Estimator│       │ Equipment │      │Groundwork│      │  Drawings   │
   │(Opus)   │       │ (Sonnet)  │      │(Sonnet)  │      │(Opus+vision)│
   └────┬────┘       └─────┬─────┘      └────┬─────┘      └──────┬──────┘
        │                  │                 │                   │
        └──────────────────┴────────┬────────┴───────────────────┘
                                    ▼
                          ┌──────────────────┐
                          │  Tool layer      │  Domain-specific Python:
                          │                  │   • cut/fill calculators
                          │                  │   • soil swell factors
                          │                  │   • equipment productivity
                          │                  │   • PDF / PPTX generators
                          │                  │   • unit conversion + math
                          └──────────────────┘
```

## Why a multi-agent design

A single mega-prompt would either (a) waste tokens loading excavation knowledge for "draft an email" requests, or (b) be too shallow on technical depth. The orchestrator routes by intent:

- **Quick conversational replies** → Orchestrator answers directly (Opus 4.7, low effort).
- **Estimation / quoting** → `Estimator` agent with cut/fill tools, soil swell factors, equipment hourly rates.
- **"Read this blueprint and tell me how many yards"** → `Drawings` agent (vision-enabled) hands measurements to `Estimator`.
- **"Build me a proposal PDF for this estimate"** → `Documents` agent assembles output using ReportLab templates.

## Model tiering

Different agents use different Claude models to balance cost and capability. Per the [Anthropic pricing tiers](https://platform.claude.com/docs/en/pricing):

| Agent | Model | Why |
|---|---|---|
| Orchestrator | `claude-opus-4-7` | Routing decisions affect everything downstream — worth the smarter model |
| Estimator | `claude-opus-4-7` | Estimating is intelligence-sensitive; getting numbers wrong costs Nathan real money |
| Equipment | `claude-sonnet-4-6` | Mostly factual lookup; Sonnet is fast and accurate enough |
| Groundwork | `claude-sonnet-4-6` | Same — factual + procedural, well within Sonnet's range |
| Drawings | `claude-opus-4-7` | Vision + spatial reasoning; Opus 4.7 has high-res image support (up to 2576px) |
| Documents | `claude-sonnet-4-6` | Templated output; Sonnet is plenty |
| Math | `claude-opus-4-7` + adaptive thinking | Multi-step calculations benefit from deep reasoning |
| Brainstorm | `claude-opus-4-7` | Creativity + breadth |

## Adaptive thinking

Every agent uses `thinking={"type": "adaptive"}` — Claude decides per-request when and how much to think. Per agent, `effort` is tuned:

- `xhigh` for **Estimator**, **Drawings**, and **Math** (correctness matters most)
- `high` for **Orchestrator**, **Groundwork**, **Equipment** (balanced)
- `medium` for **Documents** (templated, less reasoning-heavy)
- `low` for status/lookup queries that don't need thinking

## Prompt caching

Each specialist agent has a large, **stable** system prompt encoding its domain knowledge (excavation rules of thumb, equipment specs, ASTM soil classes, etc.). These prompts are flagged with `cache_control: {type: "ephemeral"}` so the first request pays the cache-write premium and every subsequent request in the same 5-minute window pays ~10% of input price for that prefix.

The orchestrator's system prompt is *frozen* — no timestamps, user IDs, or other per-request data interpolated into it. Volatile context (date, current project) is injected as a user-turn `<system-reminder>` block instead, preserving the cache.

## The tool layer

Tools are plain Python functions exposed to the agents through the Anthropic SDK's tool-use mechanism. Initial set:

| Tool | What it does |
|---|---|
| `calc_cut_fill_volume` | Cut/fill volumes from area + depths |
| `apply_soil_swell` | Apply swell factor by soil type (sand, clay, rock, topsoil...) |
| `equipment_productivity` | Look up cubic yards/hour for an excavator/dozer/loader by size + soil type |
| `unit_convert` | Length / area / volume / mass unit conversion |
| `generate_pdf_estimate` | Render a `Estimate` object to a polished PDF |
| `generate_pptx_presentation` | Build a multi-slide presentation from an outline |
| `solve_math` | SymPy-backed equation solver for non-trivial geometry |

Tools live in [`nathan/tools/`](./nathan/tools/). Adding a new tool means: write a Python function + JSON schema, register it with the agent that should use it. No framework lock-in.

## Memory

`data/memory/` (gitignored) stores per-project files Nathan's Brain can read across sessions — project notes, equipment fleet inventory, contact lists. Eventually this becomes the backend for Claude's [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool).

## What's intentionally NOT here yet

- **Web UI** — CLI first, web later. Easier to iterate on capabilities before designing UI.
- **Voice / dictation** — fits naturally on top once the agent layer is solid.
- **Vision / drawing reading** — stubbed but not wired up. Will come in next iteration.
- **Memory tool** — manual file reads for now. Will switch to Claude's memory tool once the storage layer is shaped.
- **Authenticated multi-user access** — single-user (Nathan) for now.

## Code layout

```
nathan/
├── config.py            Env loading + per-agent model/effort config
├── llm.py               Anthropic client wrapper (caching, streaming, error handling)
├── orchestrator.py      Top-level router agent
├── cli.py               Interactive REPL entry point
├── agents/
│   ├── base.py          Base agent class (shared system-prompt rendering, tool calling loop)
│   ├── estimator.py
│   ├── equipment.py
│   ├── groundwork.py
│   ├── drawings.py
│   ├── documents.py
│   ├── math_agent.py
│   └── brainstorm.py
├── tools/
│   ├── excavation_calc.py
│   ├── equipment_db.py
│   ├── unit_convert.py
│   ├── math_solver.py
│   ├── pdf_gen.py
│   └── pptx_gen.py
└── knowledge/
    └── excavation.py    Soil swell factors, equipment productivity tables, etc.
```
