"""Evaluación financiera desde la empresa dueña del sistema (PPA o cuota fija).

Horizonte: el contrato (años 0..plazo). En el año del plazo el cliente compra el
sistema por el valor residual (si se incluye).

Impuestos (simplificados):
- Depreciación lineal en la vida fiscal, o acelerada al 33,3 % anual (Ley 1715).
- Deducción especial Ley 1715: 50 % de la inversión en la renta.
  * Con "beneficios inmediatos" la empresa tiene otras rentas: las pérdidas y la
    deducción se usan de inmediato (generan ahorro de impuestos en el año).
  * Sin ellas: la deducción se toma hasta el 50 % de la renta líquida de cada año
    (máx. 15 años) y las pérdidas se arrastran a años siguientes.
- Los reemplazos de equipos se llevan como gasto del año.
"""

from __future__ import annotations

import copy

import numpy as np
import numpy_financial as npf
import pandas as pd

from core import equipos, financiero as fin

PARAMS_SENSIBILIDAD = {
    "Tarifa de red (CU)": "cu",
    "Precio de bolsa": "precio_bolsa",
    "CAPEX": "capex",
    "TRM": "trm",
    "Generación": "gen",
    "WACC": "wacc",
}


def _escalar_generacion(sim: dict, f: float) -> dict:
    if f == 1:
        return sim
    s = copy.copy(sim)
    bal = copy.copy(sim["bal"])
    m = sim["bal"].mensual.copy()
    gen = m["Generación"] * f
    auto = np.minimum(m["Autoconsumo"] * f, m["Consumo"])
    m["Generación"], m["Autoconsumo"] = gen, auto
    m["Excedentes"] = gen - auto
    m["Importación"] = m["Consumo"] - auto
    bal.mensual = m
    s["bal"] = bal
    return s


def _impuestos(base: np.ndarray, deduccion_total: float, renta: float, inmediato: bool) -> np.ndarray:
    """Impuesto de cada año (año 0 incluido en la posición 0)."""
    imp = np.zeros_like(base)
    if inmediato:
        bases = base.copy()
        if len(bases) > 1:
            bases[1] -= deduccion_total          # deducción usada en el año 1 contra otras rentas
        return renta * bases
    perdida = 0.0
    ded_pend = deduccion_total
    for n in range(1, len(base)):
        b = base[n] - perdida
        if b <= 0:
            perdida = -b
            continue
        perdida = 0.0
        ded = min(ded_pend, 0.5 * b) if n <= 15 else 0.0
        ded_pend -= ded
        imp[n] = renta * (b - ded)
    return imp


