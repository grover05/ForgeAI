import pytest
from src.tools.registry import ToolRegistry


def test_calculator_ast_evaluation():
    registry = ToolRegistry()
    assert registry.execute("calculator", expression="12.5 * 4") == "50.0"
    assert registry.execute("calculator", expression="(100 + 50) / 3") == "50.0"
    assert registry.execute("calculator", expression="500 - 120.25") == "379.75"


def test_csv_lookup_execution():
    registry = ToolRegistry()
    csv_data = "id,name,price\n101,Widget,25.00\n102,Gadget,45.50\n103,Sensor,99.00"
    result = registry.execute("csv_lookup", query_term="Gadget", csv_content=csv_data)
    assert "102,Gadget,45.50" in result
    assert "Widget" not in result


def test_current_date_execution():
    registry = ToolRegistry()
    res = registry.execute("current_date")
    assert "Current Date:" in res
    assert "ISO:" in res


def test_explainable_tool_selection():
    registry = ToolRegistry()

    # HR Policy agent: should NOT get weather or calculator or CSV
    hr_tools = registry.select_tools_for_agent(
        brief="Create an assistant for employees that answers HR policy questions and refuses legal advice.",
        requirements=["document_retrieval"],
        document_types=["txt"]
    )
    assert "calculator" not in hr_tools
    assert "weather_lookup" not in hr_tools
    assert "csv_lookup" not in hr_tools

    # Procurement agent: SHOULD select CSV lookup and calculator
    proc_tools = registry.select_tools_for_agent(
        brief="Create an assistant that helps procurement staff identify spare parts and calculate order totals.",
        requirements=["document_retrieval", "numerical_calculation", "tabular_csv_lookup"],
        document_types=["csv", "txt"]
    )
    assert "csv_lookup" in proc_tools
    assert "calculator" in proc_tools
    assert "weather_lookup" not in proc_tools
    assert "Tabular" in proc_tools["csv_lookup"]
    assert "calculation" in proc_tools["calculator"].lower()
