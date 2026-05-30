# Functional Requirements & Tool Spec

## Monarch Data Ingestion Engine
The system must read a native Monarch Money transactions export CSV file containing the following minimal schema parameters: Date, Merchant, Amount, Category, Account, Notes.

The ingestion pipeline must parse text values to clean date-time objects and standardize numerical cashflows (ensuring consistency regarding whether expenses or incomes are expressed via negative/positive signed metrics).

Category Normalization Map: The database must segment standard category entries dynamically into binary classifications: Fixed Core Expenses (e.g., Rent, Utilities, Auto Loan) vs. Discretionary/Variable Expenses (e.g., Travel, Restaurants, Entertainment).

## Tool Definitions Schema
The LLM must have visibility to the following core python tool mechanisms via function decorators:

```Python
from langchain_core.tools import tool

@tool
def get_historical_baseline(months_back: int = 3) -> dict:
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

## Synthesis UI/UX Requirements
The response must state explicit mathematical truths upfront: Current Free Cash Flow, Adjusted Simulation Cash Flow, Net Leftover Liquid Margin.

The system must isolate specific behavioral trade-offs (e.g., "To support this property transaction, your weekly dining allowance must adapt from an average of $150 down to $45").