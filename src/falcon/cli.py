"""CLI interface for FALCON."""

import click
import json
from pathlib import Path
from .database import Database
from .data_ingestion import load_transactions
from .calculations import CalculationEngine
from .simulation import SimulationEngine, CashFlowModification
from .extraction import ExtractionEngine
from .synthesis import SynthesisEngine
from .state import ScenarioState
from .tools import set_database, get_historical_baseline, simulate_cash_flow_shock


def _get_state_path() -> Path:
    """Get path to scenario state file."""
    return Path("data/scenario_state.json")


def _load_state() -> ScenarioState:
    """Load scenario state from disk."""
    state_path = _get_state_path()
    if state_path.exists():
        data = json.loads(state_path.read_text())
        state = ScenarioState(name=data.get("name", "default"))
        for mod_data in data.get("modifications", []):
            state.add_modification(CashFlowModification(
                name=mod_data["name"],
                category=mod_data["category"],
                monthly_amount=mod_data["monthly_amount"],
                direction=mod_data["direction"],
                is_new=mod_data.get("is_new", True)
            ))
        state.history = data.get("history", [])
        return state
    return ScenarioState()


def _save_state(state: ScenarioState):
    """Save scenario state to disk."""
    state_path = _get_state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state.to_dict(), indent=2))


@click.group()
def cli():
    """FALCON: Personal AI Financial Forecasting Advisor"""
    pass


def _init_db(db_path: Path = None) -> Database:
    """Initialize database and wire tools."""
    db = Database(db_path)
    set_database(db)
    return db


@cli.command()
@click.argument("csv_path", type=click.Path(exists=True, path_type=Path))
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--append", "append_data", is_flag=True, help="Append to existing transactions instead of replacing")
def ingest(csv_path: Path, db_path: Path, append_data: bool):
    """Ingest Monarch Money CSV export."""
    db = _init_db(db_path)
    df = load_transactions(csv_path)
    
    if not append_data:
        db.clear_transactions()
        click.echo("Cleared existing transactions.")
    
    db.ingest_transactions(df)
    click.echo(f"Ingested {len(df)} transactions from {csv_path}")


@cli.command()
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--months", "months_back", type=int, default=6, help="Number of months to analyze")
@click.option("--json", "json_output", is_flag=True, help="Output as JSON")
def baseline(db_path: Path, months_back: int, json_output: bool):
    """Get historical baseline (income, expenses, free cash flow)."""
    db = _init_db(db_path)
    result = get_historical_baseline.invoke({"months_back": months_back})
    
    if json_output:
        click.echo(json.dumps(result, indent=2))
    else:
        click.echo(f"Historical Baseline ({months_back}-month average):")
        click.echo(f"  Monthly Income:        ${result['total_monthly_income']:,.2f}")
        click.echo(f"  Monthly Expenses:      ${result['total_monthly_expenses']:,.2f}")
        click.echo(f"    - Fixed:             ${result['fixed_expenses']:,.2f}")
        click.echo(f"    - Discretionary:     ${result['discretionary_expenses']:,.2f}")
        if result.get('excluded_expenses', 0) > 0:
            click.echo(f"    - Excluded:          ${result['excluded_expenses']:,.2f} (credit card payments, transfers)")
        click.echo(f"  Free Cash Flow:        ${result['free_cash_flow']:,.2f}")
        click.echo("")
        click.echo("Top Categories:")
        for cat_type in ["income", "fixed_expenses", "discretionary_expenses"]:
            items = result["breakdown"].get(cat_type, [])
            # Sort by amount descending and take top 3
            items = sorted(items, key=lambda x: x["avg_monthly_amount"], reverse=True)[:3]
            if items:
                click.echo(f"  {cat_type.replace('_', ' ').title()}:")
                for item in items:
                    click.echo(f"    - {item['category']}: ${item['avg_monthly_amount']:,.2f}")


