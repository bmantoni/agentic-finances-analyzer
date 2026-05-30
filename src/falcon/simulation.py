"""Simulation engine for cash flow shocks and what-if scenarios."""

from typing import Dict, List, Optional
from dataclasses import dataclass, field
from .database import Database


@dataclass
class CashFlowModification:
    """A single modification to cash flow."""
    name: str
    category: str
    monthly_amount: float
    direction: str  # "income" or "expense"
    is_new: bool = True  # True if new category, False if modifying existing


class SimulationEngine:
    """Deterministic simulation engine for financial scenarios."""
    
    def __init__(self, db: Database):
        self.db = db
    
    def calculate_scenario(
        self,
        modifications: List[CashFlowModification],
        baseline_months: int = 6
    ) -> Dict:
        """Run a what-if scenario and return the impact."""
        from .calculations import CalculationEngine
        
        calc = CalculationEngine(self.db)
        
        # Compute baselines in-memory without side effects
        baseline_df = calc.compute_category_baselines(months=baseline_months)
        baselines = self._baselines_to_dict(baseline_df)
        baseline_summary = self._compute_summary(baselines)
        
        # Start with current baselines
        projected = {k: dict(v) for k, v in baselines.items()}
        
        # Apply modifications
        new_income = 0.0
        new_expenses = 0.0
        mod_details = []
        
        for mod in modifications:
            # monthly_amount is always positive magnitude; direction determines sign
            if mod.direction == "income":
                delta = abs(mod.monthly_amount)
            else:
                delta = -abs(mod.monthly_amount)
            
            # Case-insensitive category matching
            matched_category = self._find_category_case_insensitive(mod.category, projected)
            
            if matched_category and not mod.is_new:
                # Replace existing baseline amount - compute actual delta
                old_amount = projected[matched_category]["amount"]
                projected[matched_category]["amount"] = delta
                actual_delta = delta - old_amount
                if mod.direction == "income":
                    new_income += actual_delta
                else:
                    new_expenses += abs(actual_delta)
            elif matched_category:
                # Add to existing baseline
                projected[matched_category]["amount"] += delta
                if mod.direction == "income":
                    new_income += delta
                else:
                    new_expenses += abs(delta)
            else:
                # New category
                projected[mod.category] = {
                    "amount": delta,
                    "direction": mod.direction
                }
                if mod.direction == "income":
                    new_income += delta
                else:
                    new_expenses += abs(delta)
            
            mod_details.append({
                "name": mod.name,
                "category": mod.category,
                "monthly_amount": abs(mod.monthly_amount),
                "direction": mod.direction,
                "is_new": mod.is_new
            })
        
        # Calculate new totals using same exclusion logic as baseline
        projected_summary = self._compute_summary(projected)
        projected_income = projected_summary["total_income"]
        projected_expenses = projected_summary["total_expenses"]
        projected_discretionary = projected_summary["discretionary"]
        
        # Include category breakdown for synthesis trade-offs
        category_breakdown = {
            k: {
                "amount": abs(v["amount"]),
                "direction": v["direction"],
                "classification": v.get("classification", "discretionary")
            }
            for k, v in projected.items()
        }
        
        return {
            "baseline": baseline_summary,
            "modifications": mod_details,
            "projected": {
                "total_income": projected_income,
                "total_expenses": projected_expenses,
                "discretionary": projected_discretionary,
                "excluded_expenses": projected_summary["excluded_expenses"],
                "total_fixed": projected_summary["total_fixed"],
                "total_discretionary_expenses": projected_summary["total_discretionary_expenses"]
            },
            "impact": {
                "income_change": new_income,
                "expense_change": new_expenses,
                "discretionary_change": projected_discretionary - baseline_summary["discretionary"]
            },
            "category_breakdown": category_breakdown,
            "warnings": self._generate_warnings(
                baseline_summary["discretionary"],
                projected_discretionary
            )
        }
    
    def _find_category_case_insensitive(self, category: str, projected: Dict) -> Optional[str]:
        """Find a category in projected baselines with case-insensitive matching."""
        category_lower = category.lower()
        for existing_category in projected:
            if existing_category.lower() == category_lower:
                return existing_category
        return None
    
    def _baselines_to_dict(self, baseline_df) -> Dict:
        """Convert baseline DataFrame to dictionary."""
        result = {}
        for _, row in baseline_df.iterrows():
            result[row["category"]] = {
                "amount": row["avg_monthly_amount"],
                "direction": row["direction"],
                "classification": row.get("classification", "discretionary")
            }
        return result
    
    def _compute_summary(self, baselines: Dict) -> Dict:
        """Compute summary from baselines dictionary."""
        income = sum(v["amount"] for v in baselines.values() if v["direction"] == "income" and v.get("classification") != "excluded")
        expenses = {k: v for k, v in baselines.items() if v["direction"] == "expense"}
        
        # Exclude transfer/payment categories (e.g., credit card payments, transfers)
        excluded = sum(v["amount"] for v in expenses.values() if v.get("classification") == "excluded")
        actual_expenses = {k: v for k, v in expenses.items() if v.get("classification") != "excluded"}
        
        fixed_expenses = sum(v["amount"] for v in actual_expenses.values() if v.get("classification") == "fixed")
        disc_expenses = sum(v["amount"] for v in actual_expenses.values() if v.get("classification") != "fixed")
        
        total_expenses = fixed_expenses + disc_expenses
        discretionary = income + total_expenses  # expenses are negative
        
        return {
            "total_income": income,
            "total_expenses": abs(total_expenses),
            "total_fixed": abs(fixed_expenses),
            "total_discretionary_expenses": abs(disc_expenses),
            "excluded_expenses": abs(excluded),
            "discretionary": discretionary
        }
    
    def _generate_warnings(self, old_disc: float, new_disc: float) -> List[str]:
        """Generate warnings based on discretionary buffer changes."""
        warnings = []
        
        if old_disc > 0 and new_disc <= 0:
            warnings.append("WARNING: This scenario eliminates your discretionary buffer entirely.")
        elif old_disc > 0 and new_disc < old_disc * 0.2:
            warnings.append("WARNING: Your discretionary buffer is critically low (< 20% of current).")
        
        if abs(new_disc) < 0.01 and old_disc > 0:
            warnings.append("WARNING: Your discretionary buffer has hit exactly zero.")
        
        return warnings
