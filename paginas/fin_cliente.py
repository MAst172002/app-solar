"""Página 6: perspectiva financiera del cliente (red vs. PPA vs. cuota fija)."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import equipos, financiero as fin, simulacion
from core.estado import campo, campo_pct, matriz_total
from core.formato import cop, num, pct

ss = st.session_state
d = ss.datos
st.title("👤 Perspectiva del cliente")
st.caption("¿Cuánto ahorra el hogar con cada modelo frente a seguir comprando toda la energía a la red? "
           "Valores en pesos corrientes de cada año.")

# ---------------- Parámetros ----------------
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**☀️ PPA (pago por kWh)**")
    campo(st.radio, "¿Qué energía paga el cliente?", "ppa_modo",
          options=["Solo energía autoconsumida", "Toda la energía generada"],
          help="Con 'toda la generada' el cliente también paga los kWh que se inyectan a la red "
               "(y recibe sus créditos en la factura).")
    campo(st.radio, "Tarifa", "ppa_tipo_tarifa",
          options=["Descuento sobre la tarifa de red", "Tarifa fija"])
    if d["ppa_tipo_tarifa"] == "Descuento sobre la tarifa de red":
        campo_pct("Descuento sobre el CU (%)", "ppa_descuento", min_value=-50.0, max_value=100.0,
                  help="La tarifa PPA sube cada año al mismo ritmo que la tarifa de red.")
    else:
        campo(st.number_input, "Tarifa PPA año 1 (COP/kWh)", "ppa_tarifa_fija", min_value=0.0, step=10.0,
              help="Se indexa al IPC cada año.")
    st.caption(f"Tarifa PPA año 1: **{cop(fin.tarifa_ppa_inicial(d))}/kWh** (red: {cop(d['cu'])}/kWh)")
with c2:
    st.markdown("**🏦 Cuota fija mensual**")
    campo_pct("Tasa efectiva anual (%)", "cuota_tasa_ea", min_value=0.0, max_value=60.0,
              help="Tasa con la que se calcula la cuota, como si fuera un crédito.")
    campo_pct("Margen sobre la inversión (%)", "cuota_margen", min_value=0.0, max_value=200.0,
              help="Monto base de la cuota = CAPEX × (1 + margen).")
    campo(st.checkbox, "Indexar la cuota al IPC cada año", "cuota_indexada")
with c3:
    st.markdown("**🔑 Opción de compra y cliente**")
    campo_pct(f"Valor residual al año {d['plazo_contrato']} (% del CAPEX)", "residual_pct",
              min_value=0.0, max_value=100.0)
    campo_pct("Tasa de descuento del cliente (%)", "tasa_cliente", min_value=0.0, max_value=50.0,
              help="Costo de oportunidad del hogar, para traer los ahorros a valor presente.")
    st.caption(f"Plazo del contrato: {d['plazo_contrato']} años · horizonte: {d['horizonte']} años "
               "(se cambian en 1. Proyecto).")

# ---------------- Cálculos ----------------
sim = simulacion.correr(d, matriz_total(), ss.radiacion)
capex = equipos.capex(d)["Valor (COP)"].sum()
H, plazo = int(d["horizonte"]), int(d["plazo_contrato"])
proy = fin.proyeccion_energia(d, sim)
costos = fin.costos_operacion(d, capex, H)
pagos = {"PPA": fin.pagos_ppa(d, proy), "Cuota fija": fin.pagos_cuota(d, capex, H)}
flujos = {m: fin.flujo_cliente(d, proy, pagos[m], costos, capex, compra=True) for m in fin.MODELOS}
flujos_sin_compra = {m: fin.flujo_cliente(d, proy, pagos[m], costos, capex, compra=False) for m in fin.MODELOS}
tc = d["tasa_cliente"]

# ---------------- Año 1 mes a mes ----------------
st.divider()
st.subheader("Primer año: ¿cuánto paga el cliente al mes?")
filas = {"Solo red": [proy.loc[1, "Factura sin sistema"] / 12, 0.0, 0.0]}
for m in fin.MODELOS:
    f = flujos_sin_compra[m].loc[1]
    filas[m] = [(f["Factura con sistema"] - f["Venta en bolsa"]) / 12,
                (f["Pago a la empresa"] + f["Excedentes cedidos a la empresa"]) / 12, 0.0]
tabla = pd.DataFrame(filas, index=["Factura de energía (neta)", "Pago a la empresa", "Total"]).T
tabla["Total"] = tabla["Factura de energía (neta)"] + tabla["Pago a la empresa"]
tabla["Ahorro mensual"] = tabla.loc["Solo red", "Total"] - tabla["Total"]
tabla["Ahorro %"] = tabla["Ahorro mensual"] / tabla.loc["Solo red", "Total"]
st.dataframe(tabla.style.format({c: cop for c in tabla.columns if c != "Ahorro %"} | {"Ahorro %": pct}),
             width="stretch")
st.caption("Factura neta = factura del operador de red con los créditos por permuta, menos la venta en bolsa. "
           f"Cuota fija: {cop(fin.cuota_mensual(d, capex))}/mes sobre un monto de {cop(fin.monto_cuota(d, capex))}.")

# ---------------- Indicadores por modelo ----------------
st.subheader("Ahorro del cliente")
cols = st.columns(2)
for col, m in zip(cols, fin.MODELOS):
    fc, fs = flujos[m], flujos_sin_compra[m]
    with col:
        st.markdown(f"**{m}**")
        a, b = st.columns(2)
        a.metric("Ahorro año 1", cop(fs.loc[1, "Ahorro"]))
        b.metric(f"Ahorro en {plazo} años", cop(fs.loc[:plazo, "Ahorro"].sum()))
        a.metric("VPN ahorro del contrato", cop(fin.vpn(tc, fs.loc[:plazo, "Ahorro"])),
                 help=f"Ahorros de los años 1 a {plazo} traídos a hoy al {pct(tc, 0)}.")
        b.metric(f"Ahorro en {H} años (con compra)", cop(fc["Ahorro"].sum()))
        negativos = (fs.loc[:plazo, "Ahorro"] < 0).sum()
        if negativos:
            st.warning(f"El cliente pierde dinero en {negativos} de los {plazo} años del contrato.")

# ---------------- Gráficas ----------------
tab1, tab2 = st.tabs(["Costo anual de energía", "Ahorro acumulado"])
anios = list(proy.index)
with tab1:
    fig = go.Figure()
    fig.add_scatter(x=anios, y=proy["Factura sin sistema"], name="Solo red", mode="lines",
                    line=dict(color="#7B68C8", width=3))
    colores = {"PPA": "#F2A900", "Cuota fija": "#2E9E5B"}
    for m in fin.MODELOS:
        fig.add_bar(x=anios, y=flujos[m]["Costo total con sistema"], name=m, marker_color=colores[m])
    fig.add_vline(x=plazo + 0.5, line_dash="dash", line_color="gray", annotation_text="fin del contrato")
    fig.update_layout(barmode="group", height=420, margin=dict(t=30, b=10), yaxis_title="COP/año",
                      xaxis_title="Año", legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Incluye la compra del sistema en el año {plazo} y, después, O&M y reemplazos a cargo del cliente.")
with tab2:
    fig = go.Figure()
    for m in fin.MODELOS:
        fig.add_scatter(x=anios, y=flujos[m]["Ahorro acumulado"], name=m, mode="lines+markers",
                        line=dict(color=colores[m], width=3))
    fig.add_hline(y=0, line_color="gray")
    fig.update_layout(height=400, margin=dict(t=30, b=10), yaxis_title="COP", xaxis_title="Año",
                      legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig, width="stretch")

# ---------------- Opción de compra ----------------
st.subheader(f"🔑 Opción de compra al año {plazo}")
cc = fin.conveniencia_compra(d, proy, costos, capex)
c1, c2, c3 = st.columns(3)
c1.metric("Precio de compra", cop(cc["precio"]))
c2.metric(f"Valor del sistema para el cliente", cop(cc["vpn_beneficio"]),
          help=f"VPN, en el año {plazo}, del ahorro de los {cc['anios_restantes']} años restantes, "
               "descontando O&M, seguro y reemplazos.")
c3.metric("Ganancia por comprar", cop(cc["vpn_beneficio"] - cc["precio"]))
if cc["anios_restantes"] == 0:
    st.info("El horizonte termina con el contrato: amplía el horizonte en 1. Proyecto para evaluar la compra.")
elif cc["conviene"]:
    st.success(f"Al cliente le conviene ejercer la opción: el sistema le vale {cop(cc['vpn_beneficio'])} "
               f"y lo compra por {cop(cc['precio'])}.")
else:
    st.warning("Al cliente no le conviene comprar el sistema con este valor residual.")

# ---------------- Punto de equilibrio ----------------
st.subheader("⚖️ ¿Con qué tarifa PPA el cliente ahorra lo mismo que con la cuota fija?")
objetivo = fin.vpn(tc, flujos_sin_compra["Cuota fija"].loc[:plazo, "Ahorro"])
eq = fin.tarifa_ppa_equivalente(d, proy, costos, capex, objetivo)
if eq is None:
    st.caption("No hay una tarifa PPA razonable que iguale el ahorro de la cuota fija con estos supuestos.")
else:
    rel = 1 - eq / d["cu"]
    relacion = (f"{pct(rel, 1)} de descuento sobre la red" if rel >= 0
                else f"{pct(-rel, 1)} por encima de la tarifa de red")
    texto = (f"Con una tarifa PPA de **{cop(eq)}/kWh** en el año 1 ({relacion}) el cliente ahorra lo mismo, "
             "en valor presente, que con la cuota fija. ")
    actual = fin.tarifa_ppa_inicial(d)
    texto += ("Tu tarifa actual es menor: **el PPA es más atractivo para el cliente**."
              if actual < eq else "Tu tarifa actual es mayor: **la cuota fija es más atractiva para el cliente**.")
    st.markdown(texto)

if d["tipo_sistema"] == "Híbrido con batería":
    st.info("La batería da respaldo ante cortes; ese beneficio no se monetiza aquí, pero es un argumento de venta.")

# ---------------- Detalle ----------------
fmt = lambda df: df.style.format(cop)
with st.expander("Ver flujo anual del cliente — PPA"):
    st.dataframe(fmt(flujos["PPA"]), width="stretch")
with st.expander("Ver flujo anual del cliente — Cuota fija"):
    st.dataframe(fmt(flujos["Cuota fija"]), width="stretch")
with st.expander("Ver tabla de amortización de la cuota fija"):
    am = fin.amortizacion(d, capex)
    st.dataframe(am.style.format(cop), width="stretch", height=320)
with st.expander("Ver proyección energética año a año"):
    vista = proy.copy()
    st.dataframe(vista.style.format({c: (cop if c in ("CU", "Precio bolsa") or c.startswith(("Factura", "Valor"))
                                         else num) for c in vista.columns}), width="stretch")
