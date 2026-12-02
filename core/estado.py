"""Estado compartido entre páginas y guardado/carga de proyectos en JSON."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from core import consumo, radiacion, tarifas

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
        # Ubicación
        "lat": radiacion.CALI["lat"],
        "lon": radiacion.CALI["lon"],
        "altitud": radiacion.CALI["altitud"],
        "fuente_rad": "PVGIS",
        # Paneles ⚠️ precios de referencia, verificar con proveedor
        "panel_marca": "Genérico monocristalino",
        "panel_wp": 550.0,
        "panel_eficiencia": 0.213,
        "panel_coef_temp": -0.0035,   # por °C
        "panel_noct": 45.0,           # °C
        "panel_degr_1": 0.02,
        "panel_degr_anual": 0.0055,
        "panel_usd_wp": 0.25,
        "n_paneles": 3,
        "inclinacion": 10.0,
        "azimut": 180.0,
        # Pérdidas
        "perd_suciedad": 0.02,
        "perd_cableado": 0.02,
        "perd_mismatch": 0.02,
        "perd_sombras": 0.0,
        "perd_disponibilidad": 0.01,
        # Inversor
        "inv_kw": 1.5,
        "inv_eficiencia": 0.97,
        "inv_usd": 400.0,
        "inv_anio_reemplazo": 12,
        # Sistema y batería
        "tipo_sistema": "On-grid sin batería",
        "bat_kwh": 5.0,
        "bat_dod": 0.90,
        "bat_eficiencia": 0.92,
        "bat_cargas_criticas_kw": 0.5,
        "bat_autonomia_h": 4.0,
        "bat_usd_kwh": 300.0,
        "bat_anio_reemplazo": 10,
        "bat_pct_autoconsumo": 0.0,
        "inv_hibrido_usd_extra": 500.0,
        # Otros costos (COP) ⚠️ verificar
        "estructura_cop_kwp": 250_000.0,
        "bos_cop_kwp": 300_000.0,
        "medidor_cop": 600_000.0,
        "mano_obra_cop_kwp": 400_000.0,
        "ingenieria_cop": 1_500_000.0,
        "imprevistos": 0.05,
        "iva_equipos": 0.0,           # 0 % = exclusión de IVA por Ley 1715
        "om_cop_kwp": 60_000.0,       # O&M anual
        "seguro": 0.005,              # % del CAPEX al año
        # Excedentes CREG 174 ⚠️ verificar
        "comercializacion": 95.0,     # componente C del CU (COP/kWh)
        "precio_bolsa": 300.0,        # precio de bolsa promedio (COP/kWh)
        "pct_excedentes_empresa": 0.0,  # % del valor de los excedentes que captura la empresa
        # Modelos de negocio
        "ppa_modo": "Solo energía autoconsumida",
        "ppa_tipo_tarifa": "Descuento sobre la tarifa de red",
        "ppa_descuento": 0.15,
        "ppa_tarifa_fija": 750.0,     # COP/kWh año 1, indexada al IPC
        "cuota_tasa_ea": 0.18,        # tasa efectiva anual implícita en la cuota
        "cuota_margen": 0.0,          # margen sobre el CAPEX en el monto financiado
        "cuota_indexada": False,
        "residual_pct": 0.10,         # valor de la opción de compra (% del CAPEX)
        "tasa_cliente": 0.12,         # tasa de descuento del cliente (costo de oportunidad)
        # Empresa
        "deuda_pct": 0.60,            # % del CAPEX financiado con deuda bancaria
        "deuda_tasa": 0.15,           # tasa efectiva anual de la deuda ⚠️ verificar
        "deuda_plazo": 7,
        "ke": 0.20,                   # rentabilidad exigida al capital propio
        "ley1715_deduccion": True,    # deducción del 50 % de la inversión en renta
        "ley1715_dep_acelerada": True,
        "vida_depreciacion": 10,
        "beneficios_inmediatos": True,  # la empresa tiene otras rentas para usar los beneficios
        "cobranza_pct": 0.03,         # costo de cobranza y administración (% de ingresos)
        "impago_pct": 0.02,           # % de ingresos que no se recaudan
        "incluir_venta_residual": True,
    }


def iniciar() -> None:
    """Crea el estado la primera vez que se abre la app."""
    ss = st.session_state
    if "datos" not in ss:
        ss.datos = datos_defecto()
    else:  # sesiones abiertas antes de una actualización: agrega los supuestos nuevos
        for k, v in datos_defecto().items():
            ss.datos.setdefault(k, v)
    if "matriz_base" not in ss:
        ss.matriz_base = consumo.perfil_base(ss.datos["consumo_objetivo"])
    if "cargas" not in ss:
        ss.cargas = consumo.cargas_defecto()
    if "version_editor" not in ss:
        ss.version_editor = 0
    if "radiacion" not in ss:
        ss.radiacion = radiacion_respaldo()


def radiacion_respaldo() -> dict:
    """Datos de radiación por defecto (perfil típico de Cali) hasta consultar una API."""
    ghi, temp = radiacion.perfil_respaldo()
    return {"fuente": "Perfil típico Cali (respaldo)", "fecha": None,
            "lat": radiacion.CALI["lat"], "lon": radiacion.CALI["lon"],
            "anios": [], "elevacion_fuente": None, "ghi": ghi, "temp": temp}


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
        "radiacion": {**{k: v for k, v in ss.radiacion.items() if k not in ("ghi", "temp")},
                      "ghi": ss.radiacion["ghi"].values.tolist(),
                      "temp": ss.radiacion["temp"].values.tolist()},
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
    rad = paquete.get("radiacion")
    if rad:
        ghi_ref, _ = radiacion.perfil_respaldo()
        rad["ghi"] = pd.DataFrame(rad["ghi"], index=ghi_ref.index, columns=ghi_ref.columns)
        rad["temp"] = pd.DataFrame(rad["temp"], index=ghi_ref.index, columns=ghi_ref.columns)
        ss.radiacion = rad
    else:
        ss.radiacion = radiacion_respaldo()
    limpiar_widgets()
