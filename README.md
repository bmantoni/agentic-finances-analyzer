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

For development (includes pytest, black, ruff, mypy):

```bash
pip install -e ".[dev]"
```

### 3. Configure Environment (Optional)

For LLM-powered extraction and synthesis, create a `.env` file:

```bash
cp .env.example .env
```

Edit `.env` and add your OpenAI API key:

```env
OPENAI_API_KEY=your-api-key-here
FALCON_LLM_MODEL=gpt-4o  # Optional, defaults to gpt-4o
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
# Basic what-if question (uses rule-based extraction + template synthesis)
falcon ask "What if I bought a house with a $3000 mortgage?"

# Iterative scenarios (state persists between calls)
falcon ask "And what if I rented out a room for $800?"
falcon ask "What if the mortgage was only $2500 instead?"  # Updates existing mod

# Start fresh
falcon ask "What if I got a new car?" --fresh

# Local-only mode (no API calls, data stays on machine)
falcon ask "How am I doing?" --local
```

### 3. Agent Mode (True Tool-Calling with LLM)

For complex questions that require the LLM to decide which tools to call:

```bash
# LLM decides whether to get baseline, simulate, or both
falcon agent "How much free cash flow do I have, and what if I bought a rental property?"

# The agent will:
# 1. Call get_historical_baseline() to understand your current state
# 2. Call simulate_cash_flow_shock() with extracted modifications
# 3. Synthesize a contextual response with specific trade-offs
```

**Note:** Agent mode requires an OpenAI API key. Use `--local` or `falcon ask` for offline operation.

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

Expenses are automatically classified as:
- **Fixed Core Expenses**: Rent, Mortgage, Auto Payment, Insurance, Utilities, etc.
- **Discretionary Expenses**: Dining, Entertainment, Shopping, Travel, etc.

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

All 25 tests should pass, including:
- Pure Math Test (zero buffer warning)
- Entity Disambiguation Test (revenue vs liability)
- End-to-end extraction and synthesis tests
- Tool command tests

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
- **LLM Mode**: Financial scenario summaries are sent to OpenAI. Use `--local` to disable.
- **Database**: SQLite database stored locally in `data/falcon.db`.
- **State**: Scenario state stored in `data/scenario_state.json`.

## License

MIT License
