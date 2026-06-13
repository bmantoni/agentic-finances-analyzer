"""LangGraph-backed LLM agent for FALCON."""

import json
import re
from typing import Any, Dict, Literal, Optional, TypedDict

from .llm_client import LLMClient
from .tools import get_historical_baseline, simulate_cash_flow_shock


class AgentState(TypedDict, total=False):
    """State passed between LangGraph nodes."""

    query: str
    plan: dict
    baseline_result: dict
    simulation_result: dict
    final_response: str


class FalconAgent:
    """LLM agent that plans once, then executes the planned graph deterministically."""

    def __init__(self, provider: str = None, model: str = None):
        self.llm = LLMClient(provider=provider, model=model)
        self.trace: list = []
        self.planner_tools = [self._planner_tool_schema()]
        self.graph = self._build_graph()

    def run(self, query: str) -> str:
        """Run the agent through plan, deterministic tool execution, and synthesis."""
        result = self.graph.invoke({"query": query})
        return result.get("final_response") or "I couldn't determine how to help with that query."

    def _build_graph(self):
        """Build the LangGraph workflow."""
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError as exc:
            raise ImportError(
                "langgraph is required for FalconAgent. Install the project dependencies "
                "again so the langgraph package from pyproject.toml is available."
            ) from exc

        workflow = StateGraph(AgentState)
        workflow.add_node("plan", self._plan)
        workflow.add_node("baseline", self._execute_baseline)
        workflow.add_node("simulation", self._execute_simulation)
        workflow.add_node("synthesize", self._synthesize)

        workflow.add_edge(START, "plan")
        workflow.add_conditional_edges(
            "plan",
            self._route_after_plan,
            {
                "baseline": "baseline",
                "simulation": "simulation",
                "synthesize": "synthesize",
            },
        )
        workflow.add_conditional_edges(
            "baseline",
            self._route_after_baseline,
            {
                "simulation": "simulation",
                "synthesize": "synthesize",
            },
        )
        workflow.add_edge("simulation", "synthesize")
        workflow.add_edge("synthesize", END)

        return workflow.compile()

    def _plan(self, state: AgentState) -> AgentState:
        """Ask the model for a structured execution plan, not a final answer."""
        query = state["query"]
        response = self.llm.chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": """You are FALCON's planning engine.
Return ONLY valid JSON. Do not answer the user.

Choose which deterministic tools must run before synthesis:
- get_historical_baseline retrieves current income, expenses, and free cash flow.
- simulate_cash_flow_shock models hypothetical changes to expenses or income.

Rules:
1. If the user asks about current finances, spending, income, expenses, or free cash flow, set requires_baseline=true.
2. If the user asks a hypothetical, scenario, affordability, "what if", add/remove/change/reduce/replace, or future purchase question, set requires_simulation=true.
3. For simulations, extract the proposed recurring expense and income changes into simulation_arguments.
4. Use is_new=false only when the user is replacing or reducing an existing category. Use is_new=true for new obligations or new income.
5. Use positive monthly_amount values copied from the user's query. Never use 0 unless the user explicitly says the amount is zero.
6. A mortgage, second mortgage, loan payment, rent payment, car payment, or other debt payment is an expense unless the user explicitly says they will receive that payment as income.
7. For replacement/reduction requests, keep the user's category wording so the simulator can match the existing category.

Return JSON with this shape:
{
  "requires_baseline": true,
  "baseline_arguments": {"months_back": 6},
  "requires_simulation": true,
  "simulation_arguments": {
    "new_recurring_expenses": [],
    "new_recurring_income": [],
    "months_back": 6
  }
}

Examples:
- Query: "What if I reduced home improvement spending to $200 per month and got a $1500 second mortgage?"
  Plan: {
    "requires_baseline": true,
    "baseline_arguments": {"months_back": 6},
    "requires_simulation": true,
    "simulation_arguments": {
      "new_recurring_expenses": [
        {"name": "Home Improvement", "category": "home improvement", "monthly_amount": 200, "is_new": false},
        {"name": "Second Mortgage", "category": "second mortgage", "monthly_amount": 1500, "is_new": true}
      ],
      "new_recurring_income": [],
      "months_back": 6
    }
  }
- Query: "What if I rented out a room for $800?"
  Plan: {
    "requires_baseline": false,
    "baseline_arguments": {"months_back": 6},
    "requires_simulation": true,
    "simulation_arguments": {
      "new_recurring_expenses": [],
      "new_recurring_income": [
        {"name": "Room Rental Income", "category": "rental income", "monthly_amount": 800, "is_new": true}
      ],
      "months_back": 6
    }
  }
