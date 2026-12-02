"""Proyección multianual y modelos de negocio (PPA y cuota fija).

Supuestos de proyección (año n, empezando en 1):
- La energía generada, autoconsumida e inyectada cae con la degradación de los paneles.
- El CU y el componente de comercialización suben con el "incremento anual de la tarifa".
- El precio de bolsa, el O&M, el seguro y los reemplazos suben con el IPC.
- La empresa es dueña del sistema durante el contrato: paga O&M, seguro y reemplazos.
- Al final del contrato el cliente puede comprar el sistema por un valor residual; desde
  ese momento recibe todo el beneficio y asume O&M, seguro y reemplazos.
"""

from __future__ import annotations

import numpy as np
import numpy_financial as npf
import pandas as pd

from core import balance, equipos, generacion

MODELOS = ["PPA", "Cuota fija"]


# ------------------------------------------------------------------ Energía año a año
def proyeccion_energia(d: dict, sim: dict) -> pd.DataFrame:
    """Flujos energéticos y de facturación del cliente para cada año del horizonte."""
    base = sim["bal"].mensual
    f1 = generacion.factor_degradacion(d, 1)
    filas = []
    for n in range(1, int(d["horizonte"]) + 1):
        s = generacion.factor_degradacion(d, n) / f1
        esc_t = (1 + d["incremento_tarifa"]) ** (n - 1)
        esc_i = (1 + d["ipc"]) ** (n - 1)
        m = base.copy()
        m["Generación"] *= s
        m["Autoconsumo"] *= s
        m["Excedentes"] *= s
        m["Importación"] = m["Consumo"] - m["Autoconsumo"]
        dn = {**d, "cu": d["cu"] * esc_t, "comercializacion": d["comercializacion"] * esc_t,
              "precio_bolsa": d["precio_bolsa"] * esc_i}
        v = balance.valorar_excedentes(m, dn)
        filas.append({
            "Año": n, "Generación": m["Generación"].sum(), "Consumo": m["Consumo"].sum(),
            "Autoconsumo": m["Autoconsumo"].sum(), "Excedentes": m["Excedentes"].sum(),
            "Importación": m["Importación"].sum(), "CU": dn["cu"], "Precio bolsa": dn["precio_bolsa"],
            "Factura sin sistema": v["Factura sin sistema"].sum(),
            "Factura con sistema": v["Factura con sistema"].sum(),
            "Valor permuta": v["Valor permuta"].sum(), "Valor bolsa": v["Valor venta bolsa"].sum(),
        })
    return pd.DataFrame(filas).set_index("Año")


# ------------------------------------------------------------------ Costos del activo
def costos_operacion(d: dict, capex: float, horizonte: int) -> pd.DataFrame:
    """O&M + seguro y reemplazos de inversor/batería por año (COP corrientes)."""
    filas = []
    opex1 = equipos.opex_anual(d, capex)
    hibrido = d["tipo_sistema"] == "Híbrido con batería"
    for n in range(1, horizonte + 1):
        esc = (1 + d["ipc"]) ** (n - 1)
        reemplazo = 0.0
        if n == int(d["inv_anio_reemplazo"]):
            inv_usd = d["inv_usd"] + (d["inv_hibrido_usd_extra"] if hibrido else 0)
            reemplazo += inv_usd * d["trm"] * esc
        if hibrido and n == int(d["bat_anio_reemplazo"]):
            reemplazo += d["bat_kwh"] * d["bat_usd_kwh"] * d["trm"] * esc
        filas.append({"Año": n, "O&M y seguro": opex1 * esc, "Reemplazos": reemplazo})
    return pd.DataFrame(filas).set_index("Año")


# ------------------------------------------------------------------ Pagos de cada modelo
def tarifa_ppa_inicial(d: dict) -> float:
    if d["ppa_tipo_tarifa"] == "Descuento sobre la tarifa de red":
        return d["cu"] * (1 - d["ppa_descuento"])
    return d["ppa_tarifa_fija"]


def pagos_ppa(d: dict, proy: pd.DataFrame, tarifa1: float | None = None) -> pd.Series:
    """Pago anual del cliente por la energía solar (solo durante el contrato)."""
    tarifa1 = tarifa_ppa_inicial(d) if tarifa1 is None else tarifa1
    plazo = int(d["plazo_contrato"])
    pagos = []
    for n in proy.index:
        if n > plazo:
            pagos.append(0.0)
            continue
        if d["ppa_tipo_tarifa"] == "Descuento sobre la tarifa de red":
            tarifa = tarifa1 * (1 + d["incremento_tarifa"]) ** (n - 1)
        else:
            tarifa = tarifa1 * (1 + d["ipc"]) ** (n - 1)
        kwh = proy.loc[n, "Autoconsumo"]
        if d["ppa_modo"] == "Toda la energía generada":
            kwh = proy.loc[n, "Generación"]
        pagos.append(kwh * tarifa)
    return pd.Series(pagos, index=proy.index)


def monto_cuota(d: dict, capex: float) -> float:
    return capex * (1 + d["cuota_margen"])


def cuota_mensual(d: dict, capex: float) -> float:
    tasa_m = (1 + d["cuota_tasa_ea"]) ** (1 / 12) - 1
    meses = int(d["plazo_contrato"]) * 12
    return float(-npf.pmt(tasa_m, meses, monto_cuota(d, capex)))


