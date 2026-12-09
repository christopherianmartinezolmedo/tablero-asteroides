# ☄️ Asteroides que pasan cerca de la Tierra

Tablero en **Streamlit** que consume la API **NASA NeoWs** (Near Earth Object Web Service) y muestra los asteroides que se acercan a la Tierra en un rango de fechas.

**App publicada:** https://tablero-asteroides-christopher.streamlit.app

Herramientas de Visualización · IDIA224 · Unidad III · Universidad Politécnica de Querétaro

## La API
- `GET https://api.nasa.gov/neo/rest/v1/feed?start_date=…&end_date=…&api_key=…`
- Necesita llave gratuita (se obtiene al momento en https://api.nasa.gov, sin tarjeta). Devuelve JSON.
- Acepta máximo 7 días por consulta, así que el tablero pide una semana a la vez y guarda cada semana en caché (`@st.cache_data`, 6 h).
- Al limpiar, se quitan los asteroides que NASA lista dos veces (con designación provisional y con número definitivo).

## Qué muestra
| Gráfica | Tipo de pregunta |
|---|---|
| Distancia mínima a la Tierra (histograma) | Distribución |
| Asteroides por tamaño, con los potencialmente peligrosos resaltados | Comparación |
| Diámetro contra velocidad (dispersión) | Relación |
| Asteroides por día en cada semana | Evolución |

Controles: rango de fechas, tamaño, solo potencialmente peligrosos y distancia máxima.

## Ejecutar en local
```bash
pip install -r requirements.txt
mkdir -p .streamlit
cp secrets.toml.ejemplo .streamlit/secrets.toml   # y pon tu llave real
streamlit run app.py
```

## El token
- El código lee `st.secrets["nasa_token"]`.
- En local, la llave vive en `.streamlit/secrets.toml`, que está en `.gitignore` y no se sube.
- En Streamlit Cloud, va en **Settings → Secrets**.
- Este repositorio solo tiene `secrets.toml.ejemplo`, sin la llave.
