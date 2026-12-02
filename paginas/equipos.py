"""Página 4: paneles, inversor, batería y costos de inversión."""

import plotly.express as px
import streamlit as st

from core import consumo, equipos, radiacion
from core.estado import campo, campo_pct, matriz_total
from core.formato import cop, num

ss = st.session_state
d = ss.datos
st.title("🔧 Equipos")
st.caption("Configuración técnica del sistema y su costo. Los precios marcados con ⚠️ son "
           "referencias: reemplázalos por la cotización de tu proveedor.")

consumo_anual = consumo.consumo_mensual(matriz_total(), d["estacionalidad"]).sum()
hsp_prom = radiacion.hsp_mensual(ss.radiacion["ghi"]).mean()

# ---------------- Tipo de sistema ----------------
st.subheader("Tipo de sistema")
campo(st.radio, "Configuración", "tipo_sistema",
      options=["On-grid sin batería", "Híbrido con batería"], horizontal=True,
      help="Híbrido: la batería se reserva para respaldo ante cortes de energía.")
hibrido = d["tipo_sistema"] == "Híbrido con batería"

# ---------------- Paneles ----------------
st.subheader("☀️ Paneles solares")
c1, c2, c3, c4 = st.columns(4)
with c1:
    campo(st.text_input, "Marca / modelo", "panel_marca")
    campo(st.number_input, "Potencia por panel (Wp)", "panel_wp", min_value=50.0, max_value=1000.0, step=5.0)
with c2:
    campo_pct("Eficiencia del panel (%)", "panel_eficiencia", min_value=5.0, max_value=30.0)
    campo_pct("Coef. de temperatura (%/°C)", "panel_coef_temp", min_value=-1.0, max_value=0.0,
              help="Pérdida de potencia por cada °C sobre 25 °C. Típico: -0,30 a -0,40 %/°C.")
with c3:
    campo_pct("Degradación año 1 (%)", "panel_degr_1", min_value=0.0, max_value=10.0)
    campo_pct("Degradación anual (%)", "panel_degr_anual", min_value=0.0, max_value=3.0)
with c4:
    campo(st.number_input, "Precio (USD/Wp) ⚠️", "panel_usd_wp", min_value=0.0, step=0.01, format="%.3f")
    campo(st.number_input, "NOCT (°C)", "panel_noct", min_value=30.0, max_value=60.0, step=1.0,
          help="Temperatura nominal de operación de la celda (hoja técnica).")

st.markdown("**Tamaño del arreglo**")
c1, c2, c3 = st.columns([1, 1, 2])
with c1:
    campo(st.number_input, "Número de paneles", "n_paneles", min_value=1, max_value=200, step=1)
with c2:
    cobertura = st.slider("Cobertura objetivo del consumo", 50, 200, 100, 10, format="%d%%",
                          help="Más de 100 % = sobredimensionar para vender excedentes a la red.")
sugeridos = equipos.paneles_sugeridos(consumo_anual, hsp_prom, d["panel_wp"], cobertura / 100)
with c3:
    st.write("")
    if st.button(f"Usar sugerencia: {sugeridos} paneles ({num(sugeridos * d['panel_wp'] / 1000, 2)} kWp)",
                 width="stretch"):
        d["n_paneles"] = int(sugeridos)
        ss.pop("w_n_paneles", None)
        st.rerun()
kwp = equipos.potencia_kwp(d["n_paneles"], d["panel_wp"])
area = kwp / d["panel_eficiencia"] if d["panel_eficiencia"] else 0
st.caption(f"Sugerencia basada en {num(consumo_anual)} kWh/año de consumo y {num(hsp_prom, 2)} HSP "
           f"con un rendimiento global típico del 78 %. Área aproximada de paneles: {num(area, 1)} m².")

c1, c2 = st.columns(2)
with c1:
    campo(st.number_input, "Inclinación (°)", "inclinacion", min_value=0.0, max_value=60.0, step=1.0,
          help="En Cali (latitud ~3°) se recomiendan 10–15° para que la lluvia limpie los paneles.")
with c2:
    campo(st.number_input, "Azimut (°)", "azimut", min_value=0.0, max_value=360.0, step=5.0,
          help="Orientación: 180° = hacia el sur, 90° = oriente, 270° = occidente.")

with st.expander("Pérdidas del sistema"):
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        campo_pct("Suciedad (%)", "perd_suciedad", min_value=0.0, max_value=20.0)
    with c2:
        campo_pct("Cableado (%)", "perd_cableado", min_value=0.0, max_value=10.0)
    with c3:
        campo_pct("Mismatch (%)", "perd_mismatch", min_value=0.0, max_value=10.0)
    with c4:
        campo_pct("Sombras (%)", "perd_sombras", min_value=0.0, max_value=50.0)
    with c5:
        campo_pct("Disponibilidad (%)", "perd_disponibilidad", min_value=0.0, max_value=10.0)
    st.caption(f"Rendimiento después de estas pérdidas: {num(equipos.factor_perdidas(d) * 100, 1)} % "
               "(las pérdidas por temperatura e inversor se calculan aparte en la simulación).")

# ---------------- Inversor ----------------
st.subheader("🔌 Inversor")
c1, c2, c3, c4 = st.columns(4)
with c1:
    campo(st.number_input, "Potencia AC (kW)", "inv_kw", min_value=0.5, max_value=100.0, step=0.5)
with c2:
    campo_pct("Eficiencia (%)", "inv_eficiencia", min_value=80.0, max_value=100.0)
with c3:
    campo(st.number_input, "Precio inversor on-grid (USD) ⚠️", "inv_usd", min_value=0.0, step=50.0)
