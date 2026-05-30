"""LangChain-style tools for LLM integration.

These tools are exposed to the LLM via @tool decorators and provide
structured interfaces for financial analysis.
"""

from typing import Dict, List, Optional
from langchain_core.tools import tool

from .database import Database
from .calculations import CalculationEngine
from .simulation import SimulationEngine, CashFlowModification


# Global database instance for tool execution
# In production, this would be injected via dependency injection
_db_instance: Optional[Database] = None


def set_database(db: Database):
    """Set the global database instance for tool execution."""
    global _db_instance
    _db_instance = db


def _get_db() -> Database:
    """Get the database instance, raising if not set."""
    if _db_instance is None:
        raise RuntimeError("Database not initialized. Call set_database() first.")
    return _db_instance


@tool
def get_historical_baseline(months_back: int = 3) -> dict:
    """
    Queries the database to establish historical baselines.
    Returns calculated monthly averages for Income, Fixed Expenses,
    and detailed breakdowns of Discretionary categories.
    
    Args:
        months_back: Number of months to look back for baseline calculation (default: 3)
    
    Returns:
        Dictionary with baseline financial data including income, expenses, 
        fixed vs discretionary breakdown, and free cash flow.
    """
    db = _get_db()
    calc = CalculationEngine(db)
    calc.save_baselines(months=months_back)
    summary = calc.get_baseline_summary()
    breakdown = calc.get_detailed_breakdown()
    
    return {
        "months_analyzed": months_back,
        "total_monthly_income": summary["total_income"],
        "total_monthly_expenses": summary["total_expenses"],
        "fixed_expenses": summary["total_fixed"],
        "discretionary_expenses": summary["total_discretionary_expenses"],
        "excluded_expenses": summary.get("excluded_expenses", 0.0),
        "free_cash_flow": summary["discretionary"],
        "breakdown": breakdown
    }


@tool
def simulate_cash_flow_shock(
    new_recurring_expenses: Optional[list] = None,
    new_recurring_income: Optional[list] = None,
    months_back: int = 6
) -> dict:
    """
    Performs pure arithmetic mapping of added future variables against the
    historical baseline to generate an exact calculation of free cash flow compression.
    
    Args:
        new_recurring_expenses: List of expense dicts with keys 'name', 'category', 'monthly_amount', 'is_new'
        new_recurring_income: List of income dicts with keys 'name', 'category', 'monthly_amount', 'is_new'
        months_back: Number of months to look back for baseline calculation (default: 6)
    
    Returns:
        Dictionary with baseline and projected cash flow, impact analysis, and warnings.
    """
    new_recurring_expenses = new_recurring_expenses or []
    new_recurring_income = new_recurring_income or []
    
    db = _get_db()
    modifications = []
    
    for exp in new_recurring_expenses:
        modifications.append(CashFlowModification(
            name=exp.get("name", "New Expense"),
            category=exp.get("category", "uncategorized"),
            monthly_amount=exp.get("monthly_amount", 0),
            direction="expense",
            is_new=exp.get("is_new", True)
        ))
    
    for inc in new_recurring_income:
        modifications.append(CashFlowModification(
            name=inc.get("name", "New Income"),
            category=inc.get("category", "uncategorized"),
            monthly_amount=inc.get("monthly_amount", 0),
            direction="income",
            is_new=inc.get("is_new", True)
        ))
    
    sim = SimulationEngine(db)
    result = sim.calculate_scenario(modifications, baseline_months=months_back)
    
    return {
        "baseline_free_cash_flow": result["baseline"]["discretionary"],
        "adjusted_free_cash_flow": result["projected"]["discretionary"],
        "net_leftover_liquid_margin": result["projected"]["discretionary"],
        "baseline_monthly_income": result["baseline"]["total_income"],
        "baseline_monthly_expenses": result["baseline"]["total_expenses"],
        "projected_monthly_income": result["projected"]["total_income"],
        "projected_monthly_expenses": result["projected"]["total_expenses"],
        "income_changes": result["impact"]["income_change"],
        "expense_changes": result["impact"]["expense_change"],
        "net_change": result["impact"]["discretionary_change"],
        "warnings": result["warnings"],
        "modifications_applied": result["modifications"]
    }


# List of all available tools for LLM binding
FALCON_TOOLS = [get_historical_baseline, simulate_cash_flow_shock]
