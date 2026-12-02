"""Página 2: matriz de consumo 7 días x 24 horas."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import consumo, estado, tarifas
from core.formato import cop, num

ss = st.session_state
d = ss.datos
st.title("🏠 Matriz de consumo")
st.caption("Semana típica del hogar en kWh por hora. Parte de un perfil promedio de Cali "
           "según el estrato; puedes editar cualquier celda o agregar cargas especiales.")

# ---------------- 1. Consumo objetivo ----------------
st.subheader("1. Consumo mensual objetivo")
sugerido = consumo.CONSUMO_POR_ESTRATO[d["estrato"]]
c1, c2, c3 = st.columns([2, 1, 1])
with c1:
    objetivo = estado.campo(st.number_input, "Consumo mensual del hogar (kWh/mes)",
                            "consumo_objetivo", min_value=10.0, step=5.0,
                            help=f"Promedio sugerido estrato {d['estrato']}: {sugerido} kWh/mes ⚠️. "
                                 "Lo ideal es usar el promedio de las últimas 6 facturas.")
with c2:
    st.write("")
    if st.button("Escalar matriz al objetivo", width="stretch",
                 help="Conserva la forma (y tus ediciones) y ajusta el total."):
        base = ss.matriz_base
        semanal_objetivo = objetivo / consumo.SEMANAS_POR_MES
        if base.values.sum() > 0:
            ss.matriz_base = (base / base.values.sum() * semanal_objetivo).round(3)
        else:
            ss.matriz_base = consumo.perfil_base(objetivo)
        ss.version_editor += 1
        st.rerun()
with c3:
    st.write("")
    if st.button("Restablecer perfil típico", width="stretch",
                 help="Borra tus ediciones y vuelve al perfil promedio de Cali."):
        ss.matriz_base = consumo.perfil_base(objetivo)
        ss.version_editor += 1
        st.rerun()

# ---------------- 2. Matriz editable ----------------
st.subheader("2. Perfil horario base (editable)")
st.caption("Filas = horas, columnas = días. Valores en kWh consumidos en esa hora.")
editada = st.data_editor(
    ss.matriz_base.T,
    key=f"editor_matriz_{ss.version_editor}",
    width="stretch",
    height=35 * 25 + 3,
    column_config={dia: st.column_config.NumberColumn(dia, min_value=0.0, step=0.01, format="%.3f")
                   for dia in consumo.DIAS},
)
ss.matriz_base = editada.T.astype(float).fillna(0.0)

# ---------------- 3. Cargas adicionales ----------------
st.subheader("3. Cargas adicionales")
st.caption("Equipos que no están en el perfil típico. Marca **Activa** para sumarlos. "
           "Si la hora fin es menor que la de inicio, la carga cruza la medianoche. "
           "'Uso (%)' = fracción del tiempo que el equipo trabaja a plena potencia.")
cargas = st.data_editor(
    ss.cargas,
    key=f"editor_cargas_{ss.version_editor}",
    num_rows="dynamic",
    width="stretch",
    column_config={
        "Activa": st.column_config.CheckboxColumn(default=True),
        "Carga": st.column_config.TextColumn(default="Nueva carga"),
        "Potencia (kW)": st.column_config.NumberColumn(min_value=0.0, step=0.1, default=1.0),
        "Hora inicio": st.column_config.NumberColumn(min_value=0, max_value=23, step=1, default=18),
        "Hora fin": st.column_config.NumberColumn(min_value=0, max_value=23, step=1, default=22),
        "Días": st.column_config.SelectboxColumn(options=consumo.OPCIONES_DIAS, default="Todos"),
        "Uso (%)": st.column_config.NumberColumn(min_value=0, max_value=100, step=5, default=100),
    },
)
ss.cargas = cargas

# ---------------- 4. Estacionalidad ----------------
with st.expander("4. Estacionalidad mensual (avanzado)"):
    st.caption("1,00 = mes promedio. Valores mayores significan más consumo ese mes (calor, vacaciones).")
    est_df = pd.DataFrame([d["estacionalidad"]], columns=consumo.MESES, index=["Factor"])
    est_edit = st.data_editor(
        est_df, key=f"editor_est_{ss.version_editor}", width="stretch",
        column_config={m: st.column_config.NumberColumn(m, min_value=0.0, max_value=3.0,
                                                        step=0.01, format="%.2f")
                       for m in consumo.MESES},
    )
    d["estacionalidad"] = [float(x) for x in est_edit.iloc[0].fillna(1.0).tolist()]
    if st.button("Restablecer estacionalidad"):
        d["estacionalidad"] = list(consumo.ESTACIONALIDAD_DEFECTO)
        ss.version_editor += 1
        st.rerun()

# ---------------- Resultados ----------------
total = estado.matriz_total()
mensual = consumo.consumo_mensual(total, d["estacionalidad"])
promedio_mes = mensual.mean()
anual = mensual.sum()
kw_tarifa = dict(cu=d["cu"], estrato=d["estrato"], subsistencia_kwh=d["subsistencia"],
                 subsidio=d["subsidio"], contribucion=d["contribucion"])
facturas = mensual.apply(lambda c: tarifas.factura_mensual(c, **kw_tarifa))

st.divider()
st.subheader("Resultados")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Consumo promedio", f"{num(promedio_mes)} kWh/mes",
          delta=f"{num(promedio_mes - objetivo)} vs objetivo" if abs(promedio_mes - objetivo) > 1 else None,
          delta_color="off")
c2.metric("Consumo anual", f"{num(anual)} kWh")
c3.metric("Pico horario", f"{num(total.values.max(), 2)} kWh/h")
c4.metric("Factura anual estimada", cop(facturas.sum()))

tab1, tab2, tab3 = st.tabs(["Mapa de calor", "Día típico", "Consumo por mes"])
with tab1:
    fig = px.imshow(total.T, aspect="auto", color_continuous_scale="YlOrRd",
                    labels=dict(x="Día", y="Hora", color="kWh"))
    fig.update_layout(height=600, margin=dict(t=20, b=20))
    st.plotly_chart(fig, width="stretch")
with tab2:
    fig = go.Figure()
    fig.add_scatter(x=consumo.HORAS, y=total.iloc[:5].mean(), name="Lunes a viernes", mode="lines+markers")
    fig.add_scatter(x=consumo.HORAS, y=total.iloc[5:].mean(), name="Fin de semana", mode="lines+markers")
    fig.update_layout(yaxis_title="kWh por hora", height=420, margin=dict(t=20, b=20),
                      legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
with tab3:
    tabla = pd.DataFrame({"Consumo (kWh)": mensual.round(1), "Factura (COP)": facturas.round(0)})
    fig = px.bar(tabla, y="Consumo (kWh)", text_auto=".0f")
    fig.update_layout(height=380, margin=dict(t=20, b=20), xaxis_title=None)
    st.plotly_chart(fig, width="stretch")
    st.dataframe(tabla.style.format({"Consumo (kWh)": lambda x: num(x, 1),
                                     "Factura (COP)": cop}), width="stretch")
