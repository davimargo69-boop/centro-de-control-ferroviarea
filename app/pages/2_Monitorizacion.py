"""Panel de seguimiento: métricas del sistema y del dato."""
import plotly.express as px
import streamlit as st

from ccf.monitoring import metrics

st.set_page_config(page_title="Monitorización · Centro de Control", page_icon="📈", layout="wide")
st.title("📈 Monitorización del sistema y del dato")

ventana = st.selectbox("Ventana", {"1 hora": 3600, "24 horas": 86400, "7 días": 604800}.keys(), index=1)
since = {"1 hora": 3600, "24 horas": 86400, "7 días": 604800}[ventana]
s = metrics.summary(since)

st.subheader("Sistema")
c = st.columns(6)
c[0].metric("Peticiones", s["requests"])
c[1].metric("Tasa de error", f"{s['error_rate'] * 100:.1f}%")
c[2].metric("Bloqueadas (guardrails)", s["blocked"])
c[3].metric("Latencia p50", f"{s['p50_ms']:.0f} ms")
c[4].metric("Latencia p95", f"{s['p95_ms']:.0f} ms")
c[5].metric("Tokens LLM (in/out)", f"{s['input_tokens']}/{s['output_tokens']}")

req = metrics.read_table("requests", since)
fet = metrics.read_table("fetches", since)
dq = metrics.read_table("data_quality", since)

col1, col2 = st.columns(2)
if not req.empty:
    col1.plotly_chart(px.scatter(req, x="time", y="latency_ms", color="kind", symbol="mode",
                                 title="Latencia por petición (ms)", height=330), width="stretch")
    blocked = req["blocked_by"].fillna("permitida").value_counts().reset_index()
    col2.plotly_chart(px.bar(blocked, x="blocked_by", y="count", title="Resultado de los guardrails", height=330,
                             labels={"blocked_by": ""}), width="stretch")
else:
    st.info("Aún no hay peticiones registradas. Haz alguna consulta en la página de Consulta.")

if not fet.empty:
    agg = fet.groupby("source").agg(llamadas=("ok", "size"), errores=("ok", lambda x: int((x == 0).sum())),
                                    latencia_media_ms=("latency_ms", "mean")).round(0).reset_index()
    st.markdown("**Llamadas a fuentes externas**")
    st.dataframe(agg, hide_index=True, width="stretch")

st.subheader("Dato de la red")
if dq.empty:
    st.info("Sin registros de calidad del dato todavía. Abre el Panel para generar el primero.")
else:
    last = dq.iloc[-1]
    d = st.columns(5)
    d[0].metric("Origen del dato", last["data_source"])
    d[1].metric("Trenes", int(last["trains"]))
    d[2].metric("Retraso medio", f"{last['avg_delay']:.1f} min")
    d[3].metric("Posiciones estimadas", f"{last['synthetic_positions_pct']:.0f}%")
    d[4].metric("Posiciones antiguas (>5 min)", f"{last['stale_positions_pct']:.0f}%")
    c1, c2 = st.columns(2)
    c1.plotly_chart(px.line(dq, x="time", y=["avg_delay", "delayed_15"], markers=True, height=320,
                            title="Retraso medio y trenes con ≥15 min"), width="stretch")
    c2.plotly_chart(px.line(dq, x="time", y=["trains", "incidents", "severe_incidents"], markers=True, height=320,
                            title="Trenes e incidencias"), width="stretch")
