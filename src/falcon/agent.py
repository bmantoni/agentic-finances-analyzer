"""LLM Agent with true tool-calling for FALCON."""

import json
from typing import Dict

from .llm_client import LLMClient
from .tools import get_historical_baseline, simulate_cash_flow_shock


class FalconAgent:
    """LLM agent that uses function calling to interact with financial tools."""
    
    def __init__(self, provider: str = None, model: str = None):
        self.llm = LLMClient(provider=provider, model=model)
        
        # Define tools in OpenAI function format
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_historical_baseline",
                    "description": "Retrieves historical baseline data: income, fixed expenses, discretionary expenses, free cash flow. Use when the user asks about current financial state, spending patterns, or wants to understand their baseline before making changes.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "months_back": {
                                "type": "integer",
                                "description": "Number of months to look back for baseline calculation. Default is 6. Use 3 for recent trends, 12 for annual view.",
                                "default": 6
                            }
                        },
                        "required": []
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "simulate_cash_flow_shock",
                    "description": "Simulates the impact of adding or modifying recurring expenses and income. Use for ALL 'what if' questions about future changes. Supports both adding new expenses (is_new=true) and replacing existing ones (is_new=false).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "new_recurring_expenses": {
                                "type": "array",
                                "description": "List of new or modified expenses. Each item needs: name (description), category (must match existing category for replacement), monthly_amount (positive number), is_new (true=add on top, false=replace existing)",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "category": {"type": "string"},
                                        "monthly_amount": {"type": "number"},
                                        "is_new": {"type": "boolean", "default": True}
                                    },
                                    "required": ["name", "category", "monthly_amount"]
                                }
                            },
                            "new_recurring_income": {
                                "type": "array",
                                "description": "List of new or modified income sources. Each item needs: name, category, monthly_amount (positive number), is_new (true=add on top, false=replace existing)",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "category": {"type": "string"},
                                        "monthly_amount": {"type": "number"},
                                        "is_new": {"type": "boolean", "default": True}
                                    },
                                    "required": ["name", "category", "monthly_amount"]
                                }
                            }
                        },
                        "required": []
                    }
                }
            }
        ]
    
    def run(self, query: str) -> str:
        """
        Run the agent on a user query.
        
        The agent will:
        1. Analyze the query and decide which tools to call
        2. Execute tool calls (possibly multiple rounds)
        3. Synthesize a final response
        """
        messages = [
            {
                "role": "system",
                "content": """You are FALCON, a personal AI financial advisor. You help users understand their finances and model "what-if" scenarios.

Key capabilities:
- get_historical_baseline: Shows current income, expenses, and free cash flow
- simulate_cash_flow_shock: Models the impact of adding/changing expenses or income

Important rules:
1. ALWAYS call get_historical_baseline FIRST when the user asks about their current financial situation
2. For "what if" questions, call simulate_cash_flow_shock with the proposed changes
3. When a user wants to REPLACE an existing expense (e.g., "reduce home improvement to $200"), set is_new=false and use the exact category name from the baseline
4. When a user wants to ADD a new expense (e.g., "get a second mortgage"), set is_new=true
5. You can make multiple tool calls in sequence to build up a scenario
6. After getting tool results, explain the numbers clearly and provide actionable advice

Example scenarios:
- "What if I reduced home improvement to $200 and got a $1500 second mortgage?" → Call simulate with home_improvement at $200 (is_new=false) AND second_mortgage at $1500 (is_new=true)
- "How much am I spending?" → Call get_historical_baseline
- "Can I afford a $3000 mortgage?" → Call baseline first, then simulate with mortgage expense
"""
            },
            {
                "role": "user",
                "content": query
            }
        ]
        
        # Round 1: Let LLM decide what tools to call
        response = self.llm.chat_completion(
            messages=messages,
            tools=self.tools,
            tool_choice="auto"
        )
        
        assistant_message = response.choices[0].message
        tool_calls = self.llm.get_tool_calls(response)
        
        messages.append({
            "role": "assistant",
            "content": self.llm.get_message_content(response),
            "tool_calls": tool_calls
        })
        
        # Execute any tool calls
        if tool_calls:
            for tool_call in tool_calls:
                result = self._execute_tool(tool_call)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result)
                })
            
            # Round 2: Let LLM synthesize response with tool results
            response = self.llm.chat_completion(messages=messages)
            
            return self.llm.get_message_content(response)
        
        return self.llm.get_message_content(response) or "I couldn't determine how to help with that query."
    
    def _execute_tool(self, tool_call: Dict) -> Dict:
        """Execute a tool call and return the result."""
        function_name = tool_call["function"]["name"]
        arguments = json.loads(tool_call["function"]["arguments"])
        
        try:
            if function_name == "get_historical_baseline":
                return get_historical_baseline.invoke(arguments)
            elif function_name == "simulate_cash_flow_shock":
                return simulate_cash_flow_shock.invoke(arguments)
            else:
                return {"error": f"Unknown function: {function_name}"}
        except Exception as e:
            return {"error": str(e)}