def pagos_cuota(d: dict, capex: float, horizonte: int) -> pd.Series:
    c = cuota_mensual(d, capex) * 12
    plazo = int(d["plazo_contrato"])
    pagos = []
    for n in range(1, horizonte + 1):
        if n > plazo:
            pagos.append(0.0)
        else:
            pagos.append(c * ((1 + d["ipc"]) ** (n - 1) if d["cuota_indexada"] else 1))
    return pd.Series(pagos, index=range(1, horizonte + 1))


def amortizacion(d: dict, capex: float) -> pd.DataFrame:
    tasa_m = (1 + d["cuota_tasa_ea"]) ** (1 / 12) - 1
    saldo = monto_cuota(d, capex)
    cuota = cuota_mensual(d, capex)
    filas = []
    for mes in range(1, int(d["plazo_contrato"]) * 12 + 1):
        interes = saldo * tasa_m
        capital = cuota - interes
        saldo -= capital
        filas.append({"Mes": mes, "Cuota": cuota, "Interés": interes, "Capital": capital,
                      "Saldo": max(saldo, 0)})
    return pd.DataFrame(filas).set_index("Mes")


def valor_residual(d: dict, capex: float) -> float:
    return capex * d["residual_pct"]


# ------------------------------------------------------------------ Flujo del cliente
def flujo_cliente(d: dict, proy: pd.DataFrame, pagos: pd.Series, costos: pd.DataFrame,
                  capex: float, compra: bool = True) -> pd.DataFrame:
    """Costo anual de energía del cliente con y sin sistema, y su ahorro."""
    plazo = int(d["plazo_contrato"])
    p = d["pct_excedentes_empresa"]
    filas = []
    for n in proy.index:
        f = proy.loc[n]
        sin = f["Factura sin sistema"]
        en_contrato = n <= plazo
        if en_contrato or compra:
            factura = f["Factura con sistema"]
            bolsa = f["Valor bolsa"]
            excedentes_emp = p * (f["Valor permuta"] + f["Valor bolsa"]) if en_contrato else 0.0
            pago = pagos.loc[n] if en_contrato else 0.0
            om = 0.0 if en_contrato else costos.loc[n, "O&M y seguro"]
            reemp = 0.0 if en_contrato else costos.loc[n, "Reemplazos"]
            compra_val = valor_residual(d, capex) if (compra and n == plazo) else 0.0
        else:                                   # sin compra: vuelve a depender solo de la red
            factura, bolsa, excedentes_emp, pago, om, reemp, compra_val = sin, 0, 0, 0, 0, 0, 0
        con = factura - bolsa + pago + excedentes_emp + om + reemp + compra_val
        filas.append({"Año": n, "Factura sin sistema": sin, "Factura con sistema": factura,
                      "Venta en bolsa": bolsa, "Pago a la empresa": pago,
                      "Excedentes cedidos a la empresa": excedentes_emp, "O&M y reemplazos": om + reemp,
                      "Compra del sistema": compra_val, "Costo total con sistema": con,
                      "Ahorro": sin - con})
    df = pd.DataFrame(filas).set_index("Año")
    df["Ahorro acumulado"] = df["Ahorro"].cumsum()
    return df


def vpn(tasa: float, flujos: pd.Series) -> float:
    """VPN de flujos de los años 1..n (sin año 0)."""
    return float(sum(v / (1 + tasa) ** n for n, v in flujos.items()))


def conveniencia_compra(d: dict, proy: pd.DataFrame, costos: pd.DataFrame, capex: float) -> dict:
    """VPN (al año del contrato) del beneficio de quedarse con el sistema vs. su precio."""
    plazo = int(d["plazo_contrato"])
    r = d["tasa_cliente"]
    beneficio = 0.0
    for n in proy.index:
        if n <= plazo:
            continue
        f = proy.loc[n]
        neto = (f["Factura sin sistema"] - f["Factura con sistema"] + f["Valor bolsa"]
                - costos.loc[n, "O&M y seguro"] - costos.loc[n, "Reemplazos"])
        beneficio += neto / (1 + r) ** (n - plazo)
    precio = valor_residual(d, capex)
    return {"vpn_beneficio": beneficio, "precio": precio, "conviene": beneficio > precio,
            "anios_restantes": max(int(d["horizonte"]) - plazo, 0)}


def tarifa_ppa_equivalente(d: dict, proy: pd.DataFrame, costos: pd.DataFrame, capex: float,
                           ahorro_objetivo_vpn: float) -> float | None:
    """Tarifa PPA del año 1 con la que el cliente ahorra (en VPN del contrato) lo mismo que con la cuota fija."""
    plazo = int(d["plazo_contrato"])

    def ahorro(t1: float) -> float:
        fl = flujo_cliente(d, proy, pagos_ppa(d, proy, t1), costos, capex, compra=False)
        return vpn(d["tasa_cliente"], fl.loc[:plazo, "Ahorro"])

    lo, hi = 0.0, d["cu"] * 3
    if (ahorro(lo) - ahorro_objetivo_vpn) * (ahorro(hi) - ahorro_objetivo_vpn) > 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if ahorro(mid) > ahorro_objetivo_vpn:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