""",
                },
                {"role": "user", "content": query},
            ],
            tools=self.planner_tools,
            tool_choice=self._required_tool_choice("create_execution_plan"),
        )
        plan = self._extract_plan(response)
        plan = self._repair_plan_if_invalid(query, plan)
        self.trace.append({"role": "plan", "plan": plan})
        return {"plan": plan}

    def _route_after_plan(
        self, state: AgentState
    ) -> Literal["baseline", "simulation", "synthesize"]:
        plan = state.get("plan", {})
        if plan.get("requires_baseline"):
            return "baseline"
        if plan.get("requires_simulation"):
            return "simulation"
        return "synthesize"

    def _route_after_baseline(self, state: AgentState) -> Literal["simulation", "synthesize"]:
        if state.get("plan", {}).get("requires_simulation"):
            return "simulation"
        return "synthesize"

    def _execute_baseline(self, state: AgentState) -> AgentState:
        args = state.get("plan", {}).get("baseline_arguments") or {"months_back": 6}
        result = self._execute_tool("get_historical_baseline", args)
        return {"baseline_result": result}

    def _execute_simulation(self, state: AgentState) -> AgentState:
        args = state.get("plan", {}).get("simulation_arguments") or {}
        result = self._execute_tool("simulate_cash_flow_shock", args)
        return {"simulation_result": result}

    def _synthesize(self, state: AgentState) -> AgentState:
        response = self.llm.chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": """You are FALCON, a personal AI financial advisor.
Answer the user using only the provided tool results. Be concise, specific, and numerical.
If simulation results are present, state Current Free Cash Flow, Adjusted Simulation Cash Flow,
and Net Leftover Liquid Margin upfront.""",
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "query": state["query"],
                            "plan": state.get("plan", {}),
                            "baseline_result": state.get("baseline_result"),
                            "simulation_result": state.get("simulation_result"),
                        }
                    ),
                },
            ]
        )
        content = self.llm.get_message_content(response) or ""
        if not content:
            content = self._template_response(state)
        self.trace.append({"role": "final_response", "content": content})
        return {"final_response": content}

    def _parse_plan(self, content: str) -> dict:
        """Parse planner JSON, tolerating fenced JSON responses."""
        content = content.strip()
        if content.startswith("```"):
            content = content.strip("`")
            if content.startswith("json"):
                content = content[4:].strip()

        try:
            plan = json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise RuntimeError(f"Planner did not return JSON: {content}")
            plan = json.loads(content[start : end + 1])

        plan.setdefault("requires_baseline", False)
        plan.setdefault("baseline_arguments", {"months_back": 6})
        plan.setdefault("requires_simulation", False)
        plan.setdefault(
            "simulation_arguments",
            {
                "new_recurring_expenses": [],
                "new_recurring_income": [],
                "months_back": 6,
            },
        )
        return plan

    def _repair_plan_if_invalid(self, query: str, plan: dict) -> dict:
        """Use the planner model to repair structurally invalid plans."""
        errors = self._plan_validation_errors(plan, query)
        if not errors:
            return plan

        self.trace.append({"role": "plan_repair", "errors": errors, "invalid_plan": plan})
        response = self.llm.chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": """You repair FALCON execution plans.
Return ONLY corrected valid JSON. Do not answer the user.

