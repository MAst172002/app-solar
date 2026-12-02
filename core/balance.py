"""Balance energético hora a hora y valoración de excedentes según CREG 174 de 2021.

Para cada mes y cada día de la semana se cruzan la generación (igual todos los
días de ese mes) y el consumo (matriz 7x24 x estacionalidad del mes):
- autoconsumo  = min(generación, consumo)
- excedentes   = generación no consumida (inyectada a la red)
- importación  = consumo no cubierto (comprado a la red)
Si hay batería con un % disponible para autoconsumo, guarda excedentes del día
para usarlos en la noche.

CREG 174 (autogenerador a pequeña escala, liquidación mensual):
- Excedentes <= importación del mes: permuta (crédito de energía), valorada al
  CU menos el componente de comercialización.
- Excedentes > importación: se venden a precio de bolsa.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.consumo import DIAS, DIAS_POR_MES, MESES
from core.tarifas import factura_mensual

VARIABLES = ["Generación", "Consumo", "Autoconsumo", "Excedentes", "Importación"]


@dataclass
class Balance:
    horario: dict[str, np.ndarray]   # cada variable: arreglo 12 x 7 x 24 (kWh)
    mensual: pd.DataFrame            # totales por mes (kWh)


def simular_balance(gen: pd.DataFrame, consumo_7x24: pd.DataFrame, estacionalidad: list[float],
                    bat_util_kwh: float = 0.0, bat_eficiencia: float = 0.92) -> Balance:
    g = gen.values                                   # 12 x 24
    c_base = consumo_7x24.values                     # 7 x 24
    est = np.asarray(estacionalidad)
    G = np.broadcast_to(g[:, None, :], (12, 7, 24)).copy()
    C = est[:, None, None] * c_base[None, :, :]
    auto = np.minimum(G, C)
    exc = G - auto
    imp = C - auto

    if bat_util_kwh > 0:
        ef = np.sqrt(bat_eficiencia)                 # eficiencia de carga y de descarga
        for m in range(12):
            for d in range(7):
                soc = 0.0
                for _ in range(2):                   # 2 pasadas: estado estable día a día
                    for h in range(24):
                        if exc[m, d, h] > 0:
                            carga = min(exc[m, d, h] * ef, bat_util_kwh - soc)
                            soc += carga
                            if _ == 1:
                                exc[m, d, h] -= carga / ef
                        elif imp[m, d, h] > 0:
                            descarga = min(imp[m, d, h], soc * ef)
                            soc -= descarga / ef
                            if _ == 1:
                                imp[m, d, h] -= descarga
                                auto[m, d, h] += descarga
    horario = {"Generación": G, "Consumo": C, "Autoconsumo": auto,
               "Excedentes": exc, "Importación": imp}
    peso = np.asarray(DIAS_POR_MES) / 7              # cada día de la semana aparece ~días/7 veces
    mensual = pd.DataFrame({k: v.sum(axis=2).sum(axis=1) * peso for k, v in horario.items()}, index=MESES)
    return Balance(horario, mensual)


def tabla_7x24(bal: Balance, variable: str, mes: int | None) -> pd.DataFrame:
    """Matriz 7 días x 24 horas (kWh) para un mes (0-11) o el promedio ponderado del año."""
    arr = bal.horario[variable]
    if mes is None:
        w = np.asarray(DIAS_POR_MES, dtype=float)
        datos = (arr * w[:, None, None]).sum(axis=0) / w.sum()
    else:
        datos = arr[mes]
    cols = [f"{h:02d}:00" for h in range(24)]
    return pd.DataFrame(datos, index=DIAS, columns=cols)


def valorar_excedentes(mensual: pd.DataFrame, d: dict) -> pd.DataFrame:
    """Liquidación mensual CREG 174 y comparación de facturas (año 1, pesos de hoy)."""
    kw = dict(cu=d["cu"], estrato=d["estrato"], subsistencia_kwh=d["subsistencia"],
              subsidio=d["subsidio"], contribucion=d["contribucion"])
    df = mensual.copy()
    df["Permuta (kWh)"] = np.minimum(df["Excedentes"], df["Importación"])
    df["Venta en bolsa (kWh)"] = (df["Excedentes"] - df["Importación"]).clip(lower=0)
    df["Valor permuta"] = df["Permuta (kWh)"] * max(d["cu"] - d["comercializacion"], 0)
    df["Valor venta bolsa"] = df["Venta en bolsa (kWh)"] * d["precio_bolsa"]
    df["Factura sin sistema"] = df["Consumo"].apply(lambda c: factura_mensual(c, **kw))
    # El crédito por permuta no puede dejar la factura en negativo (el saldo no se paga en dinero)
    df["Factura con sistema"] = (df["Importación"].apply(lambda c: factura_mensual(c, **kw))
                                 - df["Valor permuta"]).clip(lower=0)
    df["Ahorro autoconsumo"] = df["Factura sin sistema"] - df["Importación"].apply(lambda c: factura_mensual(c, **kw))
    return df


def resumen(bal: Balance, val: pd.DataFrame, kwp: float, poa_anual_kwh_m2: float) -> dict:
    m = bal.mensual.sum()
    gen, cons, auto, exc = m["Generación"], m["Consumo"], m["Autoconsumo"], m["Excedentes"]
    return {
        "generacion": gen, "consumo": cons, "autoconsumo": auto, "excedentes": exc,
        "importacion": m["Importación"],
        "rendimiento": gen / kwp if kwp else 0,
        "pr": gen / (kwp * poa_anual_kwh_m2) if kwp and poa_anual_kwh_m2 else 0,
        "pct_autoconsumo": auto / gen if gen else 0,
        "autosuficiencia": auto / cons if cons else 0,
        "pct_inyectado": exc / gen if gen else 0,
        "permuta_kwh": val["Permuta (kWh)"].sum(), "bolsa_kwh": val["Venta en bolsa (kWh)"].sum(),
        "valor_permuta": val["Valor permuta"].sum(), "valor_bolsa": val["Valor venta bolsa"].sum(),
        "ahorro_autoconsumo": val["Ahorro autoconsumo"].sum(),
        "factura_sin": val["Factura sin sistema"].sum(), "factura_con": val["Factura con sistema"].sum(),
    }
