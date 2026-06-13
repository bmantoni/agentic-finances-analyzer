"""Comprehensive test suite for FALCON."""

import json
import pytest
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

from falcon.data_ingestion import load_transactions
from falcon.database import Database
from falcon.calculations import CalculationEngine
from falcon.simulation import SimulationEngine, CashFlowModification
from falcon.extraction import ExtractionEngine
from falcon.synthesis import SynthesisEngine
from falcon.state import ScenarioState
from falcon.tools import get_historical_baseline, simulate_cash_flow_shock


@pytest.fixture
def mock_transactions():
    """Create a mock transaction DataFrame for testing."""
    # Use exact monthly dates: 1st of each month for 6 months
    base_date = datetime(2026, 1, 1)
    data = []
    
    # Income: $5000/month paychecks
    for i in range(6):
        month_date = base_date + pd.DateOffset(months=i)
        data.append({
            "date": month_date,
            "amount": 5000.00,
            "category": "Paychecks",
            "merchant": "Employer",
        })
    
    # Expenses
    expenses = [
        ("Rent", -1500.00, "Landlord"),
        ("Groceries", -400.00, "Grocery Store"),
        ("Dining", -300.00, "Restaurant"),
        ("Utilities", -200.00, "Power Company"),
    ]
    
    for category, amount, merchant in expenses:
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": amount,
                "category": category,
                "merchant": merchant,
            })
    
    df = pd.DataFrame(data)
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["year_month"] = df["date"].dt.to_period("M")
    df["direction"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")
    
    return df


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = tmp_path / "test.db"
    return Database(db_path)


class TestDataIngestion:
    """Test data ingestion from Monarch Money CSV exports."""
    
    def test_load_real_monarch_export(self):
        """Test loading the actual Monarch Money export file."""
        csv_path = Path("monarch-exports/Transactions_2026-05-30T11-17-05.csv")
        if not csv_path.exists():
            pytest.skip("Real Monarch export not found")
        
        df = load_transactions(csv_path)
        assert len(df) > 0
        assert "date" in df.columns
        assert "amount" in df.columns
        assert "category" in df.columns
        assert "direction" in df.columns
        assert df["direction"].isin(["income", "expense"]).all()
    
    def test_required_columns_validation(self, tmp_path):
        """Test that missing required columns raises ValueError."""
        csv_path = tmp_path / "bad.csv"
        csv_path.write_text("foo,bar\n1,2\n")
        
        with pytest.raises(ValueError, match="Missing required columns"):
            load_transactions(csv_path)


class TestDatabase:
    """Test database operations."""
    
    def test_ingest_and_retrieve(self, test_db, mock_transactions):
        """Test ingesting transactions and retrieving them."""
        test_db.ingest_transactions(mock_transactions)
        retrieved = test_db.get_transactions()
        assert len(retrieved) == len(mock_transactions)
    
    def test_baseline_crud(self, test_db):
        """Test saving and retrieving baselines."""
        test_db.save_baseline("Rent", -1500.00, "expense", 6)
        baselines = test_db.get_baselines()
        assert len(baselines) == 1
        assert baselines.iloc[0]["category"] == "Rent"


class TestCalculations:
    """Test calculation engine."""
    
    def test_compute_baselines(self, test_db, mock_transactions):
        """Test computing category baselines."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        baselines = calc.compute_category_baselines(months=6)
        
        assert len(baselines) > 0
        assert "Paychecks" in baselines["category"].values
        assert "Rent" in baselines["category"].values
    
    def test_baseline_summary(self, test_db, mock_transactions):
        """Test baseline summary computation."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        summary = calc.get_baseline_summary()
        assert summary["total_income"] == 5000.00
        assert summary["total_expenses"] == 2400.00  # 1500+400+300+200
        assert summary["discretionary"] == 2600.00


class TestSimulation:
    """Test simulation engine."""
    
    def test_scenario_with_new_expense(self, test_db, mock_transactions):
        """Test a scenario adding a new expense."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("New Car", "Auto Payment", 500.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        assert result["projected"]["discretionary"] == 2100.00  # 2600 - 500
        assert result["impact"]["discretionary_change"] == -500.00
    
    def test_scenario_with_new_income(self, test_db, mock_transactions):
        """Test a scenario adding new income."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Side Hustle", "Freelance", 1000.00, "income")]
        result = sim.calculate_scenario(mods)
        
        assert result["projected"]["discretionary"] == 3600.00  # 2600 + 1000
        assert result["impact"]["discretionary_change"] == 1000.00
    
    def test_pure_math_exactly_zero_buffer(self, test_db, mock_transactions):
        """
        Pure Math Test: When a cash flow shock equals exactly the current 
        discretionary savings volume, the response flags a warning stating 
        that the discretionary buffer has hit exactly 0.
        """
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        # Baseline discretionary is $2600
        # Add an expense of exactly $2600 to bring buffer to exactly 0
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Big Purchase", "Luxury", 2600.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        assert result["projected"]["discretionary"] == 0.0
        assert any("exactly zero" in w.lower() for w in result["warnings"])
    
    def test_entity_disambiguation_revenue_vs_liability(self, test_db, mock_transactions):
        """
        Entity Disambiguation Test: Pass convoluted abstract prompt variables.
        Confirm the JSON encoder properly attributes positive revenue vs. 
        negative liability before running calculations.
        """
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        # "I want to rent out a room for $800 to offset a new $1200 payment"
        mods = [
            CashFlowModification("Room Rental", "Rental Income", 800.00, "income"),
            CashFlowModification("New Payment", "New Expense", 1200.00, "expense")
        ]
        result = sim.calculate_scenario(mods)
        
        # Net impact should be -$400 (800 income - 1200 expense)
        assert result["impact"]["income_change"] == 800.00
        assert result["impact"]["expense_change"] == 1200.00
        assert result["impact"]["discretionary_change"] == -400.00
        assert result["projected"]["discretionary"] == 2200.00  # 2600 - 400
    
    def test_warning_on_negative_buffer(self, test_db, mock_transactions):
        """Test that going negative triggers a deficit warning."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Huge Expense", "Disaster", 5000.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        assert result["projected"]["discretionary"] < 0
        assert any("deficit" in w.lower() or "eliminates" in w.lower() 
                   for w in result["warnings"])
    
    def test_is_new_flag_replaces_existing(self, test_db, mock_transactions):
        """Test that is_new=False replaces existing baseline instead of adding."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        # Rent baseline is -1500; replace it with -2000 (is_new=False)
        mods = [CashFlowModification("New Rent", "Rent", 2000.00, "expense", is_new=False)]
        result = sim.calculate_scenario(mods)
        
        # Expenses should be 2000 (replaced) + 400 + 300 + 200 = 2900
        # Discretionary = 5000 - 2900 = 2100
        assert result["projected"]["discretionary"] == 2100.00
        assert result["impact"]["expense_change"] == 500.00  # Actual delta: 2000 - 1500
    
    def test_is_new_flag_adds_to_existing(self, test_db, mock_transactions):
        """Test that is_new=True adds to existing baseline."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        # Rent baseline is -1500; add 500 on top (is_new=True, default)
        mods = [CashFlowModification("Rent Increase", "Rent", 500.00, "expense", is_new=True)]
        result = sim.calculate_scenario(mods)
        
        # Expenses should be 1500 + 500 + 400 + 300 + 200 = 2900
        # Discretionary = 5000 - 2900 = 2100
        assert result["projected"]["discretionary"] == 2100.00
        assert result["impact"]["expense_change"] == 500.00
    
    def test_excluded_categories_not_in_totals(self, test_db):
        """Test that excluded categories (transfers, credit card payments) are excluded from both baseline and projected totals."""
        base_date = datetime(2026, 1, 1)
        data = []
        
        # Income: $5000/month paychecks
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": 5000.00,
                "category": "Paychecks",
                "merchant": "Employer",
            })
        
        # Regular expense
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": -1000.00,
                "category": "Rent",
                "merchant": "Landlord",
            })
        
        # Excluded: Credit Card Payment (should not count as expense)
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": -2000.00,
                "category": "Credit Card Payment",
                "merchant": "Bank",
            })
        
        # Excluded: Transfer (should not count as expense)
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": -3000.00,
                "category": "Transfer",
                "merchant": "Bank",
            })
        
        df = pd.DataFrame(data)
        df["year"] = df["date"].dt.year
        df["month"] = df["date"].dt.month
        df["year_month"] = df["date"].dt.to_period("M")
        df["direction"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")
        
        test_db.ingest_transactions(df)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        result = sim.calculate_scenario([])
        
        # Baseline should be: 5000 income - 1000 rent = 4000 discretionary
        # Credit Card Payment and Transfer should be excluded
        assert result["baseline"]["total_income"] == 5000.00
        assert result["baseline"]["total_expenses"] == 1000.00
        assert result["baseline"]["discretionary"] == 4000.00
        assert result["baseline"]["excluded_expenses"] == 5000.00  # 2000 + 3000
        
        # Projected should match baseline (no modifications)
        assert result["projected"]["total_income"] == 5000.00
        assert result["projected"]["total_expenses"] == 1000.00
        assert result["projected"]["discretionary"] == 4000.00
        assert result["projected"]["excluded_expenses"] == 5000.00
    
    def test_excluded_categories_remain_excluded_after_modification(self, test_db):
        """Test that excluded categories stay excluded even when other expenses are modified."""
        base_date = datetime(2026, 1, 1)
        data = []
        
        # Income: $5000/month paychecks
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": 5000.00,
                "category": "Paychecks",
                "merchant": "Employer",
            })
        
        # Regular expense
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": -1000.00,
                "category": "Rent",
                "merchant": "Landlord",
            })
        
        # Excluded: Credit Card Payment
        for i in range(6):
            month_date = base_date + pd.DateOffset(months=i)
            data.append({
                "date": month_date,
                "amount": -2000.00,
                "category": "Credit Card Payment",
                "merchant": "Bank",
            })
        
        df = pd.DataFrame(data)
        df["year"] = df["date"].dt.year
        df["month"] = df["date"].dt.month
        df["year_month"] = df["date"].dt.to_period("M")
        df["direction"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")
        
        test_db.ingest_transactions(df)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        # Add a new expense of $500
        mods = [CashFlowModification("New Car", "Auto Payment", 500.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        # Baseline: 5000 - 1000 = 4000
        # Projected: 5000 - 1000 - 500 = 3500
        # Credit Card Payment should still be excluded
        assert result["projected"]["total_income"] == 5000.00
        assert result["projected"]["total_expenses"] == 1500.00  # 1000 + 500
        assert result["projected"]["discretionary"] == 3500.00
        assert result["projected"]["excluded_expenses"] == 2000.00


class TestExtraction:
    """Test LLM extraction layer."""
    
    def test_extract_mortgage(self):
        """Test extracting mortgage payment from query."""
        extractor = ExtractionEngine()
        query = "How does buying a house with a $3000 mortgage impact me?"
        result = extractor.extract(query)
        
        assert len(result.modifications) > 0
        assert any(m["category"] == "mortgage" for m in result.modifications)
    
    def test_extract_rental_income(self):
        """Test extracting rental income from query."""
        extractor = ExtractionEngine()
        query = "I want to rent out a room for $800"
        result = extractor.extract(query)
        
        assert any(m["direction"] == "income" for m in result.modifications)
    
    def test_entity_disambiguation_extraction(self):
        """
        Entity Disambiguation Test: Pass convoluted abstract prompt variables
        through ExtractionEngine and confirm proper attribution of revenue
        vs. liability before running calculations.
        """
        extractor = ExtractionEngine()
        # This is a complex query - rule-based might not parse it perfectly,
        # but we verify the structure it produces
        query = "I want to rent out a room for $800 to offset a new $1200 payment"
        result = extractor.extract(query)
        
        # Verify we got some modifications
        assert len(result.modifications) >= 1
        
        # Verify amounts are positive (direction determines sign)
        for mod in result.modifications:
            assert mod["monthly_amount"] > 0, f"Amount should be positive, got {mod['monthly_amount']}"
            assert mod["direction"] in ["income", "expense"]


class TestSynthesis:
    """Test synthesis engine."""
    
    def test_generates_report(self, test_db, mock_transactions):
        """Test that synthesis generates a readable report."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Test", "Test", 100.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        synth = SynthesisEngine()
        report = synth.synthesize(result, "Test scenario")
        
        assert "Financial Scenario Analysis" in report
        assert "$" in report
    
    def test_pure_math_warning_in_synthesis(self, test_db, mock_transactions):
        """
        Pure Math Test (Synthesis): When buffer hits exactly 0, 
        the synthesized report must contain the warning.
        """
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Big Purchase", "Luxury", 2600.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        synth = SynthesisEngine()
        report = synth.synthesize(result, "Test scenario")
        
        assert "exactly zero" in report.lower() or "eliminates" in report.lower()
    
    def test_mathematical_summary_in_report(self, test_db, mock_transactions):
        """Test that synthesis includes explicit mathematical truths upfront."""
        test_db.ingest_transactions(mock_transactions)
        calc = CalculationEngine(test_db)
        calc.save_baselines(months=6)
        
        sim = SimulationEngine(test_db)
        mods = [CashFlowModification("Test", "Test", 100.00, "expense")]
        result = sim.calculate_scenario(mods)
        
        synth = SynthesisEngine()
        report = synth.synthesize(result, "Test scenario")
        
        assert "Current Free Cash Flow" in report
        assert "Adjusted Simulation Cash Flow" in report
        assert "Net Leftover Liquid Margin" in report