@cli.command()
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--expense", "expenses", multiple=True, help="Expense as 'name,category,amount' or 'name,category,amount,replace' (can be used multiple times)")
@click.option("--income", "incomes", multiple=True, help="Income as 'name,category,amount' or 'name,category,amount,replace' (can be used multiple times)")
@click.option("--json", "json_output", is_flag=True, help="Output as JSON")
def simulate(db_path: Path, expenses: tuple, incomes: tuple, json_output: bool):
    """Simulate cash flow shock with explicit modifications.
    
    By default, modifications ADD to existing baselines.
    Use ',replace' suffix to replace an existing category instead.
    
    Examples:
      falcon simulate --expense "New Car,car_payment,500"           # Adds $500
      falcon simulate --expense "New Rent,rent,2000,replace"        # Replaces rent with $2000
      falcon simulate --income "Side Job,freelance,1000"            # Adds $1000 income
    """
    db = _init_db(db_path)
    
    # Parse expense modifications
    new_expenses = []
    for exp in expenses:
        parts = exp.split(",")
        if len(parts) >= 3:
            is_new = True
            if len(parts) >= 4 and parts[3].strip().lower() == "replace":
                is_new = False
            new_expenses.append({
                "name": parts[0],
                "category": parts[1],
                "monthly_amount": float(parts[2]),
                "is_new": is_new
            })
    
    # Parse income modifications
    new_incomes = []
    for inc in incomes:
        parts = inc.split(",")
        if len(parts) >= 3:
            is_new = True
            if len(parts) >= 4 and parts[3].strip().lower() == "replace":
                is_new = False
            new_incomes.append({
                "name": parts[0],
                "category": parts[1],
                "monthly_amount": float(parts[2]),
                "is_new": is_new
            })
    
    result = simulate_cash_flow_shock.invoke({
        "new_recurring_expenses": new_expenses,
        "new_recurring_income": new_incomes
    })
    
    if json_output:
        click.echo(json.dumps(result, indent=2))
    else:
        click.echo("Cash Flow Simulation Results:")
        click.echo(f"  Baseline FCF:           ${result['baseline_free_cash_flow']:,.2f}")
        click.echo(f"  Adjusted FCF:           ${result['adjusted_free_cash_flow']:,.2f}")
        click.echo(f"  Net Change:             ${result['net_change']:,.2f}")
        click.echo(f"  New Monthly Income:     ${result['new_monthly_income']:,.2f}")
        click.echo(f"  New Monthly Expenses:   ${result['new_monthly_expenses']:,.2f}")
        if result["warnings"]:
            click.echo("")
            click.echo("Warnings:")
            for w in result["warnings"]:
                click.echo(f"  ⚠️  {w}")
        if result["modifications_applied"]:
            click.echo("")
            click.echo("Modifications Applied:")
            for m in result["modifications_applied"]:
                sign = "+" if m["direction"] == "income" else "-"
                click.echo(f"  {sign}${m['monthly_amount']:,.2f}/month - {m['name']} ({m['category']})")


@cli.command()
@click.argument("query")
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--fresh", "fresh_start", is_flag=True, help="Start a fresh scenario, ignoring previous modifications")
@click.option("--local", "local_mode", is_flag=True, help="Use local-only mode (no LLM API calls). Financial data stays on your machine.")
def ask(query: str, db_path: Path, fresh_start: bool, local_mode: bool):
    """Ask a what-if financial scenario question (simplified pipeline)."""
    db = _init_db(db_path)
    
    # Privacy disclosure for LLM mode
    if not local_mode:
        click.echo("NOTE: LLM synthesis is enabled. Your financial scenario data will be sent to the configured LLM provider.")
        click.echo("Use --local to keep all data on your machine (deterministic template-based synthesis).")
        click.echo("")
    
    # Load or initialize scenario state
    if fresh_start:
        state = ScenarioState()
        click.echo("Starting fresh scenario...")
    else:
        state = _load_state()
    
    # Extract variables from query
    extractor = ExtractionEngine(use_llm=not local_mode)
    variables = extractor.extract(query)
    new_mods = extractor.to_simulation_mods(variables)
    
    if not new_mods:
        click.echo("Could not extract modifications from your query.")
        click.echo("Try describing specific amounts and categories (e.g., 'What if I had a $3000 mortgage?')")
        return
    
    # Add new modifications to state
    for mod in new_mods:
        state.add_modification(mod)
        click.echo(f"  Added: {mod.name} ({mod.category}: ${mod.monthly_amount:,.2f}/month, {mod.direction})")
    
    # Run simulation with all active modifications
    sim = SimulationEngine(db)
    result = sim.calculate_scenario(state.modifications)
    
    # Synthesize report
    synth = SynthesisEngine(use_llm=not local_mode)
    report = synth.synthesize(result, query)
    click.echo(report)
    
    # Save state for future iterations
    _save_state(state)
    click.echo(f"\nScenario state saved with {len(state.modifications)} active modification(s).")
    click.echo("Run 'falcon scenario' to view current scenario, or ask another question to iterate.")


