"""Calculation engine for historical averages and baseline computation."""

import pandas as pd
from typing import Dict, List
from .database import Database
from .categories import CategoryNormalizer


class CalculationEngine:
    """Deterministic calculation engine for financial baselines."""
    
    def __init__(self, db: Database):
        self.db = db
        self.normalizer = CategoryNormalizer()
    
    def compute_category_baselines(self, months: int = 6) -> pd.DataFrame:
        """Compute average monthly spending/income per category over N months."""
        df = self.db.get_transactions(months=months)
        
        if df.empty:
            return pd.DataFrame(columns=["category", "avg_monthly_amount", "direction", "classification", "sample_months"])
        
        # Group by category and year_month, sum amounts
        monthly = df.groupby(["category", "year_month"])["amount"].sum().reset_index()
        
        # Compute average per category
        baseline = monthly.groupby("category").agg(
            avg_monthly_amount=("amount", "mean"),
            sample_months=("year_month", "count")
        ).reset_index()
        
        # Determine direction from overall sum
        direction_map = df.groupby("category")["amount"].sum().apply(
            lambda x: "income" if x > 0 else "expense"
        ).to_dict()
        baseline["direction"] = baseline["category"].map(direction_map)
        
        # Classify categories
        baseline["classification"] = baseline["category"].apply(self.normalizer.classify)
        
        return baseline
    
    def save_baselines(self, months: int = 6):
        """Compute and save baselines to database."""
        baseline_df = self.compute_category_baselines(months=months)
        for _, row in baseline_df.iterrows():
            self.db.save_baseline(
                category=row["category"],
                avg_amount=row["avg_monthly_amount"],
                direction=row["direction"],
                classification=row["classification"],
                sample_months=int(row["sample_months"])
            )
    
    def get_baseline_summary(self) -> Dict[str, float]:
        """Get summary of total income, expenses, and discretionary."""
        baselines = self.db.get_baselines()
        if baselines.empty:
            return {
                "total_income": 0.0,
                "total_expenses": 0.0,
                "total_fixed": 0.0,
                "total_discretionary": 0.0,
                "excluded_expenses": 0.0,
                "discretionary": 0.0
            }
        
        income = baselines[baselines["direction"] == "income"]["avg_monthly_amount"].sum()
        expenses = baselines[baselines["direction"] == "expense"]
        
        # Exclude transfer/payment categories (e.g., credit card payments, transfers)
        # These don't represent actual spending - the actual spending is captured in individual transactions
        excluded = expenses[expenses["classification"] == "excluded"]["avg_monthly_amount"].sum()
        actual_expenses = expenses[expenses["classification"] != "excluded"]
        
        fixed_expenses = actual_expenses[actual_expenses["classification"] == "fixed"]["avg_monthly_amount"].sum()
        disc_expenses = actual_expenses[actual_expenses["classification"] == "discretionary"]["avg_monthly_amount"].sum()
        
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
    
    def get_detailed_breakdown(self) -> Dict:
        """Get detailed breakdown by category with classifications."""
        baselines = self.db.get_baselines()
        if baselines.empty:
            return {}
        
        breakdown = {
            "income": [],
            "fixed_expenses": [],
            "discretionary_expenses": [],
            "excluded": []
        }
        
        for _, row in baselines.iterrows():
            item = {
                "category": row["category"],
                "avg_monthly_amount": abs(row["avg_monthly_amount"]),
                "sample_months": row["sample_months"]
            }
            
            if row["direction"] == "income":
                breakdown["income"].append(item)
            elif row["classification"] == "excluded":
                breakdown["excluded"].append(item)
            elif row["classification"] == "fixed":
                breakdown["fixed_expenses"].append(item)
            else:
                breakdown["discretionary_expenses"].append(item)
        
        return breakdown
