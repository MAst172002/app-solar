"""Página 5: generación, balance energético y excedentes inyectados a la red."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import balance, simulacion
from core.consumo import MESES
from core.estado import campo, campo_pct, matriz_total
from core.formato import cop, num, pct

ss = st.session_state
d = ss.datos
st.title("⚡ Generación y balance energético")

if ss.radiacion["fecha"] is None:
    st.info("Se está usando el perfil típico de Cali. Para resultados del predio, consulta la radiación "
            "en **3. Radiación solar**.")

with st.spinner("Simulando..."):
    sim = simulacion.correr(d, matriz_total(), ss.radiacion)
r, bal = sim["res"], sim["bal"]
st.caption(f"Año 1 · {num(r['kwp'], 2)} kWp · {d['tipo_sistema']} · radiación: {ss.radiacion['fuente']}")

# ---------------- Indicadores ----------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Generación anual", f"{num(r['generacion'])} kWh")
c2.metric("Rendimiento (kWh/kWp)", num(r["rendimiento"]),
          help="Energía anual por cada kWp instalado. En Cali suele estar entre 1.200 y 1.500.")
c3.metric("Performance ratio", pct(r["pr"]), help="Energía real / energía teórica sobre el plano de los paneles.")
c4.metric("Cobertura del consumo", pct(r["generacion"] / r["consumo"] if r["consumo"] else 0, 0))
c1, c2, c3, c4 = st.columns(4)
c1.metric("Autoconsumo", pct(r["pct_autoconsumo"]), help="% de la generación que usa el propio hogar.")
c2.metric("Autosuficiencia", pct(r["autosuficiencia"]), help="% del consumo cubierto por el sistema.")
c3.metric("Inyectado a la red", f"{num(r['excedentes'])} kWh", delta=f"{pct(r['pct_inyectado'], 0)} de lo generado",
          delta_color="off")
c4.metric("Comprado a la red", f"{num(r['importacion'])} kWh")

# ---------------- Tablas 7 x 24 ----------------
st.subheader("Tablas horarias: días de la semana × horas")
c1, c2 = st.columns([1, 2])
with c1:
    opciones = ["Promedio del año"] + MESES
    mes_sel = st.selectbox("Mes", opciones)
mes = None if mes_sel == opciones[0] else MESES.index(mes_sel)
with c2:
    variable = st.radio("Variable", balance.VARIABLES, horizontal=True, index=3)
tabla = balance.tabla_7x24(bal, variable, mes)
escala = {"Generación": "YlOrRd", "Consumo": "Blues", "Autoconsumo": "Greens",
          "Excedentes": "Oranges", "Importación": "Purples"}[variable]
fig = go.Figure(go.Heatmap(z=tabla.values, x=tabla.columns, y=tabla.index, colorscale=escala,
                           text=np.round(tabla.values, 2), texttemplate="%{text}", textfont={"size": 9},
                           colorbar=dict(title="kWh")))
fig.update_layout(height=330, margin=dict(t=10, b=10), yaxis=dict(autorange="reversed"))
st.plotly_chart(fig, width="stretch")
dia_total = tabla.sum(axis=1)
st.caption(f"{variable} en kWh por hora. Total diario: entre semana {num(dia_total.iloc[:5].mean(), 2)} kWh · "
           f"fin de semana {num(dia_total.iloc[5:].mean(), 2)} kWh.")
with st.expander("Ver las 5 tablas en números"):
    for v in balance.VARIABLES:
        st.markdown(f"**{v} (kWh)**")
        st.dataframe(balance.tabla_7x24(bal, v, mes).round(3), width="stretch")

# ---------------- Perfil diario ----------------
st.subheader("Día típico: generación vs. consumo")
tipo = st.radio("Día", ["Lunes a viernes", "Sábado y domingo"], horizontal=True)
filas = slice(0, 5) if tipo == "Lunes a viernes" else slice(5, 7)
perfil = {v: balance.tabla_7x24(bal, v, mes).iloc[filas].mean() for v in balance.VARIABLES}
horas = list(perfil["Generación"].index)
fig = go.Figure()
fig.add_bar(x=horas, y=perfil["Autoconsumo"], name="Autoconsumo", marker_color="#2E9E5B")
fig.add_bar(x=horas, y=perfil["Excedentes"], name="Excedentes a la red", marker_color="#F2A900")
fig.add_bar(x=horas, y=-perfil["Importación"], name="Comprado a la red", marker_color="#7B68C8")
fig.add_scatter(x=horas, y=perfil["Consumo"], name="Consumo", mode="lines+markers", line=dict(color="#1f3b73", width=3))
fig.update_layout(barmode="relative", height=420, margin=dict(t=10, b=10), yaxis_title="kWh por hora",
                  legend=dict(orientation="h", y=1.12))
st.plotly_chart(fig, width="stretch")
st.caption("Barras positivas: uso de la energía solar. Barras negativas: energía comprada a la red.")

# ---------------- Balance mensual ----------------
st.subheader("Balance mensual")
mensual = bal.mensual
fig = go.Figure()
fig.add_bar(x=MESES, y=mensual["Autoconsumo"], name="Autoconsumo", marker_color="#2E9E5B")
fig.add_bar(x=MESES, y=mensual["Excedentes"], name="Excedentes", marker_color="#F2A900")
fig.add_scatter(x=MESES, y=mensual["Consumo"], name="Consumo", mode="lines+markers", line=dict(color="#1f3b73", width=3))
fig.update_layout(barmode="stack", height=380, margin=dict(t=10, b=10), yaxis_title="kWh/mes",
                  legend=dict(orientation="h", y=1.12))
st.plotly_chart(fig, width="stretch")

# ---------------- Excedentes CREG 174 ----------------
st.subheader("💡 Excedentes inyectados a la red (CREG 174 de 2021)")
st.caption("Liquidación mensual: los excedentes hasta el valor de la energía importada se cruzan como "
           "créditos (permuta) a CU menos comercialización; el resto se vende a precio de bolsa.")
c1, c2, c3 = st.columns(3)
with c1:
    campo(st.number_input, "Componente de comercialización C (COP/kWh) ⚠️", "comercializacion",
          min_value=0.0, step=5.0, help="Aparece en el desglose del CU de la factura.")
with c2:
    campo(st.number_input, "Precio de bolsa promedio (COP/kWh) ⚠️", "precio_bolsa", min_value=0.0, step=10.0,
          help="Consulta el histórico en XM (Sinergox). Es muy volátil: úsalo en los escenarios de sensibilidad.")
with c3:
    campo_pct("% del valor de excedentes para la empresa", "pct_excedentes_empresa", min_value=0.0, max_value=100.0,
              help="Según el contrato: 0 % = todo el beneficio queda en la factura del cliente.")
sim = simulacion.correr(d, matriz_total(), ss.radiacion)   # recalcula con los parámetros nuevos
r, val = sim["res"], sim["val"]
total_exc = r["valor_permuta"] + r["valor_bolsa"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Permuta (créditos)", f"{num(r['permuta_kwh'])} kWh", delta=cop(r["valor_permuta"]), delta_color="off")
c2.metric("Venta en bolsa", f"{num(r['bolsa_kwh'])} kWh", delta=cop(r["valor_bolsa"]), delta_color="off")
c3.metric("Valor total excedentes", cop(total_exc),
          delta=f"Empresa: {cop(total_exc * d['pct_excedentes_empresa'])}", delta_color="off")
c4.metric("Valor por kWh inyectado", cop(total_exc / r["excedentes"] if r["excedentes"] else 0))

st.markdown("**Factura del cliente (año 1)**")
c1, c2, c3 = st.columns(3)
c1.metric("Sin sistema", cop(r["factura_sin"]))
c2.metric("Con sistema", cop(r["factura_con"]), help="Energía comprada a la red menos los créditos por permuta.")
beneficio = r["factura_sin"] - r["factura_con"] + r["valor_bolsa"]
c3.metric("Beneficio energético total", cop(beneficio),
          help="Ahorro en factura (autoconsumo + permuta) + venta en bolsa. Es el valor que genera el "
               "sistema; en las páginas financieras se reparte entre cliente y empresa.")

with st.expander("Ver liquidación mes a mes"):
    cols = ["Consumo", "Generación", "Autoconsumo", "Importación", "Excedentes", "Permuta (kWh)",
            "Venta en bolsa (kWh)", "Valor permuta", "Valor venta bolsa", "Factura sin sistema", "Factura con sistema"]
    vista = val[cols].copy()
    vista.loc["Total"] = vista.sum()
    fmt = {c: (cop if c.startswith(("Valor", "Factura")) else (lambda x: num(x, 1))) for c in cols}
    st.dataframe(vista.style.format(fmt), width="stretch")

# ---------------- Sobredimensionamiento ----------------
st.subheader("📈 ¿Conviene sobredimensionar?")
st.caption("Evalúa el mismo hogar con más o menos paneles (el inversor se escala igual). "
           "El retorno simple = (valor anual − O&M y seguro) / inversión. Es un indicador preliminar; "
           "la rentabilidad completa (TIR, VPN) se calcula en las páginas financieras.")
factores = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0]
barrido = simulacion.barrido_tamano(d, matriz_total(), ss.radiacion, factores)
barrido = barrido.drop_duplicates("Paneles")
fig = go.Figure()
fig.add_bar(x=barrido["kWp"], y=barrido["Excedentes (kWh)"], name="Excedentes (kWh/año)",
            marker_color="#F2A900", yaxis="y")
fig.add_scatter(x=barrido["kWp"], y=barrido["Retorno simple"] * 100, name="Retorno simple (%)",
                mode="lines+markers", line=dict(color="#1f3b73", width=3), yaxis="y2")
fig.add_vline(x=r["kwp"], line_dash="dash", line_color="gray", annotation_text="actual")
fig.update_layout(height=400, margin=dict(t=30, b=10), xaxis_title="kWp instalados",
                  yaxis=dict(title="kWh/año"), yaxis2=dict(title="Retorno simple %", overlaying="y", side="right"),
                  legend=dict(orientation="h", y=1.15))
st.plotly_chart(fig, width="stretch")
mejor = barrido.loc[barrido["Retorno simple"].idxmax()]
st.caption(f"Con los supuestos actuales, el mayor retorno simple ({pct(mejor['Retorno simple'])}) se logra con "
           f"{int(mejor['Paneles'])} paneles ({num(mejor['kWp'], 2)} kWp). Cada kWh vendido en bolsa vale "
           f"{cop(d['precio_bolsa'])}, frente a {cop(d['cu'])} de un kWh autoconsumido: por eso sobredimensionar "
           "solo conviene si el precio de bolsa es alto.")
vista = barrido.copy()
st.dataframe(vista.style.format({
    "kWp": lambda x: num(x, 2), "Cobertura": lambda x: pct(x, 0), "Generación (kWh)": num,
    "Excedentes (kWh)": num, "Venta en bolsa (kWh)": num, "% autoconsumo": lambda x: pct(x, 0),
    "Valor anual (COP)": cop, "CAPEX (COP)": cop, "Retorno simple": pct, "Valor por kWh generado": cop,
}), width="stretch", hide_index=True)
