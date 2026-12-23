"""Panel de estado de la red (página principal de la app Streamlit)."""
import pandas as pd
import plotly.express as px
import streamlit as st

from ccf.agents.agent import MonitorAgent
from ccf.analytics import anomalies
from ccf.data.repository import get_repository

st.set_page_config(page_title="Centro de Control Ferroviario", page_icon="🚆", layout="wide")

SEV_COLOR = {"crítica": "🔴", "alta": "🟠", "media": "🟡", "baja": "🟢"}
LEVEL_COLORS = {"en hora": "#2e7d32", "leve": "#9e9d24", "moderado": "#f9a825",
                "alto": "#ef6c00", "crítico": "#c62828"}


@st.cache_resource
def repo():
    return get_repository()


st.title("🚆 Centro de Control Ferroviario · Red española")

c1, c2 = st.columns([3, 1])
with c2:
    if st.button("🔄 Actualizar datos", width="stretch"):
        repo().snapshot(force=True)
snap = repo().snapshot()
with c1:
    origen = "🟢 Datos en vivo" if snap.source == "live" else "🟡 Datos de muestra (sin conexión)" \
        if snap.source == "sample" else "🟠 Datos mixtos"
    hora = pd.Timestamp(snap.fetched_at).tz_convert("Europe/Madrid")
    st.caption(f"{origen} · actualizado {hora:%d/%m/%Y %H:%M:%S} (hora peninsular)")

fleet, incidents = snap.fleet, snap.incidents
k = anomalies.network_kpis(fleet, incidents)
m = st.columns(6)
m[0].metric("Trenes en circulación", k["trains"])
m[1].metric("Puntualidad (<5 min)", f"{k['on_time_pct']:.0f}%")
m[2].metric("Con retraso ≥15 min", k["delayed_15"])
m[3].metric("Retraso medio", f"{k['avg_delay']:.1f} min")
m[4].metric("Retraso máximo", f"{k['max_delay']} min")
m[5].metric("Incidencias (graves)", f"{k['incidents']} ({k['severe_incidents']})")

# ---------------------------------------------------------------- filtros
with st.sidebar:
    st.header("Filtros")
    services = st.multiselect("Servicio", sorted(fleet["service"].unique()), default=sorted(fleet["service"].unique()))
    products = st.multiselect("Producto", sorted(fleet["product"].unique()))
    min_delay = st.slider("Retraso mínimo (min)", 0, 120, 0, step=5)
    show_inc = st.checkbox("Mostrar incidencias en el mapa", value=True)
    st.divider()
    st.caption("Datos: Renfe y Adif vía [RadarDeTrenes](https://radardetrenes.com) y "
               "[Trenalia](https://trenalia.org). Uso informativo, no apto para la seguridad ferroviaria.")

f = fleet[fleet["service"].isin(services) & (fleet["delay_min"] >= min_delay)]
if products:
    f = f[f["product"].isin(products)]

tab_map, tab_alerts, tab_delays, tab_inc = st.tabs(["🗺️ Mapa", "🚨 Alertas", "⏱️ Retrasos", "⚠️ Incidencias"])

with tab_map:
    plot = f.assign(tipo="Tren", size=f["delay_min"].clip(lower=3, upper=60))
    fig = px.scatter_map(
        plot, lat="lat", lon="lon", color="delay_level", size="size", size_max=14,
        color_discrete_map=LEVEL_COLORS, zoom=5, height=620,
        center={"lat": 40.2, "lon": -3.7}, map_style="open-street-map",
        hover_name="train_code",
        hover_data={"product": True, "origin": True, "destination": True, "next_station": True,
                    "delay_min": True, "lat": False, "lon": False, "size": False, "delay_level": False},
        category_orders={"delay_level": list(LEVEL_COLORS)},
    )
    if show_inc and not incidents.empty:
        ip = incidents.dropna(subset=["lat", "lon"])
        fig.add_scattermap(lat=ip["lat"], lon=ip["lon"], mode="markers", name="Incidencia",
                           marker={"size": 11, "color": "#6a1b9a", "symbol": "circle"},
                           text=ip["title"] + "<br>" + ip["text"].str.slice(0, 120), hoverinfo="text")
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, legend_title_text="Retraso")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{len(f)} trenes mostrados. Posiciones 'synthetic' son estimadas por la fuente.")

with tab_alerts:
    st.subheader("Alertas priorizadas por el agente monitor")
    brief = MonitorAgent().briefing(limit=25)
    if not brief:
        st.success("Sin situaciones anómalas detectadas.")
    for a in brief:
        with st.expander(f"{SEV_COLOR.get(a['severity'], '⚪')} {a['severity'].upper()} · {a['title']}"):
            st.write(a["detail"])
            if a["trains"]:
                st.caption("Trenes: " + ", ".join(a["trains"][:15]))
            if a.get("procedure"):
                st.markdown(f"**Procedimiento sugerido** — *{a['procedure']}*")
                st.markdown("\n".join(f"> {ln}" for ln in a["procedure_text"].splitlines() if ln.strip()))

with tab_delays:
    st.subheader("Trenes con retraso")
    late = f[f["delay_min"] > 0].sort_values("delay_min", ascending=False)
    st.dataframe(late[["train_code", "product", "line", "origin", "destination", "next_station",
                       "delay_min", "delay_level", "fix_source"]],
                 hide_index=True, width="stretch", height=420)
    g = f.groupby("product")["delay_min"].mean().sort_values(ascending=False).reset_index()
    st.plotly_chart(px.bar(g, x="product", y="delay_min", labels={"delay_min": "Retraso medio (min)", "product": ""},
                           height=320), width="stretch")

with tab_inc:
    st.subheader("Incidencias activas")
    sev = st.select_slider("Severidad mínima", options=[0, 1, 2, 3], value=0)
    inc = incidents[incidents["severity"] >= sev].copy()
    inc["lines"] = inc["lines"].apply(", ".join)
    st.dataframe(inc[["severity", "source", "title", "kind", "nucleo", "lines", "text"]],
                 hide_index=True, width="stretch", height=480)
