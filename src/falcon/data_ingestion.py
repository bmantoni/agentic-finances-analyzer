"""Data ingestion module for Monarch Money CSV exports."""

import pandas as pd
from pathlib import Path
from typing import Optional


def load_transactions(csv_path: Path) -> pd.DataFrame:
    """Load and clean Monarch Money transaction export CSV."""
    df = pd.read_csv(csv_path)
    
    # Standardize column names
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
    
    # Required columns
    required = {"date", "amount", "category", "merchant"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    
    # Parse date
    df["date"] = pd.to_datetime(df["date"])
    
    # Clean amount (ensure negative for expenses, positive for income)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    
    # Drop rows with missing critical data
    df = df.dropna(subset=["date", "amount", "category"])
    
    # Add derived columns
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["year_month"] = df["date"].dt.to_period("M")
    
    # Determine direction
    df["direction"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")
    
    return df
