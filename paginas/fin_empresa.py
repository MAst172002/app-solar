"""Página 7: perspectiva de la empresa (dueña del sistema)."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import empresa, financiero as fin, simulacion
from core.estado import campo, campo_pct, matriz_total
from core.formato import cop, num, pct

ss = st.session_state
d = ss.datos
st.title("🏢 Perspectiva de la empresa")
st.caption(f"Tu empresa invierte en el sistema, lo opera {d['plazo_contrato']} años cobrando al cliente y al final "
           "se lo vende por el valor residual. ¿Cuánto rinde esa inversión?")

# ---------------- Parámetros ----------------
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**🏦 Financiación de la empresa**")
    campo_pct("Deuda bancaria (% del CAPEX)", "deuda_pct", min_value=0.0, max_value=100.0)
    campo_pct("Tasa de la deuda (% EA) ⚠️", "deuda_tasa", min_value=0.0, max_value=60.0)
    campo(st.number_input, "Plazo de la deuda (años)", "deuda_plazo", min_value=1, max_value=20, step=1)
    campo_pct("Rentabilidad exigida al capital propio Ke (%)", "ke", min_value=0.0, max_value=80.0)
    st.caption(f"WACC del proyecto: {pct(d['wacc'])} · renta: {pct(d['renta'], 0)} (se cambian en 1. Proyecto).")
with c2:
    st.markdown("**📜 Ley 1715 de 2014 / Ley 2099 de 2021**")
    campo(st.checkbox, "Deducción del 50 % de la inversión en renta", "ley1715_deduccion",
          help="Requiere certificación de la UPME. ⚠️ verificar límites vigentes con el contador.")
    campo(st.checkbox, "Depreciación acelerada (33,3 % anual)", "ley1715_dep_acelerada")
    if not d["ley1715_dep_acelerada"]:
        campo(st.number_input, "Vida útil fiscal (años)", "vida_depreciacion", min_value=1, max_value=30, step=1)
    campo(st.checkbox, "La empresa tiene otras rentas para usar los beneficios de inmediato", "beneficios_inmediatos",
          help="Si la empresa solo tiene este proyecto, la deducción se limita al 50 % de la renta de cada año "
               "y las pérdidas se arrastran.")
    st.caption(f"Exclusión de IVA y arancel: se reflejan en el CAPEX (IVA sobre equipos = {pct(d['iva_equipos'], 0)} "
               "en 4. Equipos).")
with c3:
    st.markdown("**⚠️ Riesgo y operación**")
    campo_pct("Impago (% de ingresos no recaudados)", "impago_pct", min_value=0.0, max_value=100.0)
    campo_pct("Cobranza y administración (% de ingresos)", "cobranza_pct", min_value=0.0, max_value=50.0)
    campo(st.checkbox, f"El cliente compra el sistema en el año {d['plazo_contrato']}", "incluir_venta_residual")
    st.caption(f"Excedentes para la empresa: {pct(d['pct_excedentes_empresa'], 0)} (se cambia en 5. Generación).")

# ---------------- Cálculos ----------------
with st.spinner("Calculando flujos..."):
    sim = simulacion.correr(d, matriz_total(), ss.radiacion)
    res = {m: empresa.evaluar(d, sim, m) for m in fin.MODELOS}

# ---------------- Comparación ----------------
st.divider()
st.subheader("PPA vs. cuota fija para tu empresa")
fmt_tir = lambda v: "—" if v is None else pct(v)
fmt_pb = lambda v: "No recupera" if v is None else f"{num(v, 1)} años"
filas = {}
for m in fin.MODELOS:
    i = res[m]["ind"]
    filas[m] = {
        "VPN proyecto (al WACC)": cop(i["vpn"]), "TIR proyecto": fmt_tir(i["tir"]),
        "VPN inversionista (al Ke)": cop(i["vpn_inv"]), "TIR inversionista": fmt_tir(i["tir_inv"]),
        "Payback simple": fmt_pb(i["payback"]), "Payback descontado": fmt_pb(i["payback_desc"]),
        "DSCR mínimo": "—" if i["dscr_min"] is None else num(i["dscr_min"], 2),
        "Índice de rentabilidad": num(i["indice_rentabilidad"], 2),
        "Ingresos del contrato": cop(i["ingresos_total"]), "Ingreso año 1 por kWp": cop(i["ingreso_kwp_anual"]),
        "Margen EBITDA": pct(i["margen_ebitda"]),
    }
st.dataframe(pd.DataFrame(filas), width="stretch")
i_ppa, i_cuota = res["PPA"]["ind"], res["Cuota fija"]["ind"]
mejor = max(fin.MODELOS, key=lambda m: res[m]["ind"]["vpn"])
if max(i_ppa["vpn"], i_cuota["vpn"]) < 0:
    st.error("Con estos supuestos **ningún modelo crea valor** para la empresa (VPN negativo en ambos).")
else:
    st.success(f"Con estos supuestos, **{mejor}** crea más valor para tu empresa "
               f"(VPN {cop(res[mejor]['ind']['vpn'])}).")
lcoe = i_ppa["lcoe"]
st.caption(f"LCOE (costo nivelado de la energía del sistema en {d['horizonte']} años): **{cop(lcoe)}/kWh** "
           f"frente a una tarifa de red de {cop(d['cu'])}/kWh. Índice de rentabilidad = VPN de los flujos / inversión.")

# ---------------- Equilibrios ----------------
st.subheader("🎯 ¿Cuánto debo cobrar como mínimo?")
c1, c2 = st.columns(2)
t_min = empresa.tarifa_ppa_minima(d, sim)
tasa_min = empresa.tasa_cuota_minima(d, sim)
with c1:
    if t_min is None:
        st.metric("Tarifa PPA mínima (VPN = 0)", "Fuera de rango")
    else:
        st.metric("Tarifa PPA mínima (VPN = 0)", f"{cop(t_min)}/kWh",
                  delta=f"{pct(t_min / d['cu'], 0)} de la tarifa de red", delta_color="off")
        st.caption(f"Tarifa actual: {cop(fin.tarifa_ppa_inicial(d))}/kWh · "
                   f"base de cobro: {d['ppa_modo'].lower()}.")
with c2:
    if tasa_min is None:
        st.metric("Tasa mínima de la cuota fija (VPN = 0)", "Fuera de rango")
    else:
        capex = i_cuota["capex"]
        cuota_min = fin.cuota_mensual({**d, "cuota_tasa_ea": tasa_min}, capex)
        st.metric("Tasa mínima de la cuota fija (VPN = 0)", f"{pct(tasa_min)} EA",
                  delta=f"Cuota de {cop(cuota_min)}/mes", delta_color="off")
        st.caption(f"Tasa actual: {pct(d['cuota_tasa_ea'])} EA → cuota de {cop(fin.cuota_mensual(d, capex))}/mes.")

# ---------------- Detalle de un modelo ----------------
st.divider()
modelo = st.radio("Ver el detalle de:", fin.MODELOS, horizontal=True)
r = res[modelo]
fl, ind = r["flujo"], r["ind"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("VPN proyecto", cop(ind["vpn"]))
c2.metric("TIR proyecto", fmt_tir(ind["tir"]), delta=f"WACC {pct(d['wacc'])}", delta_color="off")
c3.metric("TIR inversionista", fmt_tir(ind["tir_inv"]), delta=f"Ke {pct(d['ke'])}", delta_color="off")
c4.metric("Payback", fmt_pb(ind["payback"]))

tab1, tab2, tab3 = st.tabs(["Flujo de caja", "Cobertura de deuda (DSCR)", "Tabla completa"])
anios = list(fl.index)
with tab1:
    fig = go.Figure()
    fig.add_bar(x=anios, y=fl["Flujo de caja libre proyecto"], name="Flujo de caja libre",
                marker_color=["#C0392B" if v < 0 else "#2E9E5B" for v in fl["Flujo de caja libre proyecto"]])
    fig.add_scatter(x=anios, y=fl["Flujo acumulado proyecto"], name="Acumulado", mode="lines+markers",
                    line=dict(color="#1f3b73", width=3))
    fig.add_hline(y=0, line_color="gray")
    fig.update_layout(height=400, margin=dict(t=30, b=10), yaxis_title="COP", xaxis_title="Año",
                      legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig, width="stretch")
with tab2:
    dscr = fl["DSCR"].dropna()
    if dscr.empty:
        st.info("Sin deuda bancaria: no aplica.")
    else:
        fig = go.Figure(go.Bar(x=list(dscr.index), y=dscr.values,
                               marker_color=["#C0392B" if v < 1.2 else "#2E9E5B" for v in dscr.values],
                               text=[num(v, 2) for v in dscr.values], textposition="outside"))
        fig.add_hline(y=1.2, line_dash="dash", line_color="#C0392B", annotation_text="mínimo bancario 1,2")
        fig.update_layout(height=360, margin=dict(t=30, b=10), yaxis_title="DSCR", xaxis_title="Año")
        st.plotly_chart(fig, width="stretch")
        bajos = (dscr < 1.2).sum()
        if bajos:
            st.warning(f"En {bajos} año(s) el flujo no cubre 1,2 veces el servicio de la deuda: un banco "
                       "pediría más plazo, menos deuda o un periodo de gracia.")
with tab3:
    st.dataframe(fl.T.style.format(lambda v: num(v, 2) if abs(v) < 100 else cop(v), na_rep="—"),
                 width="stretch")

# ---------------- Sensibilidad ----------------
st.subheader(f"🌪️ Sensibilidad del VPN — {modelo}")
variacion = st.slider("Variación de cada variable", 5, 40, 20, 5, format="±%d%%")
with st.spinner("Calculando sensibilidad..."):
    tor, base = empresa.tornado(d, sim, modelo, variacion / 100)
fig = go.Figure()
fig.add_bar(y=tor["Variable"], x=tor["Bajo"], name=f"−{variacion} %", orientation="h", marker_color="#7B68C8")
fig.add_bar(y=tor["Variable"], x=tor["Alto"], name=f"+{variacion} %", orientation="h", marker_color="#F2A900")
fig.update_layout(barmode="overlay", height=360, margin=dict(t=30, b=10),
                  xaxis_title=f"Cambio en el VPN (COP) sobre la base de {cop(base)}",
                  legend=dict(orientation="h", y=1.15))
st.plotly_chart(fig, width="stretch")
st.caption("Las barras más largas son las variables que más riesgo le meten al negocio. "
           "En la cuota fija, la tarifa de red y la generación no afectan a la empresa (el riesgo lo asume el cliente).")

st.subheader("🎲 Escenarios")
esc = empresa.escenarios(d, sim, modelo)
st.dataframe(esc.style.format({"VPN": cop, "TIR": fmt_tir, "TIR inversionista": fmt_tir, "Payback": fmt_pb}),
             width="stretch")
st.caption("Pesimista: −10 % generación, +10 % CAPEX, tarifa de red sube 2 pp menos al año, bolsa −30 %, "
           "impago ×2,5. Optimista: +5 % generación, −5 % CAPEX, tarifa +1 pp, bolsa +30 %, impago ×0,5.")
