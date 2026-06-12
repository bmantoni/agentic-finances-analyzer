"""LLM Agent with true tool-calling for FALCON."""

import json
from typing import Dict

from .llm_client import LLMClient
from .tools import get_historical_baseline, simulate_cash_flow_shock


class FalconAgent:
    """LLM agent that uses function calling to interact with financial tools."""
    
    def __init__(self, provider: str = None, model: str = None):
        self.llm = LLMClient(provider=provider, model=model)
        self.trace: list = []
        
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
        Run the agent on a user query using a multi-turn tool-calling loop.
        
        The agent will:
        1. Analyze the query and decide which tools to call
        2. Execute tool calls and feed results back to the LLM
        3. Repeat until the LLM provides a final response without requesting tools
        4. Synthesize and return the final response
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
2. For "what if" questions, you MUST call simulate_cash_flow_shock with the proposed changes BEFORE giving your final answer
3. When a user wants to REPLACE an existing expense (e.g., "reduce home improvement to $200"), set is_new=false and use the user's category wording. The engine will match it case-insensitively.
4. When a user wants to ADD a new expense (e.g., "get a second mortgage"), set is_new=true
5. You can make multiple tool calls in sequence to build up a scenario
6. After you have called the necessary tools, explain the numbers clearly and provide actionable advice
7. DO NOT ask the user for clarification. Use the values and categories they already provided in their question.
8. If a user provides specific amounts and categories, immediately call simulate_cash_flow_shock rather than asking follow-up questions.
9. Do NOT give the final answer until you have called simulate_cash_flow_shock and received its results.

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
        
        max_iterations = 5
        for iteration in range(max_iterations):
            response = self.llm.chat_completion(
                messages=messages,
                tools=self.tools,
                tool_choice="auto"
            )
            
            tool_calls = self.llm.get_tool_calls(response)
            content = self.llm.get_message_content(response) or ""
            
            if not tool_calls:
                # If this is the very first turn and the model didn't call a tool,
                # force it to call one instead of giving a clarification-seeking answer.
                if iteration == 0:
                    messages.append({
                        "role": "assistant",
                        "content": content,
                    })
                    messages.append({
                        "role": "user",
                        "content": (
                            "You must use one of the available tools to answer the user's question. "
                            "Do not ask for clarification. Use the amounts and categories already provided "
                            "in the original question. Call the appropriate tool now."
                        )
                    })
                    
                    forced_choice = "required" if self.llm.provider in ("openai", "kimi") else "any"
                    response = self.llm.chat_completion(
                        messages=messages,
                        tools=self.tools,
                        tool_choice=forced_choice
                    )
                    tool_calls = self.llm.get_tool_calls(response)
                    content = self.llm.get_message_content(response) or ""
                    
                    if not tool_calls:
                        return self._direct_simulation_fallback(query)
                else:
                    # LLM has seen tool results and is giving a final answer.
                    self.trace.append({"role": "final_response", "content": content})
                    return content or "I couldn't determine how to help with that query."
            
            messages.append({
                "role": "assistant",
                "content": content,
                "tool_calls": tool_calls
            })
            
            # Execute tool calls
            for tool_call in tool_calls:
                self.trace.append({"role": "tool_call", "name": tool_call["function"]["name"], "arguments": tool_call["function"]["arguments"]})
                result = self._execute_tool(tool_call)
                self.trace.append({"role": "tool_result", "name": tool_call["function"]["name"], "result": result})
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result)
                })
        
        # If we exhausted iterations, do a final synthesis with whatever we have.
        final_response = self.llm.chat_completion(messages=messages)
        content = self.llm.get_message_content(final_response) or ""
        self.trace.append({"role": "final_response", "content": content})
        return content or "I couldn't determine how to help with that query."
    
    def _direct_simulation_fallback(self, query: str) -> str:
        """Fallback that uses the extraction engine to drive simulation directly."""
        from .extraction import ExtractionEngine
        from .simulation import SimulationEngine
        from .tools import _db_instance
        from .synthesis import SynthesisEngine
        
        extractor = ExtractionEngine(use_llm=True, model=self.llm.model if self.llm else None)
        variables = extractor.extract(query)
        mods = extractor.to_simulation_mods(variables)
        
        if not mods:
            return "I couldn't extract any specific changes from your question. Try describing amounts and categories (e.g., 'What if I had a $3000 mortgage?')"
        
        if _db_instance is None:
            return "I couldn't access your financial database to run the simulation."
        
        sim = SimulationEngine(_db_instance)
        result = sim.calculate_scenario(mods)
        
        # Synthesize with the same template engine used elsewhere for consistency.
        synth = SynthesisEngine(use_llm=False)
        return synth.synthesize(result, query)
    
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
