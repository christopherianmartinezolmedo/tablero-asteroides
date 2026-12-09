# Tablero de asteroides cercanos a la Tierra · API NASA NeoWs
# Herramientas de Visualización · IDIA224 · Unidad III
#
# Ejecutar en local:
#     pip install -r requirements.txt
#     streamlit run app.py
#
# El token NO va en el código: vive en .streamlit/secrets.toml (local, no se
# sube) o en Settings → Secrets de Streamlit Cloud, con la línea
#     nasa_token = "tu-llave"

from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

st.set_page_config(page_title="Asteroides cercanos · NASA NeoWs",
                   page_icon="☄️", layout="wide")

# ─── Paleta del curso ──────────────────────────────────────────────────
GRIS, AZUL = "#B9C3D1", "#1C4C9A"
CUALI = ["#E69F00", "#56B4E9", "#009E73", "#0072B2"]

API = "https://api.nasa.gov/neo/rest/v1/feed"
MAX_DIAS = 84                       # 12 semanas = 12 peticiones como máximo
DIST_LUNAR_KM = 384_400

TAMANOS = ["Pequeño (< 25 m)", "Mediano (25–140 m)",
           "Grande (140 m–1 km)", "Muy grande (> 1 km)"]
CORTES = [0, 25, 140, 1000, np.inf]   # 140 m: umbral de NASA para vigilar riesgo


class ErrorAPI(Exception):
    """Error de la API con un mensaje que se puede mostrar al usuario."""


