import ast
import datetime
import operator as op
from typing import Any, Callable, Dict, List, Optional
import requests


# Safe arithmetic evaluator using AST
_ALLOWED_OPERATORS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv,
    ast.Mod: op.mod,
    ast.Pow: op.pow,
    ast.USub: op.neg,
    ast.UAdd: op.pos,
}


def _eval_expr(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    elif isinstance(node, ast.BinOp):
        left = _eval_expr(node.left)
        right = _eval_expr(node.right)
        op_type = type(node.op)
        if op_type in _ALLOWED_OPERATORS:
            return _ALLOWED_OPERATORS[op_type](left, right)
        raise ValueError(f"Unsupported binary operator: {op_type}")
    elif isinstance(node, ast.UnaryOp):
        operand = _eval_expr(node.operand)
        op_type = type(node.op)
        if op_type in _ALLOWED_OPERATORS:
            return _ALLOWED_OPERATORS[op_type](operand)
        raise ValueError(f"Unsupported unary operator: {op_type}")
    raise ValueError(f"Unsupported AST node: {type(node)}")


class ToolRegistry:
    """
    Central registry of available agent tools with explainable selection logic.
    """

    def __init__(self):
        self._tools: Dict[str, Dict[str, Any]] = {}
        self._register_defaults()

    def register(self, name: str, description: str, func: Callable, parameters: Dict[str, Any]):
        self._tools[name] = {
            "name": name,
            "description": description,
            "func": func,
            "parameters": parameters,
        }

    def get_tool(self, name: str) -> Optional[Dict[str, Any]]:
        return self._tools.get(name)

    def list_tools(self) -> List[Dict[str, Any]]:
        return list(self._tools.values())

    def execute(self, name: str, **kwargs) -> Any:
        tool = self.get_tool(name)
        if not tool:
            raise ValueError(f"Tool '{name}' is not registered.")
        return tool["func"](**kwargs)

    def _register_defaults(self):
        # 1. Calculator
        def calculator(expression: str) -> str:
            """Safely evaluate an arithmetic mathematical expression."""
            try:
                # Clean expression
                cleaned = expression.strip().replace(",", "")
                parsed = ast.parse(cleaned, mode="eval")
                result = _eval_expr(parsed.body)
                return str(round(result, 4) if isinstance(result, float) else result)
            except Exception as e:
                return f"Calculation error: {str(e)}"

        self.register(
            name="calculator",
            description="Evaluates mathematical arithmetic expressions (e.g., unit price * quantity, discounts).",
            func=calculator,
            parameters={"expression": "string"}
        )

        # 2. Current Date
        def current_date() -> str:
            """Return current system date, day of week, and ISO format."""
            now = datetime.datetime.now()
            return f"Current Date: {now.strftime('%Y-%m-%d')} ({now.strftime('%A')}), ISO: {now.isoformat()}"

        self.register(
            name="current_date",
            description="Provides the current real-world date and day of the week for date-dependent rules.",
            func=current_date,
            parameters={}
        )

        # 3. CSV Lookup
        def csv_lookup(query_term: str, csv_content: Optional[str] = None, max_results: int = 5) -> str:
            """Searches rows in tabular CSV content matching the query term."""
            if not csv_content:
                return "Error: No CSV content provided for lookup."
            lines = csv_content.strip().splitlines()
            if not lines:
                return "CSV is empty."
            header = lines[0]
            matches = []
            term = query_term.lower()
            for line in lines[1:]:
                if term in line.lower():
                    matches.append(line)
                if len(matches) >= max_results:
                    break
            if not matches:
                return f"No records found matching '{query_term}'."
            return f"Header: {header}\n" + "\n".join(matches)

        self.register(
            name="csv_lookup",
            description="Searches tabular CSV records by column value, part number, ID, or keyword.",
            func=csv_lookup,
            parameters={"query_term": "string", "csv_content": "optional string"}
        )

        # 4. Weather Lookup (Keyless Open-Meteo API)
        def weather_lookup(latitude: float = 0.0, longitude: float = 0.0) -> str:
            """Fetches current weather from public Open-Meteo API."""
            try:
                url = f"https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}&current_weather=true"
                resp = requests.get(url, timeout=5)
                if resp.status_code == 200:
                    data = resp.json()
                    cw = data.get("current_weather", {})
                    return (
                        f"Temperature: {cw.get('temperature')}°C, "
                        f"Windspeed: {cw.get('windspeed')} km/h, "
                        f"Weathercode: {cw.get('weathercode')}"
                    )
                return f"Weather API error: HTTP {resp.status_code}"
            except Exception as e:
                return f"Weather lookup failed: {str(e)}"

        self.register(
            name="weather_lookup",
            description="Fetches live weather reports using keyless Open-Meteo API for ports, transit, or weather-dependent operations.",
            func=weather_lookup,
            parameters={"latitude": "float", "longitude": "float"}
        )

    def select_tools_for_agent(
        self,
        brief: str,
        requirements: List[str],
        document_types: List[str]
    ) -> Dict[str, str]:
        """
        Explainable tool selector: returns dict mapping selected tool_name -> selection rationale.
        Ensures agents receive ONLY genuinely required tools.
        """
        selected: Dict[str, str] = {}
        combined_text = (brief + " " + " ".join(requirements)).lower()

        # CSV lookup check: selected if CSV files are ingested or catalog/tabular queries requested
        if "csv" in [dt.lower() for dt in document_types] or any(
            k in combined_text for k in ["catalog", "parts", "inventory", "table", "csv", "records", "lookup"]
        ):
            selected["csv_lookup"] = "Tabular documents or structured lookup operations were detected in the requirements."

        # Calculator check: selected if calculations, pricing, totals, numbers are explicitly needed
        if any(
            k in combined_text for k in ["calculate", "calculation", "calculator", "order total", "sum", "price", "discount", "multiply", "math"]
        ):
            selected["calculator"] = "Numerical calculations or order/pricing computations were explicitly requested."

        # Current date check: selected if scheduling, validity, leave tenure, expiry, or calendar checks are required
        if any(
            k in combined_text for k in ["current date", "today", "calendar", "schedule", "deadline", "tenure", "expiration", "validity"]
        ):
            selected["current_date"] = "Temporal reasoning or current date validation is needed for policy deadlines or schedules."

        # Weather lookup check: selected ONLY if weather/climate/port conditions are explicitly mentioned
        if any(
            k in combined_text for k in ["weather", "climate", "temperature", "forecast", "port condition", "marine weather"]
        ):
            selected["weather_lookup"] = "Live weather reports or atmospheric conditions are required for operations."

        return selected
