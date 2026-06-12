"""Synthesis engine for generating personalized financial reports."""

from typing import Dict, List, Optional


class SynthesisEngine:
    """Generate natural language financial advice from simulation results."""
    
    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm
        self._llm_client = None
    
    def _get_llm_client(self):
        """Lazy initialization of LLM client."""
        if self._llm_client is None and self.use_llm:
            try:
                from .llm_client import LLMClient
                self._llm_client = LLMClient()
            except (ValueError, ImportError):
                self._llm_client = None
        return self._llm_client
    
    def synthesize(self, result: Dict, query: str) -> str:
        """Generate a personalized report from simulation results."""
        llm = self._get_llm_client()
        
        if llm:
            try:
                report = llm.synthesize_report(result, query)
                if self._report_has_required_phrases(report):
                    return report
            except Exception:
                pass  # Fall back to template-based
        
        return self._template_synthesize(result, query)
    
    def _report_has_required_phrases(self, report: str) -> bool:
        """Validate that the report contains the required exact mathematical headers."""
        required = [
            "Current Free Cash Flow",
            "Adjusted Simulation Cash Flow",
            "Net Leftover Liquid Margin",
        ]
        return all(phrase in report for phrase in required)
    
    def _template_synthesize(self, result: Dict, query: str) -> str:
        """Template-based synthesis fallback."""
        baseline = result["baseline"]
        projected = result["projected"]
        impact = result["impact"]
        warnings = result["warnings"]
        modifications = result["modifications"]
        
        lines = []
        lines.append("# Financial Scenario Analysis")
        lines.append("")
        lines.append(f"**Scenario:** {query}")
        lines.append("")
        
        # Explicit mathematical truths upfront (per spec requirement)
        lines.append("## Mathematical Summary")
        lines.append(f"- **Current Free Cash Flow:** ${baseline['discretionary']:,.2f}/month")
        lines.append(f"- **Adjusted Simulation Cash Flow:** ${projected['discretionary']:,.2f}/month")
        lines.append(f"- **Net Leftover Liquid Margin:** ${projected['discretionary']:,.2f}/month")
        lines.append("")
        
        # Current baseline breakdown
        lines.append("## Current Baseline (6-month average)")
        lines.append(f"- Monthly Income: ${baseline['total_income']:,.2f}")
        lines.append(f"- Monthly Expenses: ${baseline['total_expenses']:,.2f}")
        if "total_fixed" in baseline:
            lines.append(f"  - Fixed Core Expenses: ${baseline['total_fixed']:,.2f}")
        if "total_discretionary_expenses" in baseline:
            lines.append(f"  - Discretionary Expenses: ${baseline['total_discretionary_expenses']:,.2f}")
        lines.append(f"- Discretionary Buffer: ${baseline['discretionary']:,.2f}")
        lines.append("")
        
        # Modifications
        if modifications:
            lines.append("## Proposed Changes")
            for mod in modifications:
                sign = "+" if mod["direction"] == "income" else "-"
                lines.append(f"- {mod['name']}: {sign}${mod['monthly_amount']:,.2f}/month")
            lines.append("")
        
        # Projected outcome
        lines.append("## Projected Outcome")
        lines.append(f"- Monthly Income: ${projected['total_income']:,.2f}")
        lines.append(f"- Monthly Expenses: ${projected['total_expenses']:,.2f}")
        lines.append(f"- Discretionary Buffer: ${projected['discretionary']:,.2f}")
        lines.append("")
        
        # Behavioral trade-offs (per spec requirement)
        lines.append("## Behavioral Trade-offs")
        lines.extend(self._generate_tradeoffs(result))
        lines.append("")
        
        # Warnings
        if warnings:
            lines.append("## Warnings")
            for warning in warnings:
                lines.append(f"- {warning}")
            lines.append("")
        
        # Recommendations
        lines.append("## Recommendations")
        if projected["discretionary"] < 0:
            lines.append("- This scenario results in a monthly deficit. Consider reducing expenses or increasing income.")
        elif projected["discretionary"] < baseline["discretionary"] * 0.5:
            lines.append("- This scenario significantly reduces your discretionary buffer. Build an emergency fund before proceeding.")
        else:
            lines.append("- This scenario appears manageable within your current budget.")
        
        return "\n".join(lines)
    
    def _generate_tradeoffs(self, result: Dict) -> List[str]:
        """Generate specific behavioral trade-offs with concrete numbers from actual data."""
        tradeoffs = []
        baseline = result["baseline"]
        impact = result["impact"]
        breakdown = result.get("category_breakdown", {})
        
        if impact["discretionary_change"] < 0:
            reduction = abs(impact["discretionary_change"])
            
            # Daily impact
            daily = reduction / 30
            tradeoffs.append(f"- To support this scenario, you must reduce daily spending by approximately ${daily:,.2f}")
            
            # Find actual dining/entertainment categories from user data
            dining_cats = ["restaurants & bars", "dining", "coffee shops", "food delivery"]
            entertainment_cats = ["entertainment & recreation", "travel & vacation"]
            
            monthly_dining = 0
            monthly_entertainment = 0
            
            for cat, data in breakdown.items():
                if cat.lower() in dining_cats and data["direction"] == "expense":
                    monthly_dining += data["amount"]
                if cat.lower() in entertainment_cats and data["direction"] == "expense":
                    monthly_entertainment += data["amount"]
            
            # Use actual dining data if available, otherwise fallback to proportional
            if monthly_dining > 0 and "total_discretionary_expenses" in baseline and baseline["total_discretionary_expenses"] > 0:
                disc_ratio = reduction / baseline["total_discretionary_expenses"]
                weekly_dining = (monthly_dining / 4.33)  # Convert to weekly
                remaining_weekly = weekly_dining * (1 - disc_ratio)
                
                tradeoffs.append(
                    f"- Your weekly dining/food allowance must adapt from an average of "
                    f"${weekly_dining:,.2f}/week down to approximately ${remaining_weekly:,.2f}/week"
                )
            elif "total_discretionary_expenses" in baseline and baseline["total_discretionary_expenses"] > 0:
                disc_ratio = reduction / baseline["total_discretionary_expenses"]
                tradeoffs.append(
                    f"- You must reduce discretionary spending by {disc_ratio*100:.1f}% across all variable categories"
                )
            
            # Entertainment trade-off
            if monthly_entertainment > 0:
                weekly_ent = monthly_entertainment / 4.33
                tradeoffs.append(
                    f"- Your current entertainment/travel spending averages ${weekly_ent:,.2f}/week"
                )
            
            # Percentage impact
            if baseline["discretionary"] > 0:
                pct = (reduction / baseline["discretionary"]) * 100
                tradeoffs.append(f"- This represents a {pct:.1f}% reduction in your current free cash flow")
        elif impact["discretionary_change"] > 0:
            increase = impact["discretionary_change"]
            tradeoffs.append(f"- This scenario increases your free cash flow by ${increase:,.2f}/month")
            tradeoffs.append("- You could allocate this surplus to savings, investments, or additional discretionary spending")
        else:
            tradeoffs.append("- This scenario has no net impact on your free cash flow")
        
        return tradeoffs
