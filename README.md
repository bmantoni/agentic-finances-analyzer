# FALCON - Personal AI Financial Forecasting Advisor

FALCON is an AI-powered financial advisory application that leverages historical transaction logs exported from Monarch Money to answer abstract, forward-looking "what-if" financial scenarios.

## Architecture Overview

FALCON follows an **Agentic Tool-Calling Integration Pattern** where:
- **LLM** acts as a semantic router, extracting intent and variables from natural language queries
- **Python data layer** handles all arithmetic, aggregations, and simulations deterministically using SQLite
- **Stateful flow** maintains memory of past modifications for iterative scenario planning

### Pipeline
1. **Extraction** → LLM parses user prompt into structured variables (JSON)
2. **Retrieval** → Python calculates historical averages from transaction database
3. **Simulation** → Backend computes net delta and applies shock to baseline budget
4. **Synthesis** → LLM generates personalized, context-aware advice

## Prerequisites

- Python 3.10+
- Monarch Money transaction export (CSV)
- OpenAI API key (optional - required for LLM mode only)

## Setup

### 1. Create Virtual Environment

```bash
# Create venv
python3 -m venv .venv

# Activate it
source .venv/bin/activate  # On Linux/Mac
# or
.venv\Scripts\activate  # On Windows
```

### 2. Install Dependencies

Since the package is in local development mode, install it with:

```bash
pip install -e .
```

This installs all dependencies (pandas, pydantic, click, langchain-core, openai) and makes the `falcon` command available.

**Note on orchestration:** deterministic financial functions are still wrapped with `langchain-core`'s `@tool` decorator. Agent mode uses LangGraph in `src/falcon/agent.py` to route a structured plan through baseline, simulation, and synthesis steps.

For development (includes pytest, black, ruff, mypy):

```bash
pip install -e ".[dev]"
```

### 3. Configure Environment (Optional)

For LLM-powered features, create a `.env` file:

```bash
cp .env.example .env
```

**Choose your LLM provider:**

**Option A: OpenAI (Default)**
```env
FALCON_LLM_PROVIDER=openai
OPENAI_API_KEY=sk-your-key-here
FALCON_LLM_MODEL=gpt-4o
```

**Option B: Kimi (Moonshot AI)**
```env
FALCON_LLM_PROVIDER=kimi
KIMI_API_KEY=your-kimi-key-here
FALCON_LLM_MODEL=moonshot-v1-8k
```

**Option C: Anthropic (Claude)**
```env
FALCON_LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-anthropic-key-here
FALCON_LLM_MODEL=claude-3-5-sonnet-20241022
```

**Privacy Note:** FALCON works fully in `--local` mode without any API calls. Your financial data never leaves your machine unless you explicitly use LLM features.

### 4. Ingest Your Data

Export transactions from Monarch Money and place the CSV in a directory (e.g., `monarch-exports/`).

```bash
# Ingest transactions (clears existing data by default)
falcon ingest monarch-exports/Transactions_YYYY-MM-DD.csv

# Or append to existing data
falcon ingest monarch-exports/Transactions_YYYY-MM-DD.csv --append
```

## Usage

Since `falcon` is installed in editable mode, you can run it as a module or use the console script:

```bash
# After 'pip install -e .', the falcon command should be available:
falcon --help

# If not available, run via Python module:
python -m falcon.cli --help

# Or use the development path:
PYTHONPATH=src python -m falcon.cli --help
```

### Command Overview

```
falcon [COMMAND] [OPTIONS]

Commands:
  ingest     Ingest Monarch Money CSV export
  baseline   Get historical baseline (income, expenses, free cash flow)
  simulate   Simulate cash flow shock with explicit modifications
  ask        Ask a what-if question (simplified pipeline)
  agent      Use LLM agent with tool-calling
  scenario   Show current scenario state
  remove     Remove a modification by category
  clear      Clear all modifications
```

### 1. Direct Tool Commands (Deterministic Data Layer)

Get your current financial baseline:

```bash
falcon baseline --months 6

# Output:
# Historical Baseline (6-month average):
#   Monthly Income:        $5,000.00
#   Monthly Expenses:      $2,400.00
#     - Fixed:             $1,700.00
#     - Discretionary:     $700.00
#   Free Cash Flow:        $2,600.00
```

Simulate specific scenarios:

```bash
# Add a new expense
falcon simulate --expense "New Car,auto_payment,500"

# Add multiple changes
falcon simulate \
  --expense "New Mortgage,mortgage,3000" \
  --income "Rental Income,rental_income,800"

# Output as JSON for scripting
falcon simulate --expense "New Car,auto_payment,500" --json
```

### 2. Simple Question Mode (Linear Pipeline)

Ask natural language questions:

```bash
# Basic what-if question (uses extraction + template synthesis)
falcon ask 'What if I bought a house with a $3000 mortgage?'

# Iterative scenarios (state persists between calls)
falcon ask 'And what if I rented out a room for $800?'
falcon ask 'What if the mortgage was only $2500 instead?'  # Updates existing mod

# Start fresh
falcon ask "What if I got a new car?" --fresh

# Local-only mode (no API calls, data stays on machine)
falcon ask "How am I doing?" --local
```

**Note:** `falcon ask` defaults to LLM mode if an API key is configured. Use `--local` for offline operation.