@cli.command()
@click.argument("query")
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--local", "local_mode", is_flag=True, help="Use local-only mode (no LLM API calls)")
def agent(query: str, db_path: Path, local_mode: bool):
    """Use LLM agent with tool-calling to answer financial questions."""
    db = _init_db(db_path)
    
    if local_mode:
        click.echo("Agent mode requires LLM. Use 'falcon ask' for local-only processing.")
        return
    
    click.echo("NOTE: LLM agent is enabled. Your financial data will be sent to the configured LLM provider.")
    click.echo("")
    
    try:
        from .llm_client import LLMClient
        llm = LLMClient()
    except (ValueError, ImportError) as e:
        click.echo(f"Error: Could not initialize LLM client. {e}")
        click.echo("Set OPENAI_API_KEY environment variable or use --local mode.")
        return
    
    # Tool definitions for the LLM
    tools_description = """
You have access to the following tools:

1. get_historical_baseline(months_back: int)
   - Retrieves historical baseline data: income, fixed expenses, discretionary expenses, free cash flow
   - Use when you need to understand current financial state

2. simulate_cash_flow_shock(new_recurring_expenses: list, new_recurring_income: list)
   - Simulates the impact of adding/modifying recurring expenses and income
   - Use when the user asks "what if" questions about future changes
   - Each item in the lists should have: name, category, monthly_amount, is_new (optional)

Analyze the user's query and decide which tool(s) to call. You can call multiple tools in sequence.
After receiving tool results, synthesize a clear, actionable response with specific numbers.
"""
    
    # Step 1: LLM decides what to do and calls tools
    click.echo("🤖 Agent analyzing query...")
    click.echo("")
    
    messages = [
        {"role": "system", "content": f"You are FALCON, a personal AI financial advisor. {tools_description}"},
        {"role": "user", "content": query}
    ]
    
    # For now, use a simple heuristic: if query mentions baseline/current, call baseline; else simulate
    # In production, this would use function calling API
    needs_baseline = any(word in query.lower() for word in ["current", "baseline", "spending", "income", "how much", "what is my"])
    needs_simulation = any(word in query.lower() for word in ["what if", "how would", "impact", "buy", "purchase", "rent", "mortgage"])
    
    tool_results = []
    
    if needs_baseline or not needs_simulation:
        click.echo("📊 Calling: get_historical_baseline(months_back=6)")
        baseline_result = get_historical_baseline.invoke({"months_back": 6})
        tool_results.append({"tool": "get_historical_baseline", "result": baseline_result})
        click.echo(f"   ✓ Baseline FCF: ${baseline_result['free_cash_flow']:,.2f}")
        click.echo("")
    
    if needs_simulation:
        # Extract modifications from query
        extractor = ExtractionEngine(use_llm=True)
        variables = extractor.extract(query)
        mods = extractor.to_simulation_mods(variables)
        
        if mods:
            expenses = []
            incomes = []
            for mod in mods:
                item = {
                    "name": mod.name,
                    "category": mod.category,
                    "monthly_amount": mod.monthly_amount,
                    "is_new": mod.is_new
                }
                if mod.direction == "expense":
                    expenses.append(item)
                else:
                    incomes.append(item)
            
            click.echo(f"🔮 Calling: simulate_cash_flow_shock({len(expenses)} expenses, {len(incomes)} incomes)")
            sim_result = simulate_cash_flow_shock.invoke({
                "new_recurring_expenses": expenses,
                "new_recurring_income": incomes
            })
            tool_results.append({"tool": "simulate_cash_flow_shock", "result": sim_result})
            click.echo(f"   ✓ Adjusted FCF: ${sim_result['adjusted_free_cash_flow']:,.2f}")
            click.echo(f"   ✓ Net Change: ${sim_result['net_change']:,.2f}")
            if sim_result["warnings"]:
                for w in sim_result["warnings"]:
                    click.echo(f"   ⚠️  {w}")
            click.echo("")
    
    # Step 2: LLM synthesizes final response
    click.echo("📝 Synthesizing response...")
    click.echo("")
    
    synthesis_prompt = f"""Based on the following tool results, provide a clear financial analysis:

User Query: "{query}"

Tool Results:
{json.dumps(tool_results, indent=2)}

Provide:
1. A brief summary of current financial state (if baseline was retrieved)
2. The impact of proposed changes (if simulation was run)
3. Specific behavioral trade-offs with concrete numbers
4. Actionable recommendations
5. Any warnings or concerns

Be direct and use the actual dollar amounts from the tool results."""
    
    try:
        response = llm.client.chat.completions.create(
            model=llm.model,
            messages=[
                {"role": "system", "content": "You are FALCON, a direct and numbers-focused financial advisor."},
                {"role": "user", "content": synthesis_prompt}
            ],
            temperature=0.0
        )
        
        click.echo("=" * 60)
        click.echo(response.choices[0].message.content)
        click.echo("=" * 60)
        
    except Exception as e:
        click.echo(f"Error generating response: {e}")
        click.echo("Falling back to template synthesis...")
        
        # Fallback: use template synthesis if available
        if tool_results:
            from .synthesis import SynthesisEngine
            synth = SynthesisEngine(use_llm=False)
            last_result = tool_results[-1]["result"]
            report = synth.synthesize(last_result, query)
            click.echo(report)