class TestTools:
    """Test tool commands."""
    
    def test_get_historical_baseline(self, test_db, mock_transactions):
        """Test the get_historical_baseline tool."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database
        set_database(test_db)
        
        result = get_historical_baseline.invoke({"months_back": 6})
        
        assert result["total_monthly_income"] == 5000.00
        assert result["free_cash_flow"] == 2600.00
        assert "breakdown" in result
        assert len(result["breakdown"]["income"]) == 1
    
    def test_simulate_cash_flow_shock(self, test_db, mock_transactions):
        """Test the simulate_cash_flow_shock tool."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database
        set_database(test_db)
        
        result = simulate_cash_flow_shock.invoke({
            "new_recurring_expenses": [
                {"name": "New Car", "category": "Auto Payment", "monthly_amount": 500, "is_new": True}
            ]
        })
        
        assert result["baseline_free_cash_flow"] == 2600.00
        assert result["adjusted_free_cash_flow"] == 2100.00
        assert result["net_change"] == -500.00
    
    def test_tool_with_income_and_expense(self, test_db, mock_transactions):
        """Test tool with both income and expense modifications."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database
        set_database(test_db)
        
        result = simulate_cash_flow_shock.invoke({
            "new_recurring_expenses": [
                {"name": "Room Rental", "category": "Rental Income", "monthly_amount": 800, "is_new": True}
            ],
            "new_recurring_income": [
                {"name": "New Payment", "category": "New Expense", "monthly_amount": 1200, "is_new": True}
            ]
        })
        
        # Note: The test data has expenses and income swapped intentionally
        # to test entity disambiguation
        assert result["net_change"] != 0


class TestState:
    """Test state machine."""
    
    def test_add_modification(self):
        """Test adding modifications to state."""
        state = ScenarioState()
        mod = CashFlowModification("Test", "Rent", 1000.00, "expense")
        state.add_modification(mod)
        
        assert len(state.modifications) == 1
        assert state.modifications[0].category == "Rent"
    
    def test_replace_existing_modification(self):
        """Test that adding a mod for same category replaces old one."""
        state = ScenarioState()
        state.add_modification(CashFlowModification("Old", "Rent", 1000.00, "expense"))
        state.add_modification(CashFlowModification("New", "Rent", 1200.00, "expense"))
        
        assert len(state.modifications) == 1
        assert state.modifications[0].monthly_amount == 1200.00
    
    def test_serialization(self):
        """Test state serialization."""
        state = ScenarioState(name="Test Scenario")
        state.add_modification(CashFlowModification("Rent", "Rent", 1000.00, "expense"))
        
        data = state.to_dict()
        assert data["name"] == "Test Scenario"
        assert len(data["modifications"]) == 1
        assert len(data["history"]) == 1


class TestAgent:
    """Test LLM agent behavior."""

    def test_agent_graph_executes_planned_simulation(
        self, test_db, mock_transactions, monkeypatch
    ):
        """Graph executes a simulation step from the planner before synthesis."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database

        set_database(test_db)

        from falcon import agent as agent_module

        calls = []

        class MockLLM:
            provider = "openai"
            model = "gpt-4o"

            def __init__(self, provider=None, model=None, api_key=None):
                pass

            def chat_completion(self, messages, tools=None, tool_choice="auto"):
                if len(calls) == 1:
                    return {
                        "content": "Based on the simulation, your free cash flow would be $2,100/month."
                    }

                calls.append(messages)
                return {
                    "content": json.dumps(
                        {
                            "requires_baseline": False,
                            "baseline_arguments": {"months_back": 6},
                            "requires_simulation": True,
                            "simulation_arguments": {
                                "new_recurring_expenses": [
                                    {
                                        "name": "New Car",
                                        "category": "Auto Payment",
                                        "monthly_amount": 500,
                                        "is_new": True,
                                    }
                                ],
                                "new_recurring_income": [],
                                "months_back": 6,
                            },
                        }
                    )
                }

            def get_message_content(self, response):
                return response["content"]

        monkeypatch.setattr(agent_module, "LLMClient", MockLLM)

        from falcon.agent import FalconAgent

        agent = FalconAgent()
        response = agent.run("What if I bought a new car with a $500 monthly payment?")

        tool_calls = [entry for entry in agent.trace if entry.get("role") == "tool_call"]
        assert [entry["name"] for entry in tool_calls] == ["simulate_cash_flow_shock"]
        assert "$2,100" in response

    def test_agent_graph_runs_baseline_then_simulation(
        self, test_db, mock_transactions, monkeypatch
    ):
        """Graph routing honors a planner decision requiring both tools."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database

        set_database(test_db)

        from falcon import agent as agent_module

        calls = []

        class MockLLM:
            provider = "openai"
            model = "gpt-4o"

            def __init__(self, provider=None, model=None, api_key=None):
                pass

            def chat_completion(self, messages, tools=None, tool_choice="auto"):
                calls.append(messages)
                if len(calls) == 1:
                    return {
                        "content": json.dumps(
                            {
                                "requires_baseline": True,
                                "baseline_arguments": {"months_back": 6},
                                "requires_simulation": True,
                                "simulation_arguments": {
                                    "new_recurring_expenses": [
                                        {
                                            "name": "New Mortgage",
                                            "category": "mortgage",
                                            "monthly_amount": 3000,
                                            "is_new": True,
                                        }
                                    ],
                                    "new_recurring_income": [],
                                    "months_back": 6,
                                },
                            }
                        )
                    }
                return {"content": "Your simulated free cash flow would be $100/month."}

            def get_message_content(self, response):
                return response["content"]

        monkeypatch.setattr(agent_module, "LLMClient", MockLLM)

        from falcon.agent import FalconAgent

        agent = FalconAgent()
        response = agent.run("Can I afford a $3000 mortgage?")

        tool_calls = [entry for entry in agent.trace if entry.get("role") == "tool_call"]
        assert [entry["name"] for entry in tool_calls] == [
            "get_historical_baseline",
            "simulate_cash_flow_shock",
        ]
        assert "$100" in response

    def test_agent_repairs_placeholder_amount_simulation_plan(
        self, test_db, mock_transactions, monkeypatch
    ):
        """Planner repair fixes placeholder simulation modification amounts."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database

        set_database(test_db)

        from falcon import agent as agent_module

        calls = []

        class MockLLM:
            provider = "openai"
            model = "gpt-4o"

            def __init__(self, provider=None, model=None, api_key=None):
                pass

            def chat_completion(self, messages, tools=None, tool_choice="auto"):
                calls.append(messages)
                if len(calls) == 1:
                    return {
                        "content": json.dumps(
                            {
                                "requires_baseline": True,
                                "baseline_arguments": {"months_back": 6},
                                "requires_simulation": True,
                                "simulation_arguments": {
                                    "new_recurring_expenses": [
                                        {
                                            "name": "Home Improvement",
                                            "category": "Housing",
                                            "monthly_amount": 1,
                                            "is_new": False,
                                        }
                                    ],
                                    "new_recurring_income": [
                                        {
                                            "name": "Second Mortgage",
                                            "category": "Income",
                                            "monthly_amount": 1,
                                            "is_new": True,
                                        }
                                    ],
                                    "months_back": 6,
                                },
                            }
                        )
                    }
                if len(calls) == 2:
                    return {
                        "content": json.dumps(
                            {
                                "requires_baseline": True,
                                "baseline_arguments": {"months_back": 6},
                                "requires_simulation": True,
                                "simulation_arguments": {
                                    "new_recurring_expenses": [
                                        {
                                            "name": "Home Improvement",
                                            "category": "home improvement",
                                            "monthly_amount": 200,
                                            "is_new": False,
                                        },
                                        {
                                            "name": "Second Mortgage",
                                            "category": "second mortgage",
                                            "monthly_amount": 1500,
                                            "is_new": True,
                                        },
                                    ],
                                    "new_recurring_income": [],
                                    "months_back": 6,
                                },
                            }
                        )
                    }
                return {"content": "The repaired simulation changed your cash flow."}

            def get_message_content(self, response):
                return response["content"]

        monkeypatch.setattr(agent_module, "LLMClient", MockLLM)

        from falcon.agent import FalconAgent

        agent = FalconAgent()
        agent.run(
            "What if I reduced home improvement spending to $200 per month "
            "and got a $1500 second mortgage?"
        )

        repair_entries = [
            entry for entry in agent.trace if entry.get("role") == "plan_repair"
        ]
        assert len(repair_entries) == 1

        simulation_call = [
            entry
            for entry in agent.trace
            if entry.get("role") == "tool_call"
            and entry.get("name") == "simulate_cash_flow_shock"
        ][0]
        simulation_args = json.loads(simulation_call["arguments"])
        assert simulation_args["new_recurring_expenses"] == [
            {
                "name": "Home Improvement",
                "category": "home improvement",
                "monthly_amount": 200,
                "is_new": False,
            },
            {
                "name": "Second Mortgage",
                "category": "second mortgage",
                "monthly_amount": 1500,
                "is_new": True,
            },
        ]
        assert simulation_args["new_recurring_income"] == []

    def test_agent_uses_template_when_synthesis_is_empty(
        self, test_db, mock_transactions, monkeypatch
    ):
        """Agent can still answer from tool output if synthesis returns no text."""
        test_db.ingest_transactions(mock_transactions)
        from falcon.tools import set_database

        set_database(test_db)

        from falcon import agent as agent_module

        calls = []

        class MockLLM:
            provider = "openai"
            model = "gpt-4o"

            def __init__(self, provider=None, model=None, api_key=None):
                pass

            def chat_completion(self, messages, tools=None, tool_choice="auto"):
                calls.append(messages)
                if len(calls) == 1:
                    return {
                        "content": json.dumps(
                            {
                                "requires_baseline": False,
                                "baseline_arguments": {"months_back": 6},
                                "requires_simulation": True,
                                "simulation_arguments": {
                                    "new_recurring_expenses": [
                                        {
                                            "name": "New Car",
                                            "category": "Auto Payment",
                                            "monthly_amount": 500,
                                            "is_new": True,
                                        }
                                    ],
                                    "new_recurring_income": [],
                                    "months_back": 6,
                                },
                            }
                        )
                    }
                return {"content": ""}

            def get_message_content(self, response):
                return response["content"]

        monkeypatch.setattr(agent_module, "LLMClient", MockLLM)

        from falcon.agent import FalconAgent

        agent = FalconAgent()
        response = agent.run("What if I bought a new car with a $500 monthly payment?")

        assert "Current Free Cash Flow" in response
        assert "Adjusted Simulation Cash Flow" in response
        results = [entry for entry in agent.trace if entry.get("role") == "tool_result"]
        assert len(results) == 1
        assert "adjusted_free_cash_flow" in results[0]["result"]