**Shell quoting:** use single quotes around queries with dollar amounts. In shells like zsh and bash, double quotes still expand `$3000` as a shell variable before Falcon receives the query.

### 3. Agent Mode (LangGraph-Planned Tool Execution)

The agent asks the configured LLM provider for a structured execution plan, then LangGraph routes that plan through deterministic tool nodes. This keeps model judgment in the planning and synthesis steps while code ensures every planned tool step runs before the final answer.

```bash
# Complex multi-step scenario - planner selects tools, graph executes them
falcon agent 'What if I reduced home improvement to $200 per month and got a $1500 second mortgage?'

# The agent will:
# 1. Call get_historical_baseline() to understand your current state
# 2. Call simulate_cash_flow_shock() with BOTH modifications:
#    - Replace home_improvement with $200 (is_new=false)
#    - Add second_mortgage with $1500 (is_new=true)
# 3. Synthesize a contextual response with specific trade-offs

# Another example: baseline + simulation
falcon agent 'How much free cash flow do I have, and can I afford a $3000 mortgage?'

# The agent will:
# 1. Call get_historical_baseline() first
# 2. Call simulate_cash_flow_shock() with the mortgage
# 3. Compare and give a recommendation
```

**How it works:**
- The planner returns structured JSON describing whether baseline and/or simulation are required
- LangGraph routes through the planned nodes (e.g., baseline → simulation → synthesis)
- Tool execution is deterministic once the plan is created
- It uses the actual tool results to generate advice with real numbers

**Supported Providers:**
- **OpenAI** (default): GPT-4o, GPT-4, GPT-3.5-turbo
- **Kimi (Moonshot AI)**: moonshot-v1-8k, moonshot-v1-32k, moonshot-v1-128k
- **Anthropic**: Claude 3.5 Sonnet, Claude 3 Opus, Claude 3 Haiku

Set `FALCON_LLM_PROVIDER` in your `.env` file to switch providers.

Use `--local` with any LLM-backed command (`falcon ask`, `falcon agent`) for offline operation.

### Managing Scenario State

```bash
# View current scenario with all active modifications
falcon scenario

# Remove a specific modification
falcon remove mortgage

# Clear all modifications
falcon clear
```

## How It Works

### Tool Definitions

The LLM has access to two core tools:

**`get_historical_baseline(months_back: int)`**
- Queries the database to establish historical baselines
- Returns: monthly averages for Income, Fixed Expenses, Discretionary Expenses, Free Cash Flow
- Includes detailed category breakdowns

**`simulate_cash_flow_shock(new_recurring_expenses: list, new_recurring_income: list)`**
- Performs pure arithmetic mapping of added future variables against historical baseline
- Returns: baseline FCF, adjusted FCF, net change, warnings, applied modifications
- Each modification needs: name, category, monthly_amount, is_new (optional)

### Category Classification

Transactions are automatically classified into four categories:

- **Fixed Core Expenses**: Rent, Mortgage, Auto Payment, Insurance, Utilities, etc.
- **Discretionary Expenses**: Dining, Entertainment, Shopping, Travel, etc.
- **Excluded**: Transfers, credit card payments, loan repayments, and other non-cash-flow items that should not count as income or expenses.
- **Income**: Paychecks and other recurring income.

This enables targeted behavioral trade-offs in the synthesis (e.g., "reduce weekly dining from $150 to $45").

### State Machine

The system maintains scenario state across invocations:
- Modifications are persisted to `data/scenario_state.json`
- Iterative queries build upon previous scenarios
- Use `--fresh` to start a new scenario

## Testing

Run the test suite:

```bash
pytest tests/ -v
```

All 30 tests should pass, including:
- Pure Math Test (zero buffer warning)
- Entity Disambiguation Test (revenue vs liability)
- End-to-end extraction and synthesis tests
- Tool command tests
- Agent tool-calling tests

## Project Structure

```
.
├── src/falcon/
│   ├── __init__.py
│   ├── cli.py                 # CLI interface
│   ├── data_ingestion.py      # Monarch Money CSV parsing
│   ├── database.py            # SQLite storage
│   ├── calculations.py        # Historical averages & baselines
│   ├── simulation.py          # Cash flow shock engine
│   ├── extraction.py          # LLM variable extraction
│   ├── synthesis.py           # Report generation
│   ├── state.py               # Scenario state machine
│   ├── categories.py          # Fixed vs Discretionary classification
│   ├── tools.py               # LangChain @tool decorated functions
│   └── llm_client.py          # OpenAI client with zero-temperature
├── tests/
│   └── test_falcon.py         # Test suite
├── spec/                      # Project specifications
├── monarch-exports/           # Your Monarch Money CSV files
├── data/                      # SQLite database and state files
├── pyproject.toml             # Package configuration
├── .env.example               # Environment variable template
└── README.md                  # This file
```

## Privacy & Security

- **Local Mode**: All processing happens on your machine. No data leaves your computer.
- **LLM Mode**: Financial scenario summaries are sent to the configured LLM provider (OpenAI, Kimi, or Anthropic). Use `--local` to disable.
- **Database**: SQLite database stored locally in `data/falcon.db`.
- **State**: Scenario state stored in `data/scenario_state.json`.

## License

MIT License
