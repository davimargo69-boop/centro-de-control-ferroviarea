"""Consulta en lenguaje natural al agente del centro de control."""
import streamlit as st

from ccf.agents.agent import ControlAgent
from ccf.config import settings

st.set_page_config(page_title="Consulta · Centro de Control", page_icon="💬", layout="wide")
st.title("💬 Consulta en lenguaje natural")


@st.cache_resource
def agent():
    return ControlAgent()


modo = f"🤖 LLM ({settings.llm_model})" if agent().use_llm else "🧩 Modo local (sin clave de API)"
st.caption(f"{modo} · El asistente solo lee datos y recomienda: no actúa sobre la red.")

EJEMPLOS = ["¿Cómo está la red ahora mismo?", "¿Qué alertas graves hay?",
            "Trenes de Alta Velocidad con más de 30 min de retraso",
            "Incidencias en Rodalies", "¿Qué protocolo aplico ante la propagación de retrasos?"]

if "history" not in st.session_state:
    st.session_state.history = []

cols = st.columns(len(EJEMPLOS))
pending = None
for c, e in zip(cols, EJEMPLOS, strict=True):
    if c.button(e, width="stretch"):
        pending = e

for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("meta"):
            st.caption(msg["meta"])

question = st.chat_input("Pregunta sobre trenes, retrasos, incidencias o protocolos…") or pending
if question:
    st.session_state.history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Analizando la red…"):
            r = agent().ask(question, history=[m for m in st.session_state.history[:-1]])
        st.markdown(r.text)
        meta = f"⏱ {r.latency_ms:.0f} ms · modo {r.mode}"
        if r.tools_used:
            meta += " · herramientas: " + ", ".join(dict.fromkeys(r.tools_used))
        if r.blocked_by:
            meta += f" · 🛡️ guardrail: {r.blocked_by}"
        if r.input_tokens:
            meta += f" · tokens {r.input_tokens}/{r.output_tokens}"
        st.caption(meta)
    st.session_state.history.append({"role": "assistant", "content": r.text, "meta": meta})

if st.session_state.history and st.button("🗑️ Borrar conversación"):
    st.session_state.history = []
    st.rerun()