with c4:
    campo(st.number_input, "Año de reemplazo", "inv_anio_reemplazo", min_value=1, max_value=30, step=1)
relacion = kwp / d["inv_kw"] if d["inv_kw"] else 0
msg = f"Relación DC/AC: {num(relacion, 2)} ({num(kwp, 2)} kWp / {num(d['inv_kw'], 1)} kW)."
if relacion > 1.3:
    st.warning(msg + " Muy alta: el inversor recortará generación al mediodía.")
elif relacion < 0.8:
    st.warning(msg + " Baja: el inversor está sobredimensionado (sobrecosto).")
else:
    st.caption(msg + " ✅ Rango adecuado (0,8–1,3).")

# ---------------- Batería ----------------
if hibrido:
    st.subheader("🔋 Batería (respaldo ante cortes)")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        campo(st.number_input, "Cargas críticas (kW)", "bat_cargas_criticas_kw", min_value=0.1, step=0.1,
              help="Lo que debe seguir funcionando en un corte: nevera, luces, router, TV.")
        campo(st.number_input, "Autonomía deseada (horas)", "bat_autonomia_h", min_value=0.5, step=0.5)
    with c2:
        campo_pct("Profundidad de descarga DoD (%)", "bat_dod", min_value=10.0, max_value=100.0)
        campo_pct("Eficiencia ida y vuelta (%)", "bat_eficiencia", min_value=50.0, max_value=100.0)
    with c3:
        campo(st.number_input, "Capacidad nominal (kWh)", "bat_kwh", min_value=0.5, step=0.5)
        campo(st.number_input, "Precio (USD/kWh) ⚠️", "bat_usd_kwh", min_value=0.0, step=10.0)
    with c4:
        campo(st.number_input, "Año de reemplazo", "bat_anio_reemplazo", min_value=1, max_value=30, step=1)
        campo(st.number_input, "Sobrecosto inversor híbrido (USD) ⚠️", "inv_hibrido_usd_extra",
              min_value=0.0, step=50.0)
    minima = equipos.bateria_sugerida(d["bat_cargas_criticas_kw"], d["bat_autonomia_h"],
                                      d["bat_dod"], d["bat_eficiencia"])
    if d["bat_kwh"] < minima:
        st.warning(f"Capacidad insuficiente: para {num(d['bat_cargas_criticas_kw'], 1)} kW durante "
                   f"{num(d['bat_autonomia_h'], 1)} h necesitas al menos **{num(minima, 1)} kWh**.")
    else:
        st.caption(f"✅ Capacidad mínima requerida: {num(minima, 1)} kWh. "
                   f"Autonomía real: {num(d['bat_kwh'] * d['bat_dod'] * d['bat_eficiencia'] / d['bat_cargas_criticas_kw'], 1)} h.")
    campo_pct("% de la batería disponible para autoconsumo diario", "bat_pct_autoconsumo",
              min_value=0.0, max_value=100.0,
              help="0 % = reservada solo para cortes. Un % mayor guarda excedentes del día para la noche.")

# ---------------- Otros costos ----------------
st.subheader("💰 Otros costos")
c1, c2, c3 = st.columns(3)
with c1:
    campo(st.number_input, "Estructura (COP/kWp) ⚠️", "estructura_cop_kwp", min_value=0.0, step=10_000.0, format="%.0f")
    campo(st.number_input, "Cableado y protecciones (COP/kWp) ⚠️", "bos_cop_kwp", min_value=0.0, step=10_000.0, format="%.0f")
    campo(st.number_input, "Medidor bidireccional (COP) ⚠️", "medidor_cop", min_value=0.0, step=50_000.0, format="%.0f")
with c2:
    campo(st.number_input, "Mano de obra (COP/kWp) ⚠️", "mano_obra_cop_kwp", min_value=0.0, step=10_000.0, format="%.0f")
    campo(st.number_input, "Ingeniería y trámites (COP) ⚠️", "ingenieria_cop", min_value=0.0, step=100_000.0, format="%.0f")
    campo_pct("Imprevistos (%)", "imprevistos", min_value=0.0, max_value=50.0)
with c3:
    campo_pct("IVA sobre equipos (%)", "iva_equipos", min_value=0.0, max_value=19.0,
              help="0 % si aplica la exclusión de IVA de la Ley 1715 (requiere certificación UPME).")
    campo(st.number_input, "O&M anual (COP/kWp)", "om_cop_kwp", min_value=0.0, step=5_000.0, format="%.0f")
    campo_pct("Seguro anual (% del CAPEX)", "seguro", min_value=0.0, max_value=5.0)

# ---------------- Resumen CAPEX ----------------
tabla = equipos.capex(d)
total = tabla["Valor (COP)"].sum()
st.divider()
st.subheader("Resumen de la inversión (CAPEX)")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Potencia instalada", f"{num(kwp, 2)} kWp")
c2.metric("Inversión total", cop(total))
c3.metric("En dólares", f"USD {num(total / d['trm'])}")
c4.metric("Costo por kWp", cop(total / kwp if kwp else 0))
c1, c2 = st.columns([3, 2])
with c1:
    vista = tabla.copy()
    vista["%"] = vista["Valor (COP)"] / total * 100
    st.dataframe(vista.style.format({"Valor (COP)": cop, "%": lambda x: f"{num(x, 1)} %"}),
                 width="stretch", hide_index=True)
    st.caption(f"Costo operativo año 1 (O&M + seguro): {cop(equipos.opex_anual(d, total))}")
with c2:
    fig = px.pie(tabla, values="Valor (COP)", names="Concepto", hole=0.5)
    fig.update_traces(textinfo="percent")
    fig.update_layout(height=340, margin=dict(t=10, b=10), showlegend=False)
    st.plotly_chart(fig, width="stretch")
