import sympy as sp
import re

# --- Normalizers ---


def normalize_sqrt(expr: str) -> str:
    """Replace √(x) with sqrt(x)"""
    return re.sub(r"√\s*\((.*?)\)", r"sqrt(\1)", expr)


def normalize_superscripts(expr: str) -> str:
    """Replace superscript numbers like ² with **2"""
    superscripts = {
        "²": "**2",
        "³": "**3",
        "⁴": "**4",
        "⁵": "**5",
        "⁶": "**6",
        "⁷": "**7",
        "⁸": "**8",
        "⁹": "**9",
    }
    for sup, repl in superscripts.items():
        expr = expr.replace(sup, repl)
    return expr


def normalize_trig_powers(expr: str) -> str:
    """Handle cases like sin²(x) -> (sin(x))**2"""
    return re.sub(r"(\b[a-zA-Z]+)\s*\*\*(\d+)\s*\((.*?)\)", r"(\1(\3))**\2", expr)


def normalize_trig_degrees(expr: str) -> str:
    """Convert trig functions to use degrees (sin(x) -> sin(rad(x))),
    but skip if argument contains pi (radians)."""
    trig_funcs = ["sin", "cos", "tan", "cot", "sec", "csc"]

    def repl(match):
        func, inside = match.group(1), match.group(2)
        if "pi" in inside:  # leave radians untouched
            return f"{func}({inside})"
        return f"{func}(rad({inside}))"

    pattern = r"\b(" + "|".join(trig_funcs) + r")\s*\((.*?)\)"
    return re.sub(pattern, repl, expr)


# def normalize_trig_degrees(expr: str) -> str:
#     """Convert trig functions to use degrees (sin(x) -> sin(rad(x)))"""
#     trig_funcs = ['sin', 'cos', 'tan', 'cot', 'sec', 'csc']
#     for func in trig_funcs:
#         expr = re.sub(rf'\b{func}\s*\((.*?)\)', rf'{func}(rad(\1))', expr)
#     return expr


def normalize_logs(expr: str) -> str:
    """Normalize logarithms: ln(x) -> log(x), log(x, b) stays"""
    # ln(x) → log(x)
    expr = re.sub(r"\bln\s*\((.*?)\)", r"log(\1, E)", expr)
    # Log base 10 (only if argument is a simple token, not nested function)
    expr = re.sub(r"\blog\s*\(\s*([0-9\.]+)\s*\)", r"log(\1, 10)", expr)  # numbers
    expr = re.sub(
        r"\blog\s*\(\s*([a-zA-Z]+)\s*\)", r"log(\1, 10)", expr
    )  # simple symbols

    return expr


def normalize_constants(expr: str) -> str:
    """Normalize constants: π -> pi, e -> E"""
    expr = expr.replace("π", "pi")
    # Replace "e" only if it's not part of another word (avoid 'exp')
    expr = re.sub(r"\be\b", "E", expr)
    return expr


def normalize_fractions(expr: str) -> str:
    """Replace unicode fraction characters with a/b form"""
    fractions = {
        "½": "1/2",
        "⅓": "1/3",
        "⅔": "2/3",
        "¼": "1/4",
        "¾": "3/4",
        "⅕": "1/5",
        "⅖": "2/5",
        "⅗": "3/5",
        "⅘": "4/5",
        "⅙": "1/6",
        "⅚": "5/6",
        "⅛": "1/8",
        "⅜": "3/8",
        "⅝": "5/8",
        "⅞": "7/8",
    }
    for frac, repl in fractions.items():
        expr = expr.replace(frac, repl)
    return expr


def normalize_implicit_multiplication(expr: str) -> str:
    """Insert * where multiplication is implied"""
    # ) followed by ( → add *
    expr = re.sub(r"(\))(\()", r"\1*\2", expr)
    # Number followed by ( → add *
    expr = re.sub(r"(\d)(\()", r"\1*\2", expr)
    # ) followed by number → add *
    expr = re.sub(r"(\))(\d)", r"\1*\2", expr)
    # Number followed by symbol (like pi, sin, cos, etc.) → add *
    expr = re.sub(r"(\d)([a-zA-Z\(])", r"\1*\2", expr)
    # Symbol followed by number (like pi2 → pi*2) → add *
    expr = re.sub(r"([a-zA-Z\)])(\d)", r"\1*\2", expr)
    return expr


# --- Main normalize pipeline ---
def normalize_expression(expr: str) -> str:
    expr = normalize_constants(expr)
    expr = normalize_fractions(expr)
    expr = normalize_sqrt(expr)
    expr = normalize_implicit_multiplication(expr)
    expr = normalize_superscripts(expr)
    expr = normalize_trig_powers(expr)
    expr = normalize_trig_degrees(expr)
    expr = normalize_logs(expr)
    return expr


# --- Safe evaluator ---
def calculate(expr_str: str):
    try:
        normalized = normalize_expression(expr_str)
        expr = sp.sympify(normalized, evaluate=True)

        # Not numeric — has variables → not a calculation
        if expr.free_symbols:
            return None

        val = sp.N(expr)
        if val.is_Integer:
            return str(val)
        if val.is_Float:
            f = float(val)
            if f == int(f):
                return str(int(f))
            return str(round(f, 12)).rstrip("0").rstrip(".")
        return str(val)
    except Exception:
        return None      # ← was: return expr_str