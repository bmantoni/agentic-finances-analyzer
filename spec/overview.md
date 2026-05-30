# Project Overview
Project Name: Personal AI Financial Forecasting Advisor (FALCON)
Target Builder Environment: Kimi for Coding / Multi-Agent Frameworks

## Complete Specification List
1. This file (overview.md)
2. system-architecture.md
3. functional-requirements.md
4. testing-strategy.md
5. implementation-plan.md

## Executive Summary & Objective
The objective of this project is to build an AI-powered financial advisory application that leverages historical transaction logs exported from Monarch Money to answer abstract, forward-looking "what-if" financial scenarios (e.g., real estate purchases, career transitions, lifestyle cost modifications).

Rather than relying on a Large Language Model (LLM) to perform fragile multi-row mathematical aggregations or arithmetic projections, the system utilizes an Agentic Tool-Calling Integration Pattern. The LLM acts strictly as a semantic router, variable extraction engine, and qualitative advisor, while all data processing, aggregations, and forward-looking financial simulations are executed deterministically via a Python data layer using a local SQLite/DuckDB database.

## Core Architectural Principles
Separation of Concerns: The LLM extracts intent and provides natural language synthesis. A Python core handles all arithmetic.

Deterministic Baseline Engine: Historical transaction logs are parsed programmatically to build fixed and discretionary baseline averages.

Zero-Temperature Routing: All structural planning and tool execution operations by the model must maintain a strict temperature = 0.0 configuration to eliminate hallucination vectors.

Stateful Flow: The system acts as a state machine, maintaining memory of past modifications to allow iterative scenario scaling (e.g., "What if the rent decreases by $200 from my initial scenario?").