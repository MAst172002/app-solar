"""Página 3: ubicación del predio y radiación solar (12 meses x 24 horas)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from core import radiacion as rad
from core.consumo import MESES
from core.estado import campo, radiacion_respaldo
from core.formato import num

ss = st.session_state
d = ss.datos
st.title("☀️ Radiación solar")
st.caption("Ubica el predio y descarga la radiación solar real del sitio. "
           "Los datos se promedian en un día típico por mes (12 meses × 24 horas).")


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def _geocodificar(direccion: str, ciudad: str):
    return rad.geocodificar(direccion, ciudad)


@st.cache_data(ttl=30 * 24 * 3600, show_spinner=False)
def _descargar(fuente: str, lat: float, lon: float, anios: tuple):
    if fuente == "PVGIS":
        serie, meta = rad.descargar_pvgis(lat, lon, list(anios))
    else:
        serie, meta = rad.descargar_nasa(lat, lon, list(anios))
    ghi, temp = rad.a_matrices(serie)
    return ghi, temp, meta


# ---------------- 1. Ubicación ----------------
st.subheader("1. Ubicación del predio")
c1, c2 = st.columns([3, 1])
with c1:
    campo(st.text_input, "Dirección", "direccion", placeholder="Ej: Calle 5 # 38-25, San Fernando")
with c2:
    st.write("")
    buscar = st.button("📍 Buscar dirección", width="stretch", disabled=not d["direccion"].strip())

if buscar:
    try:
        with st.spinner("Buscando la dirección..."):
            res = _geocodificar(d["direccion"], d["ciudad"])
        if res is None:
            st.warning("No encontré esa dirección. Prueba con otro formato (ej. 'Calle 5 38-25, Cali') "
                       "o escribe las coordenadas a mano.")
        else:
            d["lat"], d["lon"] = round(res["lat"], 5), round(res["lon"], 5)
            for k in ("w_lat", "w_lon"):
                ss.pop(k, None)
            ss.ultimo_lugar = res["nombre"]
            st.rerun()
    except requests.RequestException as e:
        st.error(f"El servicio de mapas no respondió ({e}). Escribe las coordenadas a mano.")

if ss.get("ultimo_lugar"):
    st.caption(f"Encontrado: {ss.ultimo_lugar}")

c1, c2, c3 = st.columns(3)
with c1:
    campo(st.number_input, "Latitud", "lat", min_value=-5.0, max_value=14.0, step=0.0001, format="%.5f")
with c2:
    campo(st.number_input, "Longitud", "lon", min_value=-82.0, max_value=-66.0, step=0.0001, format="%.5f")
with c3:
    campo(st.number_input, "Altitud del predio (m s. n. m.)", "altitud", min_value=0.0,
          max_value=5000.0, step=10.0, help="Cali está alrededor de 1.000 m. Se usa para corregir "
                                            "la temperatura de NASA POWER.")
st.map(pd.DataFrame({"lat": [d["lat"]], "lon": [d["lon"]]}), zoom=13, height=280)

# ---------------- 2. Fuente de datos ----------------
st.subheader("2. Datos de radiación")
c1, c2 = st.columns([2, 1])
with c1:
    campo(st.radio, "Fuente", "fuente_rad", options=["PVGIS", "NASA POWER"], horizontal=True,
          help="PVGIS-ERA5: buena resolución y temperatura ajustada a la altura del sitio (recomendada). "
               "NASA POWER: alternativa global; su temperatura se corrige por altitud.")
anios = rad.anios_recientes(d["fuente_rad"])
with c2:
    st.write("")
    consultar = st.button(f"☁️ Consultar {d['fuente_rad']}", type="primary", width="stretch")
st.caption(f"Se promedian los años {anios[0]}–{anios[-1]}.")

if consultar:
    try:
        with st.spinner(f"Descargando datos horarios de {d['fuente_rad']} (puede tardar ~30 s)..."):
            ghi, temp, meta = _descargar(d["fuente_rad"], round(d["lat"], 4), round(d["lon"], 4), tuple(anios))
        if d["fuente_rad"] == "NASA POWER":
            temp = rad.corregir_altitud(temp, meta.get("elevacion_fuente"), d["altitud"])
        ss.radiacion = {"fuente": d["fuente_rad"], "fecha": datetime.now(ZoneInfo("America/Bogota")).strftime("%Y-%m-%d %H:%M"),
                        "lat": d["lat"], "lon": d["lon"], "anios": anios,
                        "elevacion_fuente": meta.get("elevacion_fuente"), "ghi": ghi, "temp": temp}
        st.success("Datos descargados.")
    except (requests.RequestException, KeyError, ValueError) as e:
        st.error(f"No se pudieron descargar los datos ({e}). Se mantiene el perfil anterior; "
                 "intenta de nuevo o cambia de fuente.")

r = ss.radiacion
if r["fecha"] is None:
    st.warning("Estás viendo el **perfil típico de Cali** incluido en la app. "
               "Presiona *Consultar* para usar los datos reales del predio.")
else:
    distancia = abs(r["lat"] - d["lat"]) + abs(r["lon"] - d["lon"])
    texto = (f"Fuente: **{r['fuente']}** · años {r['anios'][0]}–{r['anios'][-1]} · "
             f"consultado {r['fecha']} · punto ({num(r['lat'], 4)}, {num(r['lon'], 4)})")
    if r.get("elevacion_fuente") is not None:
        texto += f" · altura de la celda de datos: {num(r['elevacion_fuente'])} m"
    st.caption(texto)
    if distancia > 0.01:
        st.info("Cambiaste la ubicación después de la última consulta. Vuelve a consultar.")
if st.button("Volver al perfil típico de Cali"):
    ss.radiacion = radiacion_respaldo()
    st.rerun()

# ---------------- Resultados ----------------
ghi, temp = r["ghi"], r["temp"]
hsp = rad.hsp_mensual(ghi)
st.divider()
st.subheader("Resultados")
c1, c2, c3, c4 = st.columns(4)
c1.metric("HSP (h/día)", num(hsp.mean(), 2), help="Horas sol pico promedio = kWh/m² por día")
c2.metric("kWh/m² al año", num(rad.irradiacion_anual(ghi)), help="Irradiación anual horizontal")
c3.metric("Mejor / peor mes", f"{hsp.idxmax()}/{hsp.idxmin()}")
c4.metric("°C de día", num(temp.iloc[:, 9:16].values.mean(), 1), help="Temperatura media entre 9:00 y 16:00")

tab1, tab2, tab3 = st.tabs(["Matriz de radiación", "HSP por mes", "Temperatura"])
with tab1:
    fig = px.imshow(ghi.iloc[:, 5:19], aspect="auto", color_continuous_scale="YlOrRd",
                    labels=dict(x="Hora", y="Mes", color="W/m²"), text_auto=".0f")
    fig.update_layout(height=480, margin=dict(t=20, b=20))
    st.plotly_chart(fig, width="stretch")
    st.caption("Irradiancia horizontal global promedio (W/m²) de cada hora. Se muestran las horas de 05:00 a 18:00.")
    with st.expander("Ver tabla completa (24 horas)"):
        st.dataframe(ghi, width="stretch")
with tab2:
    fig = px.bar(x=MESES, y=hsp.values, text=[num(v, 2) for v in hsp.values],
                 labels={"x": "", "y": "HSP (kWh/m²·día)"})
    fig.update_traces(marker_color="#F2A900")
    fig.update_layout(height=380, margin=dict(t=20, b=20))
    st.plotly_chart(fig, width="stretch")
with tab3:
    fig = px.imshow(temp, aspect="auto", color_continuous_scale="RdYlBu_r",
                    labels=dict(x="Hora", y="Mes", color="°C"))
    fig.update_layout(height=420, margin=dict(t=20, b=20))
    st.plotly_chart(fig, width="stretch")
    st.caption("La temperatura reduce la eficiencia de los paneles; se usará en la simulación de generación.")
