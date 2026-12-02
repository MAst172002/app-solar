"""Cálculo de la factura de energía residencial según estrato.

Regla general en Colombia:
- Estratos 1, 2 y 3 reciben subsidio solo sobre el consumo de subsistencia.
- Estrato 4 paga la tarifa plena (costo unitario, CU).
- Estratos 5 y 6 pagan una contribución del 20 % sobre todo el consumo.
Los porcentajes son editables en la app. ⚠️ verificar con la tarifa vigente del operador.
"""

SUBSIDIO_DEFECTO = {1: 0.60, 2: 0.50, 3: 0.15, 4: 0.0, 5: 0.0, 6: 0.0}
CONTRIBUCION_DEFECTO = 0.20


def factura_mensual(consumo_kwh: float, cu: float, estrato: int, subsistencia_kwh: float,
                    subsidio: float, contribucion: float) -> float:
    """Valor de la factura (solo componente de energía), en COP."""
    if estrato <= 3:
        subsidiado = min(consumo_kwh, subsistencia_kwh)
        resto = max(consumo_kwh - subsistencia_kwh, 0)
        return subsidiado * cu * (1 - subsidio) + resto * cu
    if estrato == 4:
        return consumo_kwh * cu
    return consumo_kwh * cu * (1 + contribucion)


def tarifa_efectiva(consumo_kwh: float, **kw) -> float:
    """Costo promedio por kWh que realmente paga el hogar."""
    if consumo_kwh <= 0:
        return 0.0
    return factura_mensual(consumo_kwh, **kw) / consumo_kwh
