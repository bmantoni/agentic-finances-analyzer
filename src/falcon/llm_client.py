"""LLM client abstraction for FALCON."""

import os
from typing import Dict, Optional, Any
from dotenv import load_dotenv

load_dotenv()


class LLMClient:
    """Abstract LLM client with zero-temperature routing."""
    
    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None):
        self.model = model or os.getenv("FALCON_LLM_MODEL", "gpt-4o")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.temperature = 0.0  # Strict zero-temperature per spec
        
        if not self.api_key:
            raise ValueError(
                "OpenAI API key not found. Set OPENAI_API_KEY environment variable "
                "or pass api_key parameter."
            )
        
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key)
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")
    
    def extract_variables(self, query: str, schema: Dict[str, Any]) -> Dict:
        """
        Extract structured variables from natural language query using LLM.
        Uses structured JSON output with temperature=0.0.
        """
        system_prompt = """You are a financial scenario extraction engine. 
Parse the user's query into structured variables for cash flow simulation.
Return ONLY valid JSON matching the requested schema."""
        
        user_prompt = f"""Parse this financial scenario query into structured variables:

Query: "{query}"

Extract:
1. A short scenario name
2. A list of cash flow modifications (each with name, category, monthly_amount, direction)
3. Any additional context

Rules:
- monthly_amount should always be a positive number (direction determines if it's income or expense)
- direction must be either "income" or "expense"
- is_new should be true for new categories, false for modifications to existing categories
- Be precise with amounts extracted from the query
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            import json
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            raise RuntimeError(f"LLM extraction failed: {e}")
    
    def synthesize_report(self, simulation_result: Dict, query: str) -> str:
        """
        Generate contextual financial advice from simulation results.
        Uses high-context synthesis with temperature=0.0.
        """
        system_prompt = """You are a personal financial advisor. Analyze the provided 
simulation results and generate clear, actionable advice. Be specific and use the 
actual numbers provided. Include behavioral trade-offs and concrete recommendations."""
        
        user_prompt = f"""Generate a financial scenario analysis report.

User Query: "{query}"

Simulation Results:
{self._format_results(simulation_result)}

Requirements:
1. State explicit mathematical truths upfront
2. Identify specific behavioral trade-offs with concrete numbers
3. Provide actionable recommendations
4. Flag any warnings clearly
5. Keep the tone professional but accessible
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=self.temperature
            )
            
            return response.choices[0].message.content
        except Exception as e:
            raise RuntimeError(f"LLM synthesis failed: {e}")
    
    def _format_results(self, result: Dict) -> str:
        """Format simulation results for LLM prompt."""
        lines = []
        
        baseline = result.get("baseline", {})
        lines.append(f"Current Free Cash Flow: ${baseline.get('discretionary', 0):,.2f}/month")
        lines.append(f"Current Income: ${baseline.get('total_income', 0):,.2f}/month")
        lines.append(f"Current Expenses: ${baseline.get('total_expenses', 0):,.2f}/month")
        
        projected = result.get("projected", {})
        lines.append(f"Projected Cash Flow: ${projected.get('discretionary', 0):,.2f}/month")
        lines.append(f"Projected Income: ${projected.get('total_income', 0):,.2f}/month")
        lines.append(f"Projected Expenses: ${projected.get('total_expenses', 0):,.2f}/month")
        
        impact = result.get("impact", {})
        lines.append(f"Income Changes: ${impact.get('income_change', 0):,.2f}")
        lines.append(f"Expense Changes: ${impact.get('expense_change', 0):,.2f}")
        lines.append(f"Net Impact: ${impact.get('discretionary_change', 0):,.2f}")
        
        warnings = result.get("warnings", [])
        if warnings:
            lines.append("Warnings:")
            for w in warnings:
                lines.append(f"  - {w}")
        
        mods = result.get("modifications", [])
        if mods:
            lines.append("Modifications:")
            for m in mods:
                sign = "+" if m["direction"] == "income" else "-"
                lines.append(f"  - {m['name']}: {sign}${m['monthly_amount']:,.2f}/month")
        
        return "\n".join(lines)
