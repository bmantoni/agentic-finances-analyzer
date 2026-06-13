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
@click.option("--months", "months", type=int, default=6, help="Number of months for baseline calculation (default: 6)")
@click.option("--json", "json_output", is_flag=True, help="Output as JSON")
def simulate(db_path: Path, expenses: tuple, incomes: tuple, months: int, json_output: bool):
    """Simulate cash flow shock with explicit modifications.
    
    By default, modifications ADD to existing baselines.
    Use ',replace' suffix to replace an existing category instead.
    
    Examples:
      falcon simulate --expense "New Car,car_payment,500"           # Adds $500
      falcon simulate --expense "New Rent,rent,2000,replace"        # Replaces rent with $2000
      falcon simulate --income "Side Job,freelance,1000"            # Adds $1000 income
      falcon simulate --months 12 --expense "New Car,car,500"       # Uses 12-month baseline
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
    
    # Save modifications to scenario state
    state = _load_state()
    for exp in new_expenses:
        state.add_modification(CashFlowModification(
            name=exp["name"],
            category=exp["category"],
            monthly_amount=exp["monthly_amount"],
            direction="expense",
            is_new=exp["is_new"]
        ))
    for inc in new_incomes:
        state.add_modification(CashFlowModification(
            name=inc["name"],
            category=inc["category"],
            monthly_amount=inc["monthly_amount"],
            direction="income",
            is_new=inc["is_new"]
        ))
    _save_state(state)
    
    result = simulate_cash_flow_shock.invoke({
        "new_recurring_expenses": new_expenses,
        "new_recurring_income": new_incomes,
        "months_back": months
    })
    
    if json_output:
        click.echo(json.dumps(result, indent=2))
    else:
        click.echo(f"Cash Flow Simulation Results ({months}-month baseline):")
        click.echo("")
        click.echo("  Baseline:")
        click.echo(f"    Monthly Income:       ${result['baseline_monthly_income']:,.2f}")
        click.echo(f"    Monthly Expenses:     ${result['baseline_monthly_expenses']:,.2f}")
        click.echo(f"    Free Cash Flow:       ${result['baseline_free_cash_flow']:,.2f}")
        click.echo("")
        click.echo("  Projected:")
        click.echo(f"    Monthly Income:       ${result['projected_monthly_income']:,.2f}")
        click.echo(f"    Monthly Expenses:     ${result['projected_monthly_expenses']:,.2f}")
        click.echo(f"    Free Cash Flow:       ${result['adjusted_free_cash_flow']:,.2f}")
        click.echo("")
        click.echo("  Impact:")
        income_change = result.get("income_changes", 0)
        expense_change = result.get("expense_changes", 0)
        if income_change != 0:
            click.echo(f"    Income Change:        ${income_change:+,.2f}")
        if expense_change != 0:
            click.echo(f"    Expense Change:       ${expense_change:+,.2f}")
        click.echo(f"    Net FCF Change:       ${result['net_change']:+,.2f}")
        if result["warnings"]:
            click.echo("")
            click.echo("  Warnings:")
            for w in result["warnings"]:
                click.echo(f"    ⚠️  {w}")
        if result["modifications_applied"]:
            click.echo("")
            click.echo("  Modifications Applied:")
            for m in result["modifications_applied"]:
                sign = "+" if m["direction"] == "income" else "-"
                click.echo(f"    {sign}${m['monthly_amount']:,.2f}/month - {m['name']} ({m['category']})")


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
@click.option("--verbose", "-v", "verbose", is_flag=True, help="Show the tool calls and raw results used by the agent")
def agent(query: str, db_path: Path, local_mode: bool, verbose: bool):
    """Use LLM agent with true tool-calling to answer financial questions.
    
    The agent can chain multiple tool calls and handle complex scenarios like:
    - "What if I reduced home improvement to $200 and got a second mortgage?"
    - "How much am I spending and can I afford a $3000 mortgage?"
    """
    db = _init_db(db_path)
    
    if local_mode:
        click.echo("Agent mode requires LLM. Use 'falcon ask' for local-only processing.")
        return
    
    click.echo("NOTE: LLM agent is enabled. Your financial data will be sent to the configured LLM provider.")
    click.echo("")
    
    try:
        from .agent import FalconAgent
        falcon_agent = FalconAgent()
    except (ValueError, ImportError) as e:
        click.echo(f"Error: Could not initialize LLM agent. {e}")
        click.echo("Set OPENAI_API_KEY environment variable or use --local mode.")
        return
    
    click.echo("🤖 Agent analyzing query...")
    click.echo("")
    
    try:
        response = falcon_agent.run(query)
        if verbose:
            click.echo("-" * 60)
            click.echo("AGENT TRACE (tool calls made)")
            click.echo("-" * 60)
            for entry in falcon_agent.trace:
                role = entry.get("role", "unknown")
                if role == "plan":
                    click.echo("Execution plan:")
                    click.echo(json.dumps(entry["plan"], indent=2, default=str))
                elif role == "tool_call":
                    click.echo(f"Tool called: {entry['name']}")
                    click.echo(f"Arguments: {entry['arguments']}")
                elif role == "tool_result":
                    click.echo(f"Result from {entry['name']}:")
                    click.echo(json.dumps(entry["result"], indent=2, default=str))
                elif role == "final_response":
                    click.echo("Final response synthesized from tool results.")
                click.echo("")
            click.echo("-" * 60)
        click.echo("=" * 60)
        click.echo(response)
        click.echo("=" * 60)
    except Exception as e:
        click.echo(f"Error: {e}")
        click.echo("Falling back to template synthesis...")
        
        # Fallback: get baseline and show simple output
        try:
            result = get_historical_baseline.invoke({"months_back": 6})
            click.echo(f"Current Free Cash Flow: ${result['free_cash_flow']:,.2f}/month")
        except:
            pass


@cli.command()
@click.option("--db", "db_path", type=click.Path(path_type=Path), default=None)
@click.option("--months", "months", type=int, default=6, help="Number of months for baseline calculation (default: 6)")
def scenario(db_path: Path, months: int):
    """Show current scenario state with projected financial picture and category breakdowns."""
    state = _load_state()
    
    db = _init_db(db_path)
    
    click.echo(f"Current Scenario: {state.name}")
    click.echo(f"Active Modifications: {len(state.modifications)}")
    
    if state.modifications:
        for mod in state.modifications:
            sign = "+" if mod.direction == "income" else "-"
            click.echo(f"  - {mod.name}: {sign}${mod.monthly_amount:,.2f}/month ({mod.category})")
    else:
        click.echo("  No active modifications.")
    
    # Run simulation to show projected financial picture
    if state.modifications:
        click.echo("")
        sim = SimulationEngine(db)
        result = sim.calculate_scenario(state.modifications, baseline_months=months)
        
        click.echo(f"Projected Financial Picture ({months}-month baseline):")
        click.echo(f"  Monthly Income:        ${result['projected']['total_income']:,.2f}")
        click.echo(f"  Monthly Expenses:      ${result['projected']['total_expenses']:,.2f}")
        click.echo(f"    - Fixed:             ${result['projected'].get('total_fixed', 0):,.2f}")
        click.echo(f"    - Discretionary:     ${result['projected'].get('total_discretionary_expenses', 0):,.2f}")
        click.echo(f"    - Excluded:          ${result['projected'].get('excluded_expenses', 0):,.2f} (credit card payments, transfers)")
        click.echo(f"  Free Cash Flow:        ${result['projected']['discretionary']:,.2f}")
        
        if result['impact']['discretionary_change'] != 0:
            change_sign = "+" if result['impact']['discretionary_change'] > 0 else ""
            click.echo(f"  vs Baseline:           {change_sign}${result['impact']['discretionary_change']:,.2f}")
        
        # Show projected category breakdowns
        breakdown = result.get('category_breakdown', {})
        if breakdown:
            click.echo("")
            click.echo("Top Categories (with modifications applied):")
            
            income_cats = [(k, v) for k, v in breakdown.items() if v['direction'] == 'income']
            fixed_cats = [(k, v) for k, v in breakdown.items() if v['direction'] == 'expense' and v['classification'] == 'fixed']
            disc_cats = [(k, v) for k, v in breakdown.items() if v['direction'] == 'expense' and v['classification'] not in ('fixed', 'excluded')]
            
            if income_cats:
                income_cats = sorted(income_cats, key=lambda x: x[1]['amount'], reverse=True)[:3]
                click.echo("  Income:")
                for cat, data in income_cats:
                    click.echo(f"    - {cat}: ${data['amount']:,.2f}")
            
            if fixed_cats:
                fixed_cats = sorted(fixed_cats, key=lambda x: x[1]['amount'], reverse=True)[:3]
                click.echo("  Fixed Expenses:")
                for cat, data in fixed_cats:
                    click.echo(f"    - {cat}: ${data['amount']:,.2f}")
            
            if disc_cats:
                disc_cats = sorted(disc_cats, key=lambda x: x[1]['amount'], reverse=True)[:3]
                click.echo("  Discretionary Expenses:")
                for cat, data in disc_cats:
                    click.echo(f"    - {cat}: ${data['amount']:,.2f}")
    
    if state.history:
        click.echo("")
        click.echo(f"History ({len(state.history)} action(s)):")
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