def evaluar(d: dict, sim: dict, modelo: str, capex_factor: float = 1.0, gen_factor: float = 1.0,
            proy: pd.DataFrame | None = None) -> dict:
    """Flujo de caja e indicadores para un modelo de negocio.

    `proy` permite reutilizar la proyección energética cuando solo cambian parámetros comerciales.
    """
    plazo = int(d["plazo_contrato"])
    H = max(int(d["horizonte"]), plazo)
    capex = equipos.capex(d)["Valor (COP)"].sum() * capex_factor
    if proy is None:
        sim = _escalar_generacion(sim, gen_factor)
        proy = fin.proyeccion_energia({**d, "horizonte": H}, sim)
    costos = fin.costos_operacion(d, capex, H)
    pagos = fin.pagos_ppa(d, proy) if modelo == "PPA" else fin.pagos_cuota(d, capex, H)

    anios = np.arange(0, plazo + 1)
    p = d["pct_excedentes_empresa"]
    ingreso_contrato = np.array([0.0] + [pagos.loc[n] for n in range(1, plazo + 1)])
    ingreso_exc = np.array([0.0] + [p * (proy.loc[n, "Valor permuta"] + proy.loc[n, "Valor bolsa"])
                                    for n in range(1, plazo + 1)])
    ingresos = ingreso_contrato + ingreso_exc
    impago = ingresos * d["impago_pct"]
    cobranza = ingresos * d["cobranza_pct"]
    om = np.array([0.0] + [costos.loc[n, "O&M y seguro"] for n in range(1, plazo + 1)])
    reemplazos = np.array([0.0] + [costos.loc[n, "Reemplazos"] for n in range(1, plazo + 1)])
    venta = np.zeros(plazo + 1)
    if d["incluir_venta_residual"]:
        venta[plazo] = fin.valor_residual(d, capex)
    ebitda = ingresos - impago - cobranza - om - reemplazos

    # Depreciación
    dep = np.zeros(plazo + 1)
    anios_dep = 3 if d["ley1715_dep_acelerada"] else int(d["vida_depreciacion"])
    for n in range(1, plazo + 1):
        if n <= anios_dep:
            dep[n] = capex / anios_dep
    valor_libros = capex - dep.sum()
    ganancia = np.zeros(plazo + 1)
    ganancia[plazo] = venta[plazo] - valor_libros if d["incluir_venta_residual"] else -valor_libros

    deduccion = 0.5 * capex if d["ley1715_deduccion"] else 0.0
    base_u = ebitda - dep + ganancia
    imp_u = _impuestos(base_u, deduccion, d["renta"], d["beneficios_inmediatos"])

    # Deuda de la empresa (cuota fija anual)
    prestamo = capex * d["deuda_pct"]
    interes = np.zeros(plazo + 1)
    capital = np.zeros(plazo + 1)
    if prestamo > 0:
        n_deuda = int(d["deuda_plazo"])
        cuota = float(-npf.pmt(d["deuda_tasa"], n_deuda, prestamo))
        saldo = prestamo
        for n in range(1, min(n_deuda, plazo) + 1):
            interes[n] = saldo * d["deuda_tasa"]
            capital[n] = cuota - interes[n]
            saldo -= capital[n]
        if n_deuda > plazo:                       # saldo pendiente se paga al terminar el contrato
            capital[plazo] += saldo
    imp_l = _impuestos(base_u - interes, deduccion, d["renta"], d["beneficios_inmediatos"])

    fcl = ebitda + venta - imp_u
    fcl[0] -= capex
    fce = ebitda + venta - imp_l - interes - capital
    fce[0] += -capex + prestamo
    servicio = interes + capital
    dscr = np.where(servicio > 0, (ebitda - imp_l) / np.where(servicio > 0, servicio, 1), np.nan)

    flujo = pd.DataFrame({
        "Ingresos por contrato": ingreso_contrato, "Ingresos por excedentes": ingreso_exc,
        "Impago": -impago, "Cobranza y administración": -cobranza, "O&M y seguro": -om,
        "Reemplazos": -reemplazos, "EBITDA": ebitda, "Venta valor residual": venta,
        "Depreciación": -dep, "Impuestos (proyecto)": -imp_u, "Inversión": [-capex] + [0] * plazo,
        "Flujo de caja libre proyecto": fcl, "Préstamo": [prestamo] + [0] * plazo,
        "Intereses": -interes, "Abono a capital": -capital, "Impuestos (inversionista)": -imp_l,
        "Flujo del inversionista": fce, "DSCR": dscr,
    }, index=pd.Index(anios, name="Año"))
    flujo["Flujo acumulado proyecto"] = flujo["Flujo de caja libre proyecto"].cumsum()

    wacc, ke = d["wacc"], d["ke"]
    desc = fcl / (1 + wacc) ** anios
    acum, acum_desc = np.cumsum(fcl), np.cumsum(desc)

    def payback(ac):
        idx = np.where(ac >= 0)[0]
        if len(idx) == 0:
            return None
        k = idx[0]
        if k == 0:
            return 0.0
        return float(k - 1 + (-ac[k - 1]) / (ac[k] - ac[k - 1]))

    def tir(f):
        try:
            v = npf.irr(f)
            return None if v is None or np.isnan(v) else float(v)
        except Exception:
            return None

    # LCOE sobre la vida útil (horizonte), a la tasa WACC
    t = np.arange(1, H + 1)
    kwh = proy["Generación"].values
    costos_vida = (costos["O&M y seguro"] + costos["Reemplazos"]).values
    lcoe = (capex + np.sum(costos_vida / (1 + wacc) ** t)) / np.sum(kwh / (1 + wacc) ** t)

    kwp = equipos.potencia_kwp(d["n_paneles"], d["panel_wp"])
    ind = {
        "capex": capex, "vpn": float(desc.sum()), "tir": tir(fcl),
        "vpn_inv": float(np.sum(fce / (1 + ke) ** anios)), "tir_inv": tir(fce),
        "payback": payback(acum), "payback_desc": payback(acum_desc),
        "lcoe": float(lcoe), "dscr_min": float(np.nanmin(dscr)) if prestamo > 0 else None,
        "indice_rentabilidad": float(desc[1:].sum() / capex) if capex else 0,
        "ingresos_total": float(ingresos.sum()), "ingreso_kwp_anual": float(ingresos[1] / kwp) if kwp else 0,
        "margen_ebitda": float(ebitda[1:].sum() / ingresos[1:].sum()) if ingresos[1:].sum() else 0,
        "prestamo": prestamo,
    }
    return {"flujo": flujo, "ind": ind, "proy": proy}


