"""Radiación solar: geocodificación de la dirección y descarga de datos horarios.

Fuentes:
- PVGIS-ERA5 (Comisión Europea): irradiancia horizontal global y temperatura
  corregidas por la altitud real del sitio. Viene en hora UTC.
- NASA POWER: irradiancia horizontal global y temperatura en hora local (LST).
  Su celda es de ~50 km, así que la temperatura se corrige por altitud.
- Perfil típico de Cali incluido en la app, por si las APIs fallan.

Resultado común: matrices de 12 meses x 24 horas con
- GHI promedio de cada hora (W/m², igual a Wh/m² en esa hora)
- temperatura ambiente promedio (°C)
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
import requests

from core.consumo import DIAS_POR_MES, MESES

HORAS = list(range(24))
AGENTE = {"User-Agent": "app-solar-viabilidad/1.0 (uso interno)"}
GRADIENTE_TERMICO = 0.0065  # °C que baja la temperatura por cada metro de altura

# Coordenadas de referencia (centro de Cali)
CALI = {"lat": 3.4516, "lon": -76.5320, "altitud": 1000.0}

# HSP (kWh/m²·día) típicas de Cali por mes, para el perfil de respaldo. ⚠️ referencia aproximada
HSP_RESPALDO_CALI = [4.7, 4.8, 4.8, 4.6, 4.6, 4.8, 5.3, 5.4, 5.1, 4.6, 4.4, 4.5]


# ---------------------------------------------------------------- Geocodificación
def geocodificar(direccion: str, ciudad: str = "Cali") -> dict | None:
    """Convierte una dirección en latitud/longitud usando OpenStreetMap (Nominatim)."""
    consulta = direccion.strip()
    if ciudad and ciudad.lower() not in consulta.lower():
        consulta = f"{consulta}, {ciudad}"
    if "colombia" not in consulta.lower():
        consulta += ", Colombia"
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": consulta, "format": "json", "limit": 1, "countrycodes": "co"},
        headers=AGENTE, timeout=20,
    )
    r.raise_for_status()
    datos = r.json()
    if not datos:
        return None
    return {"lat": float(datos[0]["lat"]), "lon": float(datos[0]["lon"]),
            "nombre": datos[0].get("display_name", consulta)}


# ---------------------------------------------------------------- Descargas
def descargar_pvgis(lat: float, lon: float, anios: list[int]) -> tuple[pd.DataFrame, dict]:
    """Serie horaria de PVGIS-ERA5 convertida a hora de Colombia (UTC-5)."""
    r = requests.get(
        "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc",
        params={"lat": lat, "lon": lon, "startyear": min(anios), "endyear": max(anios),
                "outputformat": "json", "raddatabase": "PVGIS-ERA5"},
        headers=AGENTE, timeout=90,
    )
    r.raise_for_status()
    return parsear_pvgis(r.json())


def parsear_pvgis(js: dict) -> tuple[pd.DataFrame, dict]:
    filas = js["outputs"]["hourly"]
    df = pd.DataFrame(filas)
    t = pd.to_datetime(df["time"], format="%Y%m%d:%H%M") - pd.Timedelta(hours=5)
    out = pd.DataFrame({"ghi": df["G(i)"].astype(float).clip(lower=0).values,
                        "temp": df["T2m"].astype(float).values}, index=pd.DatetimeIndex(t))
    meta = {"elevacion_fuente": js["inputs"]["location"].get("elevation")}
    return out, meta


def descargar_nasa(lat: float, lon: float, anios: list[int]) -> tuple[pd.DataFrame, dict]:
    """Serie horaria de NASA POWER en hora local, un año por consulta."""
    partes, elevacion = [], None
    for anio in anios:
        r = requests.get(
            "https://power.larc.nasa.gov/api/temporal/hourly/point",
            params={"parameters": "ALLSKY_SFC_SW_DWN,T2M", "community": "RE",
                    "longitude": lon, "latitude": lat, "start": f"{anio}0101",
                    "end": f"{anio}1231", "format": "JSON", "time-standard": "LST"},
            headers=AGENTE, timeout=90,
        )
        r.raise_for_status()
        df, meta = parsear_nasa(r.json())
        partes.append(df)
        elevacion = meta["elevacion_fuente"]
    return pd.concat(partes), {"elevacion_fuente": elevacion}


def parsear_nasa(js: dict) -> tuple[pd.DataFrame, dict]:
    p = js["properties"]["parameter"]
    relleno = js.get("header", {}).get("fill_value", -999.0)
    ghi = pd.Series(p["ALLSKY_SFC_SW_DWN"], dtype=float)
    temp = pd.Series(p["T2M"], dtype=float)
    df = pd.DataFrame({"ghi": ghi, "temp": temp})
    df.index = pd.to_datetime(df.index, format="%Y%m%d%H")
    df = df.replace(relleno, np.nan)
    df["ghi"] = df["ghi"].clip(lower=0)
    elev = js.get("geometry", {}).get("coordinates", [None, None, None])[2]
    return df, {"elevacion_fuente": elev}


# ---------------------------------------------------------------- Matrices 12 x 24
def a_matrices(serie: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Promedia la serie horaria por (mes, hora) -> matrices 12x24 de GHI y temperatura."""
    s = serie.dropna()
    grupos = s.groupby([s.index.month, s.index.hour])
    ghi = grupos["ghi"].mean().unstack().reindex(index=range(1, 13), columns=HORAS).fillna(0)
    temp = grupos["temp"].mean().unstack().reindex(index=range(1, 13), columns=HORAS)
    temp = temp.interpolate(axis=1).bfill(axis=1).ffill(axis=1)
    ghi.index = temp.index = MESES
    ghi.columns = temp.columns = [f"{h:02d}:00" for h in HORAS]
    return ghi.round(1), temp.round(1)


