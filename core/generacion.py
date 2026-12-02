"""Simulación de la generación fotovoltaica con pvlib.

Para cada mes se simula un día típico (día 15) hora por hora:
1. Posición solar en la mitad de cada hora.
2. GHI -> DNI + DHI (modelo de Erbs).
3. Irradiancia sobre el plano de los paneles (POA, modelo Hay-Davies).
4. Temperatura de celda (modelo NOCT) y pérdida por temperatura.
5. Pérdidas del arreglo, eficiencia y recorte (clipping) del inversor.
El resultado es una matriz 12 meses x 24 horas en kWh (energía AC de cada hora).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pvlib

from core.consumo import MESES
from core.equipos import factor_perdidas, potencia_kwp

ZONA = "America/Bogota"


def poa_matriz(ghi: pd.DataFrame, lat: float, lon: float, inclinacion: float,
               azimut: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Irradiancia en el plano del arreglo (W/m²) y ángulo cenital, matrices 12x24."""
    poa = np.zeros((12, 24))
    zen = np.zeros((12, 24))
    for m in range(12):
        tiempos = pd.date_range(f"2023-{m + 1:02d}-15 00:30", periods=24, freq="h", tz=ZONA)
        sol = pvlib.solarposition.get_solarposition(tiempos, lat, lon)
        g = pd.Series(ghi.iloc[m].values, index=tiempos)
        dni_extra = pvlib.irradiance.get_extra_radiation(tiempos)
        desc = pvlib.irradiance.erbs(g, sol["zenith"], tiempos)
        total = pvlib.irradiance.get_total_irradiance(
            surface_tilt=inclinacion, surface_azimuth=azimut,
            solar_zenith=sol["apparent_zenith"], solar_azimuth=sol["azimuth"],
            dni=desc["dni"].fillna(0), ghi=g, dhi=desc["dhi"].fillna(0),
            dni_extra=dni_extra, model="haydavies",
        )
        valores = total["poa_global"].fillna(0).clip(lower=0).to_numpy(copy=True)
        valores[g.values <= 0] = 0
        poa[m] = valores
        zen[m] = sol["zenith"].values
    cols = ghi.columns
    return (pd.DataFrame(poa, index=MESES, columns=cols),
            pd.DataFrame(zen, index=MESES, columns=cols))


def generacion_matriz(d: dict, poa: pd.DataFrame, temp: pd.DataFrame,
                      kwp: float | None = None, inv_kw: float | None = None) -> pd.DataFrame:
    """Energía AC (kWh) de cada hora del día típico de cada mes, antes de degradación."""
    kwp = potencia_kwp(d["n_paneles"], d["panel_wp"]) if kwp is None else kwp
    inv_kw = d["inv_kw"] if inv_kw is None else inv_kw
    t_celda = temp.values + (d["panel_noct"] - 20) / 800 * poa.values
    f_temp = 1 + d["panel_coef_temp"] * (t_celda - 25)
    dc = kwp * poa.values / 1000 * f_temp * factor_perdidas(d)
    ac = np.minimum(np.clip(dc, 0, None) * d["inv_eficiencia"], inv_kw)
    return pd.DataFrame(ac, index=poa.index, columns=poa.columns)


def factor_degradacion(d: dict, anio: int) -> float:
    """Fracción de la potencia original disponible en el año indicado (1 = primer año)."""
    return (1 - d["panel_degr_1"]) * (1 - d["panel_degr_anual"]) ** (anio - 1)
