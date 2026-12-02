"""Une radiación, equipos y consumo en una sola simulación (año 1) reutilizable por las páginas."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core import balance, equipos, generacion


@st.cache_data(show_spinner=False, max_entries=50)
def _poa(lat: float, lon: float, inclinacion: float, azimut: float, ghi: pd.DataFrame):
    return generacion.poa_matriz(ghi, lat, lon, inclinacion, azimut)


def bateria_util(d: dict) -> float:
    if d["tipo_sistema"] != "Híbrido con batería":
        return 0.0
    return d["bat_kwh"] * d["bat_dod"] * d["bat_pct_autoconsumo"]


def correr(d: dict, consumo_7x24: pd.DataFrame, rad: dict, kwp: float | None = None,
           inv_kw: float | None = None) -> dict:
    """Simulación completa del año 1 para la configuración actual (o un kWp/inversor alterno)."""
    r = rad
    poa, _ = _poa(round(r["lat"], 4), round(r["lon"], 4), float(d["inclinacion"]),
                  float(d["azimut"]), r["ghi"])
    kwp = equipos.potencia_kwp(d["n_paneles"], d["panel_wp"]) if kwp is None else kwp
    gen = generacion.generacion_matriz(d, poa, r["temp"], kwp, inv_kw) * generacion.factor_degradacion(d, 1)
    bal = balance.simular_balance(gen, consumo_7x24, d["estacionalidad"],
                                  bateria_util(d), d["bat_eficiencia"])
    val = balance.valorar_excedentes(bal.mensual, d)
    poa_anual = float((poa.sum(axis=1) / 1000 * pd.Series(
        [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], index=poa.index)).sum())
    res = balance.resumen(bal, val, kwp, poa_anual)
    res["poa_anual"] = poa_anual
    res["kwp"] = kwp
    return {"poa": poa, "gen": gen, "bal": bal, "val": val, "res": res}


def barrido_tamano(d: dict, consumo_7x24: pd.DataFrame, rad: dict, factores: list[float]) -> pd.DataFrame:
    """Evalúa el sistema a distintos tamaños manteniendo la relación DC/AC del inversor."""
    kwp_base = equipos.potencia_kwp(d["n_paneles"], d["panel_wp"])
    filas = []
    for f in factores:
        n = max(1, round(d["n_paneles"] * f))
        kwp = equipos.potencia_kwp(n, d["panel_wp"])
        escala = kwp / kwp_base if kwp_base else 1
        d2 = {**d, "n_paneles": n, "inv_kw": d["inv_kw"] * escala, "inv_usd": d["inv_usd"] * escala}
        s = correr(d2, consumo_7x24, rad, kwp, d2["inv_kw"])
        capex = equipos.capex(d2)["Valor (COP)"].sum()
        opex = equipos.opex_anual(d2, capex)
        r = s["res"]
        valor = r["ahorro_autoconsumo"] + r["valor_permuta"] + r["valor_bolsa"]
        filas.append({
            "Paneles": n, "kWp": kwp, "Cobertura": r["generacion"] / r["consumo"] if r["consumo"] else 0,
            "Generación (kWh)": r["generacion"], "Excedentes (kWh)": r["excedentes"],
            "Venta en bolsa (kWh)": r["bolsa_kwh"], "% autoconsumo": r["pct_autoconsumo"],
            "Valor anual (COP)": valor, "CAPEX (COP)": capex,
            "Retorno simple": (valor - opex) / capex if capex else 0,
            "Valor por kWh generado": valor / r["generacion"] if r["generacion"] else 0,
        })
    return pd.DataFrame(filas)