@cli.command()
def scenario():
    """Show current scenario state and active modifications."""
    state = _load_state()
    
    click.echo(f"Current Scenario: {state.name}")
    click.echo(f"Active Modifications: {len(state.modifications)}")
    
    if state.modifications:
        for mod in state.modifications:
            sign = "+" if mod.direction == "income" else "-"
            click.echo(f"  - {mod.name}: {sign}${mod.monthly_amount:,.2f}/month ({mod.category})")
    else:
        click.echo("  No active modifications.")
    
    if state.history:
        click.echo(f"\nHistory ({len(state.history)} action(s)):")
        for entry in state.history[-5:]:
            action = entry.get("action", "unknown")
            if action == "add":
                mod = entry.get("modification", {})
                click.echo(f"  + Added {mod.get('name', 'unknown')}")
            elif action == "remove":
                click.echo(f"  - Removed {entry.get('category', 'unknown')}")


@cli.command()
@click.argument("category")
def remove(category: str):
    """Remove a modification from the current scenario by category."""
    state = _load_state()
    
    if not any(m.category == category for m in state.modifications):
        click.echo(f"No modification found for category: {category}")
        click.echo(f"Active categories: {[m.category for m in state.modifications]}")
        return
    
    state.remove_modification(category)
    _save_state(state)
    click.echo(f"Removed modification for category: {category}")
    click.echo(f"Remaining modifications: {len(state.modifications)}")


@cli.command()
@click.confirmation_option(prompt="Are you sure you want to clear the current scenario?")
def clear():
    """Clear all modifications from the current scenario."""
    state = ScenarioState()
    _save_state(state)
    click.echo("Scenario cleared.")


def main():
    cli()


if __name__ == "__main__":
    main()
