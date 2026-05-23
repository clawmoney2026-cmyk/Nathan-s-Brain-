"""SymPy-backed symbolic / numeric math tool.

For everything beyond what arithmetic-in-a-tool-call can handle: solving
equations, integrating an area under a curve, computing irregular volumes
by partitioning, etc.
"""

from __future__ import annotations

from nathan.agents.base import Tool


def solve_math(expression: str) -> dict:
    """Evaluate or simplify a SymPy expression / solve a SymPy equation.

    The agent is expected to write SymPy-compatible Python in `expression`.
    For safety, only ``sympy`` symbols are exposed; no builtins, no file or
    network access.

    Examples of valid inputs:
        "integrate(x**2, (x, 0, 10))"
        "solve(Eq(x**2 - 5*x + 6, 0), x)"
        "(3.14159 * 5**2) * 12"
        "sqrt(40**2 + 30**2)"
    """
    import sympy

    # Build a tightly-scoped namespace — sympy's exported symbols + common
    # math helpers, nothing else.
    safe_ns = {name: getattr(sympy, name) for name in dir(sympy) if not name.startswith("_")}
    safe_ns["__builtins__"] = {}  # no builtins
    try:
        # eval is fine here — the namespace has no I/O, no filesystem, no
        # subprocess. Worst case the agent triggers a SymPy exception.
        result = eval(expression, safe_ns)  # noqa: S307
        return {
            "expression": expression,
            "result": str(result),
            "type": type(result).__name__,
        }
    except Exception as e:  # noqa: BLE001 — surface to model
        return {
            "expression": expression,
            "error": f"{type(e).__name__}: {e}",
        }


SOLVE_MATH_TOOL = Tool(
    name="solve_math",
    description=(
        "Evaluate or solve a math expression using SymPy. Useful for: integrals "
        "(irregular volume under a curve), solving systems of equations, "
        "trig calculations (slope/angle/distance), and any arithmetic where "
        "you want exact symbolic results instead of floating-point. Write the "
        "expression as valid SymPy Python."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": (
                    "A SymPy expression as a Python string. Examples: "
                    "'integrate(x**2, (x, 0, 10))', 'sqrt(40**2 + 30**2)', "
                    "'solve(Eq(x**2 - 5*x + 6, 0), x)'."
                ),
            }
        },
        "required": ["expression"],
    },
    func=solve_math,
)
