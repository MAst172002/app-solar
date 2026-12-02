"""Perfil de consumo eléctrico de un hogar en Cali.

La matriz de consumo es de 7 días x 24 horas (kWh por hora) y representa
una semana típica. Los valores por defecto son estimaciones razonables
para Cali y deben validarse con facturas reales del cliente.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
HORAS = [f"{h:02d}:00" for h in range(24)]
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun",
         "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
DIAS_POR_MES = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
SEMANAS_POR_MES = 365 / 12 / 7  # ≈ 4,345

# Consumo mensual promedio por estrato en Cali (kWh/mes). ⚠️ verificar con UPME / Emcali.
CONSUMO_POR_ESTRATO = {1: 130, 2: 145, 3: 165, 4: 190, 5: 240, 6: 320}

# Forma relativa del consumo por hora (no son kWh, solo pesos relativos).
# Entre semana: carga base (nevera, standby), pico en la mañana y pico fuerte en la noche.
_FORMA_SEMANA = np.array([
    0.45, 0.42, 0.40, 0.40, 0.45, 0.70,   # 00-05
    0.95, 0.85, 0.60, 0.50, 0.50, 0.55,   # 06-11
    0.65, 0.60, 0.55, 0.55, 0.60, 0.80,   # 12-17
    1.15, 1.35, 1.40, 1.25, 0.95, 0.65,   # 18-23
])
# Fin de semana: más consumo durante el día (personas en casa) y pico nocturno más largo.
_FORMA_FINDE = np.array([
    0.55, 0.48, 0.44, 0.42, 0.42, 0.48,   # 00-05
    0.60, 0.80, 0.95, 0.95, 0.90, 0.95,   # 06-11
    1.05, 1.00, 0.90, 0.85, 0.85, 0.95,   # 12-17
    1.20, 1.35, 1.35, 1.25, 1.05, 0.75,   # 18-23
])
# El fin de semana se consume algo más en total que un día entre semana.
FACTOR_FINDE = 1.10

# Estacionalidad mensual (1,0 = mes promedio). Cali es más caluroso en jul-ago y dic-feb.
ESTACIONALIDAD_DEFECTO = [1.04, 1.04, 1.00, 0.97, 0.96, 0.98,
                          1.04, 1.05, 1.00, 0.96, 0.95, 1.01]


def perfil_base(consumo_mensual_kwh: float) -> pd.DataFrame:
    """Genera la matriz 7x24 (kWh/h) cuya suma semanal equivale al consumo mensual dado."""
    filas = []
    for i, _ in enumerate(DIAS):
        es_finde = i >= 5
        forma = _FORMA_FINDE if es_finde else _FORMA_SEMANA
        peso_dia = FACTOR_FINDE if es_finde else 1.0
        filas.append(forma / forma.sum() * peso_dia)
    matriz = np.array(filas)
    consumo_semanal = consumo_mensual_kwh / SEMANAS_POR_MES
    matriz = matriz / matriz.sum() * consumo_semanal
    return pd.DataFrame(matriz.round(3), index=DIAS, columns=HORAS)


def cargas_defecto() -> pd.DataFrame:
    """Tabla vacía de cargas adicionales con un ejemplo desactivado."""
    return pd.DataFrame([
        {"Activa": False, "Carga": "Aire acondicionado 12.000 BTU", "Potencia (kW)": 1.1,
         "Hora inicio": 21, "Hora fin": 5, "Días": "Todos", "Uso (%)": 60},
        {"Activa": False, "Carga": "Vehículo eléctrico (cargador 3,7 kW)", "Potencia (kW)": 3.7,
         "Hora inicio": 19, "Hora fin": 22, "Días": "Lunes a viernes", "Uso (%)": 100},
    ])


OPCIONES_DIAS = ["Todos", "Lunes a viernes", "Fin de semana"]


def _horas_activas(inicio: int, fin: int) -> list[int]:
    """Horas en que la carga está encendida. Si fin < inicio, cruza la medianoche."""
    inicio, fin = int(inicio) % 24, int(fin) % 24
    if inicio == fin:
        return list(range(24))
    if inicio < fin:
        return list(range(inicio, fin))
    return list(range(inicio, 24)) + list(range(0, fin))


def matriz_cargas(cargas: pd.DataFrame) -> pd.DataFrame:
    """Convierte la tabla de cargas adicionales en una matriz 7x24 de kWh/h."""
    m = np.zeros((7, 24))
    if cargas is None or cargas.empty:
        return pd.DataFrame(m, index=DIAS, columns=HORAS)
    for _, c in cargas.iterrows():
        if not bool(c.get("Activa", False)):
            continue
        try:
            potencia = float(c["Potencia (kW)"]) * float(c["Uso (%)"]) / 100
            horas = _horas_activas(c["Hora inicio"], c["Hora fin"])
        except (TypeError, ValueError):
            continue
        dias = {"Todos": range(7), "Lunes a viernes": range(5),
                "Fin de semana": range(5, 7)}.get(c.get("Días"), range(7))
        for d in dias:
            m[d, horas] += potencia
    return pd.DataFrame(m.round(3), index=DIAS, columns=HORAS)


def consumo_mensual(matriz_total: pd.DataFrame, estacionalidad: list[float]) -> pd.Series:
    """kWh por mes = (consumo semanal / 7) x días del mes x factor estacional."""
    diario = matriz_total.values.sum() / 7
    valores = [diario * d * f for d, f in zip(DIAS_POR_MES, estacionalidad)]
    return pd.Series(valores, index=MESES)
