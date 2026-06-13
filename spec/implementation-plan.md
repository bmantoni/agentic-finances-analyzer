# Implementation Plan

This document tracks the staged delivery of FALCON and the acceptance criteria used to validate each stage.

## Current Status

All core stages are implemented and the test suite is green. The project is in a functional, iteratively improvable state.

## Stage 1 — Data Ingestion & Storage
- [x] Parse Monarch Money CSV exports (`Date`, `Merchant`, `Amount`, `Category`; optional `Account`/`Notes`).
- [x] Normalize dates and signed cash-flow amounts.
- [x] Store transactions in a local SQLite database (`data/falcon.db`).
- [x] Acceptance: `falcon ingest` loads CSVs and `falcon baseline` returns averages.

## Stage 2 — Deterministic Calculation Engine
- [x] Compute 3-6 month rolling category averages.
- [x] Classify categories as income, fixed, discretionary, or excluded.
- [x] Excluded categories (transfers, credit card payments, loan repayments) do not count toward totals.
- [x] Acceptance: Calculation tests pass with deterministic assertions.

## Stage 3 — Simulation Engine
- [x] Model new/modified recurring expenses and income.
- [x] Support `is_new=true` (add on top) and `is_new=false` (replace existing baseline).
- [x] Generate pure-math warnings (deficit, zero buffer, critical buffer).
- [x] Acceptance: Simulation tests cover new expense, new income, replace vs add, excluded categories, and zero-buffer warnings.

## Stage 4 — Extraction & Synthesis
- [x] LLM extraction of scenario variables with structured JSON schema.
- [x] Rule-based fallback when LLM is unavailable.
- [x] Template-based synthesis with required exact headers: `Current Free Cash Flow`, `Adjusted Simulation Cash Flow`, `Net Leftover Liquid Margin`.
- [x] LLM synthesis path validates required headers and falls back to template if missing.
- [x] Acceptance: Synthesis tests enforce exact headers and zero-buffer warning text.

## Stage 5 — Tool Layer & CLI
- [x] Wrap deterministic functions with `langchain-core` `@tool` decorator.
- [x] Implement CLI commands: `ingest`, `baseline`, `simulate`, `ask`, `agent`, `scenario`, `remove`, `clear`.
- [x] Add `--local` flag to disable LLM calls.
- [x] Acceptance: Tool tests verify correct baseline/simulation outputs.

## Stage 6 — LangGraph Agent Orchestration
- [x] LangGraph workflow in `src/falcon/agent.py`.
- [x] Uses a structured LLM planning node before deterministic tool execution.
- [x] Supports OpenAI, Kimi, and Anthropic providers via `LLMClient`.
- [x] Routes planned baseline and simulation steps before synthesis.
- [x] Records plan, tool-call, tool-result, and final-response trace entries for `--verbose` inspection.
- [x] Acceptance: Agent tests verify planned simulation, baseline-to-simulation routing, and fallback synthesis.

## Stage 7 — State Management
- [x] Persistent scenario state in `data/scenario_state.json`.
- [x] Iterative modifications replace prior modifications for the same category.
- [x] `--fresh` flag resets state.
- [x] Acceptance: State tests verify add/replace/serialization.

## Stage 8 — Testing, Review & Spec Drift Detection
- [x] Unit/integration test suite covering ingestion, database, calculations, simulation, extraction, synthesis, tools, state, and agent.
- [x] Run tests after each change.
- [x] Run reviewer agent for code quality checks.
- [x] Run spec-drift-detector agent to keep specs/docs aligned with code.

## Future Considerations
- DuckDB backend (optional performance enhancement).
- More advanced LangGraph workflows for multi-scenario branching and persisted graph checkpoints.
- Multi-user / per-user state scoping.
- Runtime category-mapping customization.
- Dynamic baseline-months label in synthesis report.
