"""Página 1: datos del cliente, supuestos macro y tarifa."""

import streamlit as st

from core import consumo, tarifas
from core.estado import campo, campo_pct
from core.formato import cop, num

d = st.session_state.datos
st.title("📋 Proyecto y supuestos")
st.caption("Los valores marcados con ⚠️ son estimados: verifícalos con la factura del "
           "cliente o con fuentes oficiales antes de presentar el proyecto.")

# ---------------- Cliente ----------------
st.subheader("Cliente y predio")
c1, c2, c3 = st.columns(3)
with c1:
    campo(st.text_input, "Nombre del cliente", "cliente")
    campo(st.text_input, "Dirección", "direccion",
          help="Se usará en la página de radiación para ubicar el predio.")
with c2:
    campo(st.text_input, "Ciudad", "ciudad")
    estrato_previo = d["estrato"]
    estrato = campo(st.selectbox, "Estrato", "estrato", options=[1, 2, 3, 4, 5, 6])
with c3:
    campo(st.selectbox, "Operador de red", "operador", options=["Emcali", "Celsia", "Otro"])
    campo(st.selectbox, "Tipo de conexión", "conexion",
          options=["Monofásica", "Bifásica", "Trifásica"])

# Si cambia el estrato, se sugieren subsidio y consumo típicos y se regenera el perfil.
if estrato != estrato_previo:
    d["subsidio"] = tarifas.SUBSIDIO_DEFECTO[estrato]
    d["consumo_objetivo"] = float(consumo.CONSUMO_POR_ESTRATO[estrato])
    st.session_state.matriz_base = consumo.perfil_base(d["consumo_objetivo"])
    for k in ("w_subsidio", "w_consumo_objetivo"):
        st.session_state.pop(k, None)
    st.session_state.version_editor += 1
    st.rerun()

# ---------------- Macro ----------------
st.subheader("Supuestos macroeconómicos y de evaluación")
c1, c2, c3 = st.columns(3)
with c1:
    campo(st.number_input, "TRM (COP/USD) ⚠️", "trm", min_value=1000.0, step=50.0)
    campo_pct("IPC proyectado anual (%) ⚠️", "ipc", min_value=0.0, max_value=50.0)
with c2:
    campo_pct("Incremento anual de la tarifa de energía (%) ⚠️", "incremento_tarifa",
              min_value=0.0, max_value=50.0)
    campo_pct("Tasa de descuento / WACC de la empresa (%)", "wacc",
              min_value=0.0, max_value=60.0)
with c3:
    campo_pct("Impuesto de renta (%)", "renta", min_value=0.0, max_value=60.0)
    campo(st.number_input, "Plazo del contrato (años)", "plazo_contrato",
          min_value=1, max_value=25, step=1)
    campo(st.number_input, "Horizonte de evaluación (años)", "horizonte",
          min_value=1, max_value=30, step=1)

if d["horizonte"] < d["plazo_contrato"]:
    st.warning("El horizonte de evaluación es menor que el plazo del contrato.")

# ---------------- Tarifa ----------------
st.subheader(f"Tarifa de energía — {d['operador']}, estrato {d['estrato']}")
c1, c2, c3 = st.columns(3)
with c1:
    campo(st.number_input, "Costo unitario CU (COP/kWh) ⚠️", "cu", min_value=0.0, step=10.0,
          help="Aparece en la factura del cliente como 'Costo unitario' o 'CU'.")
with c2:
    campo(st.number_input, "Consumo de subsistencia (kWh/mes) ⚠️", "subsistencia",
          min_value=0.0, step=1.0)
with c3:
    if d["estrato"] <= 3:
        campo_pct("Subsidio sobre subsistencia (%) ⚠️", "subsidio", min_value=0.0, max_value=100.0)
    elif d["estrato"] >= 5:
        campo_pct("Contribución (%)", "contribucion", min_value=0.0, max_value=100.0)
    else:
        st.info("Estrato 4: paga la tarifa plena (sin subsidio ni contribución).")

# Vista rápida del impacto de la tarifa
from core.estado import matriz_total
consumo_ref = consumo.consumo_mensual(matriz_total(), d["estacionalidad"]).mean()
factura = tarifas.factura_mensual(consumo_ref, d["cu"], d["estrato"], d["subsistencia"],
                                  d["subsidio"], d["contribucion"])
c1, c2, c3 = st.columns(3)
c1.metric("Consumo de referencia", f"{num(consumo_ref)} kWh/mes")
c2.metric("Factura estimada de energía", cop(factura) + " /mes")
c3.metric("Tarifa efectiva", f"{cop(factura / consumo_ref if consumo_ref else 0)} /kWh")
st.caption("El consumo de referencia se ajusta en la página **2. Matriz de consumo**. "
           f"Promedio sugerido para estrato {d['estrato']} en Cali: "
           f"{consumo.CONSUMO_POR_ESTRATO[d['estrato']]} kWh/mes ⚠️.")
