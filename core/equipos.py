"""Dimensionamiento básico y costos de inversión (CAPEX) del sistema."""

from __future__ import annotations

import math

import pandas as pd


def potencia_kwp(n_paneles: int, wp_panel: float) -> float:
    return n_paneles * wp_panel / 1000


def factor_perdidas(d: dict) -> float:
    """Rendimiento después de pérdidas del arreglo (sin inversor ni temperatura)."""
    f = 1.0
    for k in ("perd_suciedad", "perd_cableado", "perd_mismatch", "perd_sombras", "perd_disponibilidad"):
        f *= 1 - d[k]
    return f


def paneles_sugeridos(consumo_anual_kwh: float, hsp_promedio: float, wp_panel: float,
                      cobertura: float = 1.0, pr: float = 0.78) -> int:
    """Paneles necesarios para cubrir un % del consumo anual con un PR típico."""
    if hsp_promedio <= 0 or wp_panel <= 0:
        return 0
    kwp = consumo_anual_kwh * cobertura / (hsp_promedio * 365 * pr)
    return max(1, math.ceil(kwp * 1000 / wp_panel))


def bateria_sugerida(cargas_criticas_kw: float, autonomia_h: float, dod: float,
                     eficiencia: float) -> float:
    """Capacidad nominal (kWh) para sostener las cargas críticas durante la autonomía."""
    if dod <= 0 or eficiencia <= 0:
        return 0.0
    return cargas_criticas_kw * autonomia_h / (dod * eficiencia)


def capex(d: dict) -> pd.DataFrame:
    """Desglose de la inversión inicial en COP."""
    trm = d["trm"]
    kwp = potencia_kwp(d["n_paneles"], d["panel_wp"])
    iva = 1 + d["iva_equipos"]
    filas = [
        ("Paneles", kwp * 1000 * d["panel_usd_wp"] * trm * iva, "Equipos"),
    ]
    hibrido = d["tipo_sistema"] == "Híbrido con batería"
    inversor_usd = d["inv_usd"] + (d["inv_hibrido_usd_extra"] if hibrido else 0)
    filas.append(("Inversor" + (" híbrido" if hibrido else ""), inversor_usd * trm * iva, "Equipos"))
    if hibrido:
        filas.append(("Batería", d["bat_kwh"] * d["bat_usd_kwh"] * trm * iva, "Equipos"))
    filas += [
        ("Estructura de montaje", kwp * d["estructura_cop_kwp"], "Balance de sistema"),
        ("Cableado, protecciones y tablero", kwp * d["bos_cop_kwp"], "Balance de sistema"),
        ("Medidor bidireccional", d["medidor_cop"], "Balance de sistema"),
        ("Mano de obra", kwp * d["mano_obra_cop_kwp"], "Instalación"),
        ("Ingeniería y trámites (operador de red)", d["ingenieria_cop"], "Instalación"),
    ]
    df = pd.DataFrame(filas, columns=["Concepto", "Valor (COP)", "Grupo"])
    imprevistos = df["Valor (COP)"].sum() * d["imprevistos"]
    df.loc[len(df)] = ["Imprevistos", imprevistos, "Instalación"]
    return df


def opex_anual(d: dict, capex_total: float) -> float:
    """O&M + seguro del primer año (COP)."""
    kwp = potencia_kwp(d["n_paneles"], d["panel_wp"])
    return kwp * d["om_cop_kwp"] + capex_total * d["seguro"]
