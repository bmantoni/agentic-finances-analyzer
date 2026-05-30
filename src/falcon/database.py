"""Database layer for storing and querying transaction data."""

import sqlite3
from pathlib import Path
from typing import Optional
import pandas as pd


class Database:
    """SQLite database for FALCON transaction storage and queries."""
    
    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            db_path = Path("data/falcon.db")
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
    
    def _init_schema(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    merchant TEXT,
                    direction TEXT NOT NULL,
                    year INTEGER,
                    month INTEGER,
                    year_month TEXT
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS baselines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT UNIQUE NOT NULL,
                    avg_monthly_amount REAL NOT NULL,
                    direction TEXT NOT NULL,
                    classification TEXT DEFAULT 'discretionary',
                    sample_months INTEGER NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scenarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    modifications TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.commit()
    
    def ingest_transactions(self, df: pd.DataFrame):
        """Ingest a DataFrame of transactions into the database."""
        columns = ["date", "amount", "category", "merchant", "direction", "year", "month", "year_month"]
        # Only keep columns that exist in both the DataFrame and the schema
        available_cols = [c for c in columns if c in df.columns]
        df_to_ingest = df[available_cols].copy()
        # Convert Period to string for SQLite compatibility
        if "year_month" in df_to_ingest.columns:
            df_to_ingest["year_month"] = df_to_ingest["year_month"].astype(str)
        with sqlite3.connect(self.db_path) as conn:
            df_to_ingest.to_sql("transactions", conn, if_exists="append", index=False)
            conn.commit()
    
    def get_transactions(self, months: Optional[int] = None) -> pd.DataFrame:
        """Retrieve transactions, optionally limited to recent N months."""
        query = "SELECT * FROM transactions ORDER BY date DESC"
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn)
            df["date"] = pd.to_datetime(df["date"])
            if months:
                cutoff = pd.Timestamp.now() - pd.DateOffset(months=months)
                df = df[df["date"] >= cutoff]
            return df
    
    def save_baseline(self, category: str, avg_amount: float, direction: str, sample_months: int, classification: str = 'discretionary'):
        """Save or update a category baseline."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO baselines (category, avg_monthly_amount, direction, classification, sample_months)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(category) DO UPDATE SET
                    avg_monthly_amount = excluded.avg_monthly_amount,
                    direction = excluded.direction,
                    classification = excluded.classification,
                    sample_months = excluded.sample_months,
                    updated_at = CURRENT_TIMESTAMP
            """, (category, avg_amount, direction, classification, sample_months))
            conn.commit()
    
    def get_baselines(self) -> pd.DataFrame:
        """Retrieve all category baselines."""
        with sqlite3.connect(self.db_path) as conn:
            return pd.read_sql_query("SELECT * FROM baselines", conn)
    
    def clear_transactions(self):
        """Clear all transactions (useful for re-ingestion)."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM transactions")
            conn.commit()
