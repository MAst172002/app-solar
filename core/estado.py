"""Estado compartido entre páginas y guardado/carga de proyectos en JSON."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from core import consumo, tarifas

VERSION_ARCHIVO = 1


def datos_defecto() -> dict:
    """Supuestos iniciales de un proyecto nuevo en Cali. ⚠️ verificar valores marcados."""
    estrato = 3
    return {
        # Cliente
        "cliente": "",
        "direccion": "",
        "ciudad": "Cali",
        "estrato": estrato,
        "operador": "Emcali",
        "conexion": "Monofásica",
        "fecha": date.today().isoformat(),
        # Macro
        "trm": 4000.0,               # COP/USD ⚠️ verificar
        "ipc": 0.045,                # inflación anual proyectada ⚠️ verificar
        "incremento_tarifa": 0.06,   # alza anual de la tarifa de energía ⚠️ verificar
        "wacc": 0.14,                # tasa de descuento de la empresa
        "renta": 0.35,               # impuesto de renta
        "plazo_contrato": 10,
        "horizonte": 25,
        # Tarifa
        "cu": 950.0,                 # COP/kWh ⚠️ verificar con factura Emcali/Celsia
        "subsistencia": 173.0,       # kWh/mes ⚠️ verificar para Cali
        "subsidio": tarifas.SUBSIDIO_DEFECTO[estrato],
        "contribucion": tarifas.CONTRIBUCION_DEFECTO,
        # Consumo
        "consumo_objetivo": float(consumo.CONSUMO_POR_ESTRATO[estrato]),
        "estacionalidad": list(consumo.ESTACIONALIDAD_DEFECTO),
    }


def iniciar() -> None:
    """Crea el estado la primera vez que se abre la app."""
    ss = st.session_state
    if "datos" not in ss:
        ss.datos = datos_defecto()
    if "matriz_base" not in ss:
        ss.matriz_base = consumo.perfil_base(ss.datos["consumo_objetivo"])
    if "cargas" not in ss:
        ss.cargas = consumo.cargas_defecto()
    if "version_editor" not in ss:
        ss.version_editor = 0


def matriz_total() -> pd.DataFrame:
    """Matriz base editada + cargas adicionales activas."""
    return st.session_state.matriz_base + consumo.matriz_cargas(st.session_state.cargas)


# ---------- Widgets que conservan su valor al cambiar de página ----------

def campo(widget, etiqueta: str, clave: str, **kwargs):
    """Dibuja un widget ligado a st.session_state.datos[clave].

    Streamlit borra el estado de los widgets al cambiar de página; por eso el
    valor real vive en `datos` y el widget se vuelve a sembrar desde allí.
    """
    ss = st.session_state
    k = f"w_{clave}"
    if k not in ss:
        ss[k] = ss.datos[clave]
    valor = widget(etiqueta, key=k, **kwargs)
    ss.datos[clave] = valor
    return valor


def campo_pct(etiqueta: str, clave: str, **kwargs) -> float:
    """Campo numérico que se muestra en % pero se guarda como fracción."""
    ss = st.session_state
    k = f"w_{clave}"
    if k not in ss:
        ss[k] = round(ss.datos[clave] * 100, 4)
    valor = st.number_input(etiqueta, key=k, step=0.5, format="%.2f", **kwargs)
    ss.datos[clave] = valor / 100
    return ss.datos[clave]


def limpiar_widgets() -> None:
    """Fuerza a que los widgets se vuelvan a sembrar desde `datos`."""
    for k in [k for k in st.session_state if str(k).startswith("w_")]:
        del st.session_state[k]
    st.session_state.version_editor += 1


# ---------- Guardar y cargar proyecto ----------

def exportar_json() -> str:
    ss = st.session_state
    paquete = {
        "version": VERSION_ARCHIVO,
        "datos": ss.datos,
        "matriz_base": ss.matriz_base.values.tolist(),
        "cargas": ss.cargas.to_dict(orient="records"),
    }
    return json.dumps(paquete, ensure_ascii=False, indent=2)


def importar_json(texto: str) -> None:
    ss = st.session_state
    paquete = json.loads(texto)
    datos = datos_defecto()
    datos.update(paquete.get("datos", {}))
    ss.datos = datos
    ss.matriz_base = pd.DataFrame(paquete["matriz_base"],
                                  index=consumo.DIAS, columns=consumo.HORAS)
    ss.cargas = pd.DataFrame(paquete.get("cargas", [])) if paquete.get("cargas") \
        else consumo.cargas_defecto()
    limpiar_widgets()