def perfil_respaldo() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Perfil típico de Cali: campana solar entre 6:00 y 18:00 escalada a las HSP mensuales."""
    horas = np.arange(24) + 0.5
    forma = np.clip(np.sin(np.pi * (horas - 6) / 12), 0, None) ** 1.3
    forma = forma / forma.sum()
    ghi = np.array([forma * hsp * 1000 for hsp in HSP_RESPALDO_CALI])
    # Temperatura: mínima ~19 °C a las 5:00, máxima ~29 °C a las 14:00
    t = 24 + 5 * np.sin(2 * np.pi * (np.arange(24) - 8) / 24)
    temp = np.tile(t, (12, 1))
    cols = [f"{h:02d}:00" for h in HORAS]
    return (pd.DataFrame(ghi.round(1), index=MESES, columns=cols),
            pd.DataFrame(temp.round(1), index=MESES, columns=cols))


def corregir_altitud(temp: pd.DataFrame, elev_fuente: float | None, altitud_sitio: float) -> pd.DataFrame:
    """Ajusta la temperatura por diferencia de altura entre la celda de datos y el predio."""
    if elev_fuente is None:
        return temp
    return (temp + GRADIENTE_TERMICO * (float(elev_fuente) - altitud_sitio)).round(1)


# ---------------------------------------------------------------- Indicadores
def hsp_mensual(ghi: pd.DataFrame) -> pd.Series:
    """Horas sol pico por mes = kWh/m² por día."""
    return ghi.sum(axis=1) / 1000


def irradiacion_anual(ghi: pd.DataFrame) -> float:
    """kWh/m² al año sobre superficie horizontal."""
    return float((hsp_mensual(ghi) * DIAS_POR_MES).sum())


def anios_recientes(fuente: str) -> list[int]:
    """Últimos 3 años completos disponibles en cada fuente."""
    if fuente == "PVGIS":
        return [2021, 2022, 2023]  # PVGIS-ERA5 publica hasta 2023
    ultimo = datetime.now().year - 1
    return [ultimo - 2, ultimo - 1, ultimo]