# ------------------------------------------------------------------ Sensibilidad y escenarios
def _evaluar_variado(d: dict, sim: dict, modelo: str, param: str, factor: float) -> float:
    d2 = dict(d)
    capex_f = gen_f = 1.0
    if param == "capex":
        capex_f = factor
    elif param == "gen":
        gen_f = factor
    else:
        d2[param] = d[param] * factor
    return evaluar(d2, sim, modelo, capex_f, gen_f)["ind"]["vpn"]


def tornado(d: dict, sim: dict, modelo: str, variacion: float = 0.2) -> tuple[pd.DataFrame, float]:
    base = evaluar(d, sim, modelo)["ind"]["vpn"]
    filas = []
    for nombre, param in PARAMS_SENSIBILIDAD.items():
        bajo = _evaluar_variado(d, sim, modelo, param, 1 - variacion)
        alto = _evaluar_variado(d, sim, modelo, param, 1 + variacion)
        filas.append({"Variable": nombre, "Bajo": bajo - base, "Alto": alto - base,
                      "Rango": abs(alto - bajo)})
    return pd.DataFrame(filas).sort_values("Rango"), base


ESCENARIOS = {
    "Pesimista": {"gen": 0.90, "capex": 1.10, "incremento_tarifa": -0.02, "precio_bolsa": 0.7, "impago": 2.5},
    "Base": {"gen": 1.0, "capex": 1.0, "incremento_tarifa": 0.0, "precio_bolsa": 1.0, "impago": 1.0},
    "Optimista": {"gen": 1.05, "capex": 0.95, "incremento_tarifa": 0.01, "precio_bolsa": 1.3, "impago": 0.5},
}


def escenarios(d: dict, sim: dict, modelo: str) -> pd.DataFrame:
    filas = []
    for nombre, e in ESCENARIOS.items():
        d2 = {**d, "incremento_tarifa": d["incremento_tarifa"] + e["incremento_tarifa"],
              "precio_bolsa": d["precio_bolsa"] * e["precio_bolsa"],
              "impago_pct": min(d["impago_pct"] * e["impago"], 1.0)}
        r = evaluar(d2, sim, modelo, e["capex"], e["gen"])["ind"]
        filas.append({"Escenario": nombre, "VPN": r["vpn"], "TIR": r["tir"], "TIR inversionista": r["tir_inv"],
                      "Payback": r["payback"]})
    return pd.DataFrame(filas).set_index("Escenario")


# ------------------------------------------------------------------ Equilibrios (VPN = 0)
def _biseccion(fun, lo, hi, iters=40):
    flo, fhi = fun(lo), fun(hi)
    if flo * fhi > 0:
        return None
    for _ in range(iters):
        mid = (lo + hi) / 2
        fm = fun(mid)
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


def tarifa_ppa_minima(d: dict, sim: dict) -> float | None:
    """Tarifa PPA año 1 (COP/kWh) con la que el VPN de la empresa es cero."""
    proy = fin.proyeccion_energia({**d, "horizonte": max(int(d["horizonte"]), int(d["plazo_contrato"]))}, sim)

    def f(t1):
        d2 = dict(d)
        if d["ppa_tipo_tarifa"] == "Descuento sobre la tarifa de red":
            d2["ppa_descuento"] = 1 - t1 / d["cu"]
        else:
            d2["ppa_tarifa_fija"] = t1
        return evaluar(d2, sim, "PPA", proy=proy)["ind"]["vpn"]
    return _biseccion(f, 0.0, d["cu"] * 5)


def tasa_cuota_minima(d: dict, sim: dict) -> float | None:
    """Tasa efectiva anual de la cuota con la que el VPN de la empresa es cero."""
    proy = fin.proyeccion_energia({**d, "horizonte": max(int(d["horizonte"]), int(d["plazo_contrato"]))}, sim)
    return _biseccion(lambda t: evaluar({**d, "cuota_tasa_ea": t}, sim, "Cuota fija", proy=proy)["ind"]["vpn"],
                      0.0, 1.0)
