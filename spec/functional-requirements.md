# Functional Requirements & Tool Spec

## Monarch Data Ingestion Engine
The system must read a native Monarch Money transactions export CSV file containing the following minimal schema parameters: Date, Merchant, Amount, Category. Optional columns such as Account and Notes may be present but are not required by the ingestion pipeline.

The ingestion pipeline must parse text values to clean date-time objects and standardize numerical cashflows (ensuring consistency regarding whether expenses or incomes are expressed via negative/positive signed metrics).

Category Normalization Map: The database must segment standard category entries dynamically into four classifications: Income, Fixed Core Expenses (e.g., Rent, Utilities, Auto Loan), Discretionary/Variable Expenses (e.g., Travel, Restaurants, Entertainment), and Excluded (e.g., Transfers, Credit Card Payments, Loan Repayments). Excluded categories are ignored in income/expense totals because they represent non-cash-flow or double-counted transactions.

## Tool Definitions Schema
The LLM must have visibility to the following core python tool mechanisms via function decorators:

```Python
from langchain_core.tools import tool

@tool
def get_historical_baseline(months_back: int = 6) -> dict:
    """
    Queries the database to establish historical baselines.
    Returns calculated monthly averages for Income, Fixed Expenses, 
    and detailed breakdowns of Discretionary categories.
    """
    pass

@tool
def simulate_cash_flow_shock(new_recurring_expenses: list, new_recurring_income: list) -> dict:
    """
    Performs pure arithmetic mapping of added future variables against the 
    historical baseline to generate an exact calculation of free cash flow compression.
    """
    pass
```

The `@tool` decorator from `langchain-core` provides consistent tool interfaces for deterministic financial functions. Agent orchestration is implemented with LangGraph in `src/falcon/agent.py`: the LLM produces a structured plan, then the graph deterministically routes through baseline, simulation, and synthesis nodes.

## Synthesis UI/UX Requirements
The response must state explicit mathematical truths upfront: Current Free Cash Flow, Adjusted Simulation Cash Flow, Net Leftover Liquid Margin.

The system must isolate specific behavioral trade-offs (e.g., "To support this property transaction, your weekly dining allowance must adapt from an average of $150 down to $45").