# ─── Datos ─────────────────────────────────────────────────────────────
def leer_token():
    try:
        token = st.secrets["nasa_token"]
    except (KeyError, FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return None
    return str(token).strip() or None


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def descargar_semana(ini: str, fin: str, token: str) -> list[dict]:
    """Una petición al feed (la API acepta máximo 7 días por consulta).

    Va en caché por semana: mover un filtro no vuelve a llamar a la API, y
    ampliar el rango solo pide las semanas que faltan.
    """
    try:
        r = requests.get(API, params={"start_date": ini, "end_date": fin,
                                      "api_key": token}, timeout=30)
    except requests.RequestException:
        raise ErrorAPI("No hubo respuesta de la API de NASA. Revisa tu conexión "
                       "e inténtalo de nuevo en unos minutos.")
    if r.status_code in (401, 403):
        raise ErrorAPI("NASA rechazó la llave. Revisa que `nasa_token` en los "
                       "Secrets sea la llave correcta de api.nasa.gov.")
    if r.status_code == 429:
        raise ErrorAPI("Se agotó el límite de consultas de la llave por esta hora. "
                       "Espera un poco o reduce el rango de fechas.")
    if r.status_code != 200:
        raise ErrorAPI(f"La API de NASA respondió con error {r.status_code}.")
    try:
        datos = r.json()["near_earth_objects"]
    except (ValueError, KeyError):
        raise ErrorAPI("La API respondió, pero no con el formato esperado.")

    filas = []
    for lista in datos.values():
        for o in lista:
            for c in o.get("close_approach_data", [])[:1]:
                d = o["estimated_diameter"]["meters"]
                filas.append({
                    "id": o["id"],
                    "nombre": o["name"],
                    "fecha": c["close_approach_date_full"],
                    "magnitud_h": o.get("absolute_magnitude_h"),
                    "diam_min": d["estimated_diameter_min"],
                    "diam_max": d["estimated_diameter_max"],
                    "velocidad": c["relative_velocity"]["kilometers_per_second"],
                    "distancia_km": c["miss_distance"]["kilometers"],
                    "peligroso": o["is_potentially_hazardous_asteroid"],
                    "sentry": o.get("is_sentry_object", False),
                })
    return filas


def descargar(ini: date, fin: date, token: str) -> pd.DataFrame:
    filas, dia = [], ini
    barra = st.progress(0.0, text="Consultando la API de NASA...")
    total = (fin - ini).days + 1
    while dia <= fin:
        tope = min(dia + timedelta(days=6), fin)
        filas += descargar_semana(dia.isoformat(), tope.isoformat(), token)
        barra.progress(min(1.0, ((tope - ini).days + 1) / total))
        dia = tope + timedelta(days=1)
    barra.empty()
    return limpiar(pd.DataFrame(filas))


def limpiar(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"], format="%Y-%b-%d %H:%M", errors="coerce")
    for c in ["magnitud_h", "diam_min", "diam_max", "velocidad", "distancia_km"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["fecha", "diam_min", "diam_max", "velocidad", "distancia_km"])
    # NASA lista algunos asteroides dos veces (designación provisional y
    # número definitivo): mismo objeto = misma designación y misma hora.
    df["designacion"] = df["nombre"].str.extract(r"\(([^)]+)\)", expand=False) \
                                    .fillna(df["nombre"])
    df = df.sort_values("id").drop_duplicates(["designacion", "fecha"])
    df["diametro"] = (df["diam_min"] + df["diam_max"]) / 2
    df["tamano"] = pd.cut(df["diametro"], CORTES, labels=TAMANOS, right=False)
    df["distancia_lunar"] = df["distancia_km"] / DIST_LUNAR_KM
    df["dia"] = df["fecha"].dt.normalize()
    return df.sort_values("fecha").reset_index(drop=True)


def estilo(fig, x, y, hallazgo, detalle="", alto=400):
    """Título = hallazgo (y una segunda línea con el detalle)."""
    fig.update_layout(template="plotly_white", height=alto, font=dict(size=13),
                      title=dict(text=hallazgo, x=0, font=dict(size=16),
                                 subtitle=dict(text=detalle, font=dict(size=13, color="#555"))),
                      margin=dict(l=10, r=10, t=80, b=10), xaxis_title=x, yaxis_title=y,
                      legend=dict(orientation="h", x=0, y=-0.28, yanchor="top"))
    return fig


# ─── Barra lateral (controles) ─────────────────────────────────────────
hoy = date.today()
with st.sidebar:
    st.header("Controles")
    rango = st.date_input("Rango de fechas de acercamiento",
                          (hoy - timedelta(days=55), hoy),
                          min_value=date(1990, 1, 1), max_value=hoy + timedelta(days=365))
    tamanos = st.multiselect("Tamaño del asteroide", TAMANOS, default=TAMANOS)
    solo_peligrosos = st.toggle("Solo potencialmente peligrosos", False,
                                help="NASA los marca así si miden más de ~140 m y su "
                                     "órbita pasa a menos de 7.5 millones de km.")
    dist_max = st.slider("Distancia máxima (distancias lunares)", 1, 200, 200,
                         help="1 distancia lunar = 384,400 km.")
    st.divider()
    st.caption("Datos: NASA NeoWs (Near Earth Object Web Service), "
               "con información del JPL CNEOS.")

st.title("☄️ Asteroides que pasan cerca de la Tierra")

# ─── Validaciones: token, rango y API ──────────────────────────────────
token = leer_token()
if not token:
    st.error("Falta la llave de la API. En Streamlit Cloud ve a **Settings → Secrets** "
             "y agrega la línea `nasa_token = \"tu-llave\"` (se obtiene gratis en "
             "https://api.nasa.gov). En local, ponla en `.streamlit/secrets.toml`.")
    st.stop()

if not isinstance(rango, tuple) or len(rango) != 2:
    st.info("Elige la fecha final del rango en el calendario.")
    st.stop()
ini, fin = rango
if (fin - ini).days + 1 > MAX_DIAS:
    st.warning(f"El rango máximo es de {MAX_DIAS} días (12 consultas a la API). "
               f"Se muestran los últimos {MAX_DIAS} días del rango elegido.")
    ini = fin - timedelta(days=MAX_DIAS - 1)

try:
    todo = descargar(ini, fin, token)
except ErrorAPI as e:
    st.error(str(e))
    st.stop()

if todo.empty:
    st.warning("La API no reportó asteroides en ese rango de fechas. Prueba con otro.")
    st.stop()

df = todo[todo["tamano"].isin(tamanos) & (todo["distancia_lunar"] <= dist_max)]
if solo_peligrosos:
    df = df[df["peligroso"]]
if df.empty:
    st.warning("Ningún asteroide cumple los filtros elegidos. Amplía el rango de "
               "fechas, agrega tamaños o sube la distancia máxima.")
    st.stop()

st.caption(f"Del {ini:%d/%m/%Y} al {fin:%d/%m/%Y} · {len(df)} de {len(todo)} "
           f"asteroides cumplen los filtros · se quitaron los registros duplicados")

# ─── Indicadores ───────────────────────────────────────────────────────
cerca = df.loc[df["distancia_lunar"].idxmin()]
grande = df.loc[df["diametro"].idxmax()]
n_pel = int(df["peligroso"].sum())
SIN_FLECHA = dict(delta_color="off", delta_arrow="off", border=True)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Asteroides en la vista", f"{len(df):,}",
          f"{len(df) / ((fin - ini).days + 1):.1f} por día", **SIN_FLECHA)
k2.metric("Potencialmente peligrosos", f"{n_pel}",
          f"{n_pel / len(df):.0%} del total", **SIN_FLECHA)
k3.metric("Paso más cercano", f"{cerca['distancia_lunar']:.2f} DL",
          f"{cerca['designacion']} · {cerca['distancia_km']:,.0f} km", **SIN_FLECHA,
          help="DL = distancia lunar (384,400 km).")
k4.metric("Velocidad mediana", f"{df['velocidad'].median():.1f} km/s",
          f"más grande: {grande['diametro']:,.0f} m", **SIN_FLECHA,
          help=f"El más grande del filtro es {grande['designacion']}.")

# ─── Gráficas ──────────────────────────────────────────────────────────
c1, c2 = st.columns(2)

# 1. Distribución: ¿a qué distancia pasan?
with c1:
    d = df["distancia_lunar"]
    lejos = (d > 20).mean()
    fig = go.Figure(go.Histogram(x=d, xbins=dict(start=0, size=10), marker_color=AZUL,
                                 marker_line=dict(color="white", width=1),
                                 hovertemplate="%{x} DL: %{y} asteroides<extra></extra>"))
    fig.add_vline(x=d.median(), line_dash="dash", line_color="#555",
                  annotation_text=f"mediana {d.median():.0f} DL", annotation_position="top right")
    estilo(fig, "Distancia mínima a la Tierra (distancias lunares)", "Asteroides",
           f"{lejos:.0%} pasa a más de 20 veces la distancia a la Luna",
           f"Solo {(d < 5).sum()} de {len(d)} se acercaron a menos de 5 distancias lunares")
    st.plotly_chart(fig, width="stretch")

# 2. Comparación: ¿qué tamaño es más común y dónde están los peligrosos?
with c2:
    tabla = (df.groupby(["tamano", "peligroso"], observed=False).size()
               .unstack(fill_value=0).reindex(TAMANOS).fillna(0))
    tabla = tabla.reindex(columns=[False, True], fill_value=0)
    tabla = tabla.loc[[t for t in TAMANOS if t in tamanos]]
    etiquetas = [t.replace(" (", "<br>(") for t in tabla.index]
    fig = go.Figure()
    fig.add_bar(x=etiquetas, y=tabla[False], name="No peligroso", marker_color=GRIS)
    fig.add_bar(x=etiquetas, y=tabla[True], name="Potencialmente peligroso", marker_color=AZUL)
    total = tabla.sum(axis=1)
    mayor = total.idxmax()
    pel_grandes = tabla.loc[[t for t in TAMANOS[2:] if t in tabla.index], True].sum()
    estilo(fig, "Tamaño estimado (diámetro medio)", "Asteroides",
           f"Predominan los de tamaño {mayor.split(' (')[0].lower()} ({total[mayor] / total.sum():.0%})",
           f"{pel_grandes} de {int(tabla[True].sum())} potencialmente peligrosos miden más de 140 m")
    fig.update_layout(barmode="stack", legend_traceorder="reversed")
    st.plotly_chart(fig, width="stretch")

c3, c4 = st.columns(2)

# 3. Relación: ¿los más grandes son más rápidos?
with c3:
    # Spearman = Pearson sobre los rangos (así no hace falta instalar scipy)
    rho = df["diametro"].rank().corr(df["velocidad"].rank())
    fuerza = ("casi no tiene relación" if abs(rho) < 0.2 else
              "tiene una relación débil" if abs(rho) < 0.4 else
              "tiene una relación moderada" if abs(rho) < 0.6 else "tiene una relación fuerte")
    fig = go.Figure()
    for pel, color, nombre in [(False, GRIS, "No peligroso"), (True, AZUL, "Potencialmente peligroso")]:
        p = df[df["peligroso"] == pel]
        fig.add_scatter(x=p["diametro"], y=p["velocidad"], mode="markers", name=nombre,
                        marker=dict(color=color, size=8, opacity=0.8,
                                    line=dict(color="white", width=0.5)),
                        text=p["designacion"],
                        hovertemplate="%{text}<br>%{x:,.0f} m · %{y:.1f} km/s<extra></extra>")
    estilo(fig, "Diámetro estimado (m, escala logarítmica)", "Velocidad relativa (km/s)",
           (f"El tamaño {fuerza} con la velocidad" if len(df) >= 5 and pd.notna(rho)
            else "Hay muy pocos asteroides para medir esta relación"),
           f"Correlación de Spearman ρ = {rho:.2f} · los peligrosos están a la derecha por su tamaño")
    fig.update_xaxes(type="log", tickvals=[3, 10, 30, 100, 300, 1000, 3000])
    st.plotly_chart(fig, width="stretch")

# 4. Evolución: ¿cuántos pasan cada semana?
with c4:
    # Promedio por día de cada semana: así las semanas incompletas de los
    # extremos del rango no parecen caídas.
    dias = pd.Series(1, index=pd.date_range(ini, fin))
    sem = lambda s_: s_.resample("W-MON", label="left", closed="left")
    semana = (sem(df.set_index("fecha")["id"]).count() /
              sem(dias).sum()).dropna()
    pico = semana.idxmax()
    colores = [AZUL if s_ == pico else GRIS for s_ in semana.index]
    fig = go.Figure(go.Bar(x=semana.index, y=semana.values, marker_color=colores,
                           hovertemplate="Semana del %{x|%d/%m}: %{y:.1f} por día<extra></extra>"))
    fig.add_hline(y=semana.mean(), line_dash="dash", line_color="#555",
                  annotation_text=f"promedio {semana.mean():.1f}", annotation_position="top right")
    estilo(fig, "Semana (inicia en lunes)", "Asteroides por día (prom. semanal)",
           f"El ritmo va de {semana.min():.1f} a {semana.max():.1f} asteroides por día",
           f"La semana más activa fue la del {pico:%d/%m} (en azul)")
    fig.update_xaxes(tickformat="%d %b")
    st.plotly_chart(fig, width="stretch")

# ─── Datos ─────────────────────────────────────────────────────────────
with st.expander("Ver los datos filtrados"):
    vista = df[["fecha", "designacion", "tamano", "diametro", "velocidad",
                "distancia_lunar", "distancia_km", "peligroso", "sentry"]].rename(columns={
        "fecha": "Fecha (UTC)", "designacion": "Asteroide", "tamano": "Tamaño",
        "diametro": "Diámetro (m)", "velocidad": "Velocidad (km/s)",
        "distancia_lunar": "Distancia (DL)", "distancia_km": "Distancia (km)",
        "peligroso": "Peligroso", "sentry": "En Sentry"})
    st.dataframe(vista, width="stretch", hide_index=True,
                 column_config={"Diámetro (m)": st.column_config.NumberColumn(format="%.0f"),
                                "Velocidad (km/s)": st.column_config.NumberColumn(format="%.1f"),
                                "Distancia (DL)": st.column_config.NumberColumn(format="%.1f"),
                                "Distancia (km)": st.column_config.NumberColumn(format="localized")})
    st.caption("DL = distancia lunar (384,400 km). «Potencialmente peligroso» es una "
               "clasificación orbital de NASA, no un pronóstico de impacto.")