Fix the plan so it faithfully extracts the amounts and cash-flow directions from the
original query. All simulation monthly_amount values must be positive non-zero
numbers copied from the original query unless the user explicitly said zero.
Do not use placeholder values such as 0 or 1. Debt payments and mortgages are
expenses unless the user explicitly describes receiving them as income.""",
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "query": query,
                            "invalid_plan": plan,
                            "validation_errors": errors,
                            "query_amounts": sorted(self._extract_query_amounts(query)),
                        }
                    ),
                },
            ],
            tools=self.planner_tools,
            tool_choice=self._required_tool_choice("create_execution_plan"),
        )
        repaired = self._extract_plan(response)
        repaired_errors = self._plan_validation_errors(repaired, query)
        if repaired_errors:
            raise RuntimeError(f"Planner returned an invalid plan: {repaired_errors}")
        return repaired

    def _extract_plan(self, response) -> dict:
        """Extract planner output from a required tool call, with JSON fallback."""
        tool_calls = (
            self.llm.get_tool_calls(response) if hasattr(self.llm, "get_tool_calls") else []
        )
        if tool_calls:
            return self._parse_plan(tool_calls[0]["function"]["arguments"])
        return self._parse_plan(self.llm.get_message_content(response) or "")

    def _required_tool_choice(self, tool_name: str):
        """Build provider-compatible required tool selection."""
        if self.llm.provider in ("openai", "kimi"):
            return {"type": "function", "function": {"name": tool_name}}
        if self.llm.provider == "anthropic":
            return {"type": "tool", "name": tool_name}
        return "required"

    def _planner_tool_schema(self) -> dict:
        """Schema for the model-only planning function."""
        modification_schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "category": {
                    "type": "string",
                    "description": "Use the user's category wording for replacement requests.",
                },
                "monthly_amount": {
                    "type": "number",
                    "description": (
                        "Positive monthly amount copied exactly from the user's query. "
                        "Do not use placeholder or minimum values such as 0 or 1."
                    ),
                },
                "is_new": {
                    "type": "boolean",
                    "description": "false for replacing/reducing an existing category; true for new cash-flow items.",
                },
            },
            "required": ["name", "category", "monthly_amount", "is_new"],
        }

        return {
            "type": "function",
            "function": {
                "name": "create_execution_plan",
                "description": "Create the deterministic FALCON execution plan.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "requires_baseline": {"type": "boolean"},
                        "baseline_arguments": {
                            "type": "object",
                            "properties": {
                                "months_back": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "default": 6,
                                }
                            },
                            "required": ["months_back"],
                        },
                        "requires_simulation": {"type": "boolean"},
                        "simulation_arguments": {
                            "type": "object",
                            "properties": {
                                "new_recurring_expenses": {
                                    "type": "array",
                                    "items": modification_schema,
                                },
                                "new_recurring_income": {
                                    "type": "array",
                                    "items": modification_schema,
                                },
                                "months_back": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "default": 6,
                                },
                            },
                            "required": [
                                "new_recurring_expenses",
                                "new_recurring_income",
                                "months_back",
                            ],
                        },
                    },
                    "required": [
                        "requires_baseline",
                        "baseline_arguments",
                        "requires_simulation",
                        "simulation_arguments",
                    ],
                },
            },
        }

    def _plan_validation_errors(self, plan: dict, query: str = "") -> list[str]:
        """Validate plan structure without inferring user intent from text."""
        errors = []
        if not plan.get("requires_simulation"):
            return errors

        query_amounts = self._extract_query_amounts(query)
        simulation_args = plan.get("simulation_arguments") or {}
        expenses = simulation_args.get("new_recurring_expenses") or []
        income = simulation_args.get("new_recurring_income") or []
        modifications = expenses + income

        if not modifications:
            errors.append("requires_simulation is true but no modifications were provided")

        for index, modification in enumerate(modifications):
            amount = modification.get("monthly_amount")
            try:
                numeric_amount = float(amount)
            except (TypeError, ValueError):
                errors.append(f"modification {index} monthly_amount is not numeric")
                continue
            if numeric_amount <= 0:
                errors.append(f"modification {index} monthly_amount must be positive")
            elif query_amounts and numeric_amount not in query_amounts:
                errors.append(
                    f"modification {index} monthly_amount {numeric_amount:g} "
                    f"does not match any amount in the query: {sorted(query_amounts)}"
                )

        return errors

    def _extract_query_amounts(self, query: str) -> set[float]:
        """Extract explicit numeric amounts from the user query for plan validation."""
        amounts = set()
        for match in re.finditer(r"\$?\b(\d[\d,]*(?:\.\d+)?)\b", query):
            amounts.add(float(match.group(1).replace(",", "")))
        return amounts

    def _execute_tool(self, function_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict:
        """Execute a tool by name and record trace entries."""
        arguments = arguments or {}
        self.trace.append(
            {
                "role": "tool_call",
                "name": function_name,
                "arguments": json.dumps(arguments),
            }
        )

        try:
            if function_name == "get_historical_baseline":
                result = get_historical_baseline.invoke(arguments)
            elif function_name == "simulate_cash_flow_shock":
                result = simulate_cash_flow_shock.invoke(arguments)
            else:
                result = {"error": f"Unknown function: {function_name}"}
        except Exception as e:
            result = {"error": str(e)}

        self.trace.append({"role": "tool_result", "name": function_name, "result": result})
        return result

    def _template_response(self, state: AgentState) -> str:
        """Last-resort non-LLM response from available tool results."""
        simulation = state.get("simulation_result")
        if simulation:
            return (
                "Current Free Cash Flow: "
                f"${simulation.get('baseline_free_cash_flow', 0):,.2f}/month\n"
                "Adjusted Simulation Cash Flow: "
                f"${simulation.get('adjusted_free_cash_flow', 0):,.2f}/month\n"
                "Net Leftover Liquid Margin: "
                f"${simulation.get('net_leftover_liquid_margin', 0):,.2f}/month"
            )

        baseline = state.get("baseline_result")
        if baseline:
            return (
                f"Monthly income: ${baseline.get('total_monthly_income', 0):,.2f}. "
                f"Monthly expenses: ${baseline.get('total_monthly_expenses', 0):,.2f}. "
                f"Free cash flow: ${baseline.get('free_cash_flow', 0):,.2f}."
            )

        return "I couldn't determine how to help with that query."
