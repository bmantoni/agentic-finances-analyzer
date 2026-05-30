"""LLM extraction layer for intent parsing and variable extraction."""

import json
import re
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ScenarioVariables(BaseModel):
    """Structured variables extracted from a user query."""
    scenario_name: str = Field(description="Short name for the scenario")
    modifications: List[Dict] = Field(description="List of cash flow modifications")
    context: Optional[str] = Field(None, description="Additional context or constraints")


class ExtractionEngine:
    """Extract structured variables from natural language financial queries."""
    
    def __init__(self, model: Optional[str] = None, use_llm: bool = True):
        self.model = model
        self.use_llm = use_llm
        self._llm_client = None
    
    def _get_llm_client(self):
        """Lazy initialization of LLM client."""
        if self._llm_client is None and self.use_llm:
            try:
                from .llm_client import LLMClient
                self._llm_client = LLMClient(model=self.model)
            except (ValueError, ImportError):
                self._llm_client = None
        return self._llm_client
    
    def extract(self, query: str) -> ScenarioVariables:
        """
        Extract scenario variables from a natural language query.
        
        Attempts LLM extraction first (with temperature=0.0), 
        falls back to rule-based if LLM is unavailable.
        """
        llm = self._get_llm_client()
        
        if llm:
            try:
                return self._llm_extraction(query, llm)
            except Exception:
                pass  # Fall back to rule-based
        
        modifications = self._rule_based_extraction(query)
        
        return ScenarioVariables(
            scenario_name="User Scenario",
            modifications=modifications,
            context=query
        )
    
    def _llm_extraction(self, query: str, llm) -> ScenarioVariables:
        """Use LLM for structured extraction."""
        schema = {
            "scenario_name": "string",
            "modifications": [
                {
                    "name": "string",
                    "category": "string",
                    "monthly_amount": "number",
                    "direction": "string (income or expense)",
                    "is_new": "boolean"
                }
            ],
            "context": "string"
        }
        
        result = llm.extract_variables(query, schema)
        
        return ScenarioVariables(
            scenario_name=result.get("scenario_name", "User Scenario"),
            modifications=result.get("modifications", []),
            context=result.get("context", query)
        )
    
    def _rule_based_extraction(self, query: str) -> List[Dict]:
        """Simple rule-based extraction for development/testing."""
        modifications = []
        query_lower = query.lower()
        
        # Detect mortgage/rent payments
        if "mortgage" in query_lower or "rent" in query_lower:
            amounts = re.findall(r'\$?(\d[\d,]*(?:\.\d{2})?)', query)
            if amounts:
                amt = float(amounts[0].replace(",", ""))
                is_rent = "rent" in query_lower
                category = "rent" if is_rent else "mortgage"
                modifications.append({
                    "name": f"New {category.title()} Payment",
                    "category": category,
                    "monthly_amount": amt,
                    "direction": "expense",
                    "is_new": True
                })
        
        # Detect rental income
        if "rent out" in query_lower or "rental income" in query_lower:
            amounts = re.findall(r'\$?(\d[\d,]*(?:\.\d{2})?)', query)
            if amounts:
                amt = float(amounts[-1].replace(",", ""))
                modifications.append({
                    "name": "Rental Income",
                    "category": "rental_income",
                    "monthly_amount": amt,
                    "direction": "income",
                    "is_new": True
                })
        
        return modifications
    
    def to_simulation_mods(self, variables: ScenarioVariables) -> List:
        """Convert extracted variables to simulation modifications."""
        from .simulation import CashFlowModification
        
        mods = []
        for mod in variables.modifications:
            mods.append(CashFlowModification(
                name=mod["name"],
                category=mod["category"],
                monthly_amount=mod["monthly_amount"],
                direction=mod["direction"],
                is_new=mod.get("is_new", True)
            ))
        return mods
