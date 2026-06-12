# System Architecture

## Diagram
                      +---------------------------------------+
                      |               User Query              |
                      +---------------------------------------+
                                          |
                                          v
                      +---------------------------------------+
                      |         LLM Reasoning Agent           |
                      |   - Extraction & Intent Parsing       |
                      +---------------------------------------+
                                     /         \
                  Triggers Tool Call/           \Returns Clean Datasets
                                   v             v
+---------------------------------------+     +---------------------------------------+
|        Deterministic Data Layer       |     |         Synthesis Engine              |
| - SQLite/DuckDB Storage               |     | - Merges Tool Data + User Query       |
| - Programmatic Cash Flow Simulators   |     | - High-Context Qualitative Advice     |
+---------------------------------------+     +---------------------------------------+
                                                         |
                                                         v
                                              +-----------------------+
                                              |  Personalized Report  |
                                              +-----------------------+

## Step-by-Step Pipeline Execution
Extraction Step: The user provides an abstract prompt (e.g., "How does buying a house with a $3k mortgage impact me?"). The LLM parses natural text into structured variables using JSON schema parameters.

Retrieval Step: The agent invokes local Python functions to calculate historical averages (e.g., rolling 3-6 month category totals for rent, dining, shopping, utilities) from the database.

Simulation Step: The programmatic backend calculates the mathematical net delta (e.g., New Costs minus Old Costs plus New Revenue streams) and applies this shock matrix directly to the baseline discretionary budget.

Synthesis Step: The calculated outputs are passed back into the context window, allowing the LLM to deliver context-aware behavioral insights.

## Technical Stack & Dependencies
Core Language: Python 3.10+

Data Layer: SQLite for fast local query executions over Monarch CSV files. (DuckDB may be added later but is not currently implemented.)

Data Processing Framework: Pandas for cleaning and aggregation.

LLM Orchestration Framework: A custom multi-turn tool-calling loop in `src/falcon/agent.py`. The deterministic Python tools (`get_historical_baseline`, `simulate_cash_flow_shock`) are decorated with `langchain-core`'s `@tool` decorator for consistent schema generation, but workflow orchestration (state management, tool dispatch, and synthesis) is implemented directly in Python rather than via LangGraph or LlamaIndex.

Underlying Model Infrastructure: High-reasoning model optimized for complex tool-calling sequences (e.g., Claude 3.5 Sonnet or GPT-4o).