"""Formato de números al estilo colombiano (punto para miles, coma para decimales)."""


def num(x: float, decimales: int = 0) -> str:
    """Formatea un número: 1234567.8 -> '1.234.567,8'."""
    texto = f"{x:,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def cop(x: float) -> str:
    """Pesos colombianos sin decimales: '$ 1.234.568'."""
    return f"$ {num(x, 0)}"


def kwh(x: float, decimales: int = 1) -> str:
    return f"{num(x, decimales)} kWh"


def pct(x: float, decimales: int = 1) -> str:
    """Recibe una fracción (0.15) y devuelve '15,0 %'."""
    return f"{num(x * 100, decimales)} %"
