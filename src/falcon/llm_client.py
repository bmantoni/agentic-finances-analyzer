"""Multi-provider LLM client for FALCON."""

import json
import os
from typing import Dict, Optional, Any
from dotenv import load_dotenv

load_dotenv()


class LLMClient:
    """Multi-provider LLM client supporting OpenAI, Kimi (Moonshot), and others."""
    
    SUPPORTED_PROVIDERS = ["openai", "kimi", "anthropic"]
    
    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None, api_key: Optional[str] = None):
        self.provider = (provider or os.getenv("FALCON_LLM_PROVIDER", "openai")).lower().strip()
        self.temperature = 0.0  # Strict zero-temperature per spec
        
        if self.provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {self.provider}. Use: {', '.join(self.SUPPORTED_PROVIDERS)}")
        
        if self.provider == "openai":
            self._init_openai(model, api_key)
        elif self.provider == "kimi":
            self._init_kimi(model, api_key)
        elif self.provider == "anthropic":
            self._init_anthropic(model, api_key)
    
    def _init_openai(self, model: Optional[str], api_key: Optional[str]):
        """Initialize OpenAI client."""
        self.model = model or os.getenv("FALCON_LLM_MODEL", "gpt-4o")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        
        if not self.api_key:
            raise ValueError("OpenAI API key not found. Set OPENAI_API_KEY environment variable.")
        
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key)
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")
    
    def _init_kimi(self, model: Optional[str], api_key: Optional[str]):
        """Initialize Kimi (Moonshot AI) client."""
        self.model = model or os.getenv("FALCON_LLM_MODEL", "moonshot-v1-8k")
        self.api_key = api_key or os.getenv("KIMI_API_KEY") or os.getenv("MOONSHOT_API_KEY")
        
        if not self.api_key:
            raise ValueError(
                "Kimi API key not found. Set KIMI_API_KEY or MOONSHOT_API_KEY environment variable."
            )
        
        # Kimi uses OpenAI-compatible API
        try:
            from openai import OpenAI
            self.client = OpenAI(
                api_key=self.api_key,
                base_url="https://api.moonshot.cn/v1"
            )
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")
    
    def _init_anthropic(self, model: Optional[str], api_key: Optional[str]):
        """Initialize Anthropic client."""
        self.model = model or os.getenv("FALCON_LLM_MODEL", "claude-3-5-sonnet-20241022")
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        
        if not self.api_key:
            raise ValueError("Anthropic API key not found. Set ANTHROPIC_API_KEY environment variable.")
        
        try:
            import anthropic
            self.client = anthropic.Anthropic(api_key=self.api_key)
        except ImportError:
            raise ImportError("anthropic package not installed. Run: pip install anthropic")
    
    def chat_completion(self, messages: list, tools: list = None, tool_choice: str = None) -> Any:
        """Create a chat completion, handling provider differences."""
        if self.provider == "anthropic":
            return self._anthropic_chat(messages, tools, tool_choice)
        else:
            # OpenAI and Kimi use the same API
            return self._openai_chat(messages, tools, tool_choice)
    
    def _openai_chat(self, messages: list, tools: list, tool_choice: str):
        """OpenAI-compatible chat completion (works for OpenAI and Kimi)."""
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice or "auto"
        
        return self.client.chat.completions.create(**kwargs)
    
    def _anthropic_chat(self, messages: list, tools: list, tool_choice: str):
        """Anthropic chat completion."""
        # Convert OpenAI format to Anthropic format
        system_msg = ""
        anthropic_messages = []
        
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                anthropic_messages.append(msg)
        
        kwargs = {
            "model": self.model,
            "messages": anthropic_messages,
            "temperature": self.temperature,
            "max_tokens": 4096
        }
        if system_msg:
            kwargs["system"] = system_msg
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = (
                tool_choice
                if isinstance(tool_choice, dict)
                else {"type": tool_choice or "auto"}
            )
        
        return self.client.messages.create(**kwargs)
    
    def get_message_content(self, response) -> str:
        """Extract content from response, handling provider differences."""
        if self.provider == "anthropic":
            if response.content and len(response.content) > 0:
                return response.content[0].text
            return ""
        else:
            return response.choices[0].message.content or ""
    
    def get_tool_calls(self, response) -> list:
        """Extract tool calls from response, handling provider differences."""
        if self.provider == "anthropic":
            tool_calls = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_calls.append({
                        "id": block.id,
                        "function": {
                            "name": block.name,
                            "arguments": json.dumps(block.input)
                        }
                    })
            return tool_calls
        else:
            message = response.choices[0].message
            if hasattr(message, 'tool_calls') and message.tool_calls:
                return [tc.model_dump() for tc in message.tool_calls]
            return []
    
    def extract_variables(self, query: str, schema: Dict[str, Any]) -> Dict:
        """Extract structured variables from natural language query."""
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
            response = self.chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            content = self.get_message_content(response)
            return json.loads(content)
        except Exception as e:
            raise RuntimeError(f"LLM extraction failed: {e}")
    
    def synthesize_report(self, simulation_result: Dict, query: str) -> str:
        """Generate contextual financial advice."""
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
            response = self.chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            return self.get_message_content(response)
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
