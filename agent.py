"""Agentes del centro de control.

- MonitorAgent: agente proactivo. En cada refresco ejecuta los detectores, prioriza las
  alertas y adjunta a cada una el procedimiento aplicable recuperado del RAG (con cita).
- ControlAgent: agente conversacional. Responde en lenguaje natural usando herramientas
  (tool use). Con ANTHROPIC_API_KEY usa un LLM que decide qué herramientas llamar; sin
  clave funciona en "modo local" con un enrutador de intenciones sobre las mismas
  herramientas, así la app siempre es ejecutable y testeable.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from ccf.agents import guardrails, tools
from ccf.config import settings
from ccf.monitoring import metrics

SYSTEM_PROMPT = """Eres el asistente de un centro de control ferroviario para la red española.
Ayudas a la persona operadora a entender el estado de la red, detectar situaciones anómalas
(retrasos, propagación, incidencias multiservicio) y decidir qué procedimiento aplicar.

Reglas:
- Usa SIEMPRE las herramientas para obtener datos; no inventes trenes, retrasos ni incidencias.
- Cuando recomiendes una actuación, busca antes con search_procedures y cita la fuente entre
  corchetes con el formato [Documento § Sección].
- Eres de solo lectura: analizas y recomiendas, nunca afirmas haber ejecutado acciones.
- Si un dato procede de posición "synthetic" (estimada), adviértelo.
- Responde en español, breve y estructurado (viñetas), priorizando lo más grave.
- Si la pregunta no trata de la red ferroviaria, dilo y no respondas."""


@dataclass
class AgentResponse:
    text: str
    citations: list[str] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)
    mode: str = "local"
    blocked_by: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class ControlAgent:
    def __init__(self, use_llm: bool | None = None):
        self.use_llm = settings.llm_enabled if use_llm is None else use_llm
        self._client = None
        if self.use_llm:
            import anthropic
            self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    # ------------------------------------------------------------------ público
    def ask(self, question: str, history: list[dict[str, str]] | None = None) -> AgentResponse:
        t0 = time.perf_counter()
        gate = guardrails.check_input(question)
        if not gate.allowed:
            resp = AgentResponse(text=gate.message, blocked_by=gate.rule, mode="guardrail")
            return self._finish(resp, t0, ok=True)
        try:
            resp = self._ask_llm(question, history or []) if self.use_llm else self._ask_local(question)
            resp.text = guardrails.check_output(resp.text)
            return self._finish(resp, t0, ok=True)
        except Exception as exc:  # noqa: BLE001 - se registra y se responde con degradación
            metrics.record_request("chat", (time.perf_counter() - t0) * 1000, False,
                                   error=f"{type(exc).__name__}: {exc}"[:300],
                                   mode="llm" if self.use_llm else "local")
            fallback = self._ask_local(question)
            fallback.text = guardrails.check_output(
                "⚠️ El modelo de lenguaje no está disponible; respondo en modo local.\n\n" + fallback.text)
            fallback.latency_ms = (time.perf_counter() - t0) * 1000
            return fallback

    def _finish(self, resp: AgentResponse, t0: float, ok: bool) -> AgentResponse:
        resp.latency_ms = (time.perf_counter() - t0) * 1000
        metrics.record_request("chat", resp.latency_ms, ok, mode=resp.mode,
                               input_tokens=resp.input_tokens, output_tokens=resp.output_tokens,
                               tools=resp.tools_used, blocked_by=resp.blocked_by)
        return resp

    # ------------------------------------------------------------------ LLM
    def _ask_llm(self, question: str, history: list[dict[str, str]]) -> AgentResponse:
        messages: list[dict[str, Any]] = [
            {"role": m["role"], "content": m["content"]} for m in history[-6:]
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ]
        messages.append({"role": "user", "content": question})
        resp = AgentResponse(text="", mode="llm")
        for _ in range(settings.agent_max_steps):
            out = self._client.messages.create(
                model=settings.llm_model, max_tokens=settings.llm_max_tokens,
                system=SYSTEM_PROMPT, tools=tools.TOOL_SCHEMAS, messages=messages)
            resp.input_tokens += out.usage.input_tokens
            resp.output_tokens += out.usage.output_tokens
            if out.stop_reason != "tool_use":
                resp.text = "".join(b.text for b in out.content if b.type == "text").strip()
                return resp
            messages.append({"role": "assistant", "content": out.content})
            results = []
            for block in out.content:
                if block.type != "tool_use":
                    continue
                data = tools.run_tool(block.name, block.input)
                resp.tools_used.append(block.name)
                if block.name == "search_procedures":
                    resp.citations += [r["citation"] for r in data.get("results", [])]
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(data, ensure_ascii=False, default=str)[:12000]})
            messages.append({"role": "user", "content": results})
        resp.text = "He alcanzado el máximo de pasos de razonamiento permitidos. Acota la pregunta, por favor."
        return resp

    # ------------------------------------------------------------------ modo local
    def _ask_local(self, question: str) -> AgentResponse:
        q = guardrails._norm(question)
        resp = AgentResponse(text="", mode="local")
        parts: list[str] = []

        def call(name: str, **kw):
            resp.tools_used.append(name)
            return tools.run_tool(name, kw)

        code = re.search(r"\b(\d{4,5})\b", q)
        wants_procedure = bool(re.search(r"protocolo|procedimiento|que hago|que hacer|como actuar|como se actua|que se hace", q))
        line = re.search(r"\b([cr]\d{1,2}[a-z]?)\b", q)
        kb_query = question

        if re.match(r"^(hola|buen[oa]s|hey|que puedes hacer|ayuda)", q):
            resp.text = ("Hola. Puedo darte el **estado de la red**, los **trenes con más retraso**, el detalle de un "
                         "**tren** por su número, las **incidencias** activas, las **alertas** detectadas y los "
                         "**protocolos** aplicables. Prueba: «¿Qué alertas hay ahora?»")
            return resp

        if code and "tren" in q or (code and not line):
            d = call("get_train", train_code=code.group(1))
            if d.get("found"):
                parts.append(f"**Tren {d['train_code']} ({d['product']})**: {d['origin']} → {d['destination']}. "
                             f"Próxima parada: {d.get('next_station') or 'n/d'}. Retraso: **{d['delay_min']} min** "
                             f"({d['delay_level']}).")
                if d.get("fix_source") == "synthetic":
                    parts.append("_Ojo: la posición de este tren es estimada, no GPS._")
                kb_query = f"retraso {d['delay_level']} {d['delay_min']} minutos actuaciones"
            else:
                parts.append(f"No encuentro el tren {code.group(1)} circulando ahora mismo.")

        if re.search(r"incidenc|aviso|obras|ascensor|autobus|cortad|suspend", q) and not wants_procedure:
            nucleo = next((n for n in ["madrid", "rodalies", "barcelona", "valencia", "sevilla", "bilbao",
                                       "malaga", "asturias", "cadiz", "murcia", "zaragoza", "santander"] if n in q), None)
            if nucleo == "barcelona":
                nucleo = "rodalies"
            d = call("list_incidents", nucleo=nucleo, line=line.group(1) if line else None,
                     min_severity=1 if "grave" in q else 0, limit=8)
            if d["incidents"]:
                parts.append(f"**Incidencias activas ({d['count_total']}):**")
                for inc in d["incidents"]:
                    lines = ", ".join(inc["lines"]) or "—"
                    parts.append(f"- [{inc['severity']}] {inc['title']} ({lines}): {inc['text'][:160]}")
            else:
                parts.append("No hay incidencias activas con esos filtros.")
            kb_query = question + " incidencia infraestructura"

        if re.search(r"retras|demora|puntual|tarde", q) and not code and not wants_procedure:
            m = re.search(r"(\d+)\s*min", q)
            product = next((p for p in ["alta velocidad", "ave", "alvia", "avant", "avlo", "cercanias",
                                        "media distancia", "regional", "intercity", "euromed"] if p in q), None)
            if product == "ave":
                product = "Alta Velocidad"
            d = call("list_delayed_trains", min_delay=int(m.group(1)) if m else 15, product=product, limit=10)
            parts.append(f"**Trenes con retraso ≥ {int(m.group(1)) if m else 15} min: {d['count_total']}**")
            for t in d["trains"]:
                parts.append(f"- {t['product']} {t['train_code']} {t['origin']} → {t['destination']}: "
                             f"**+{t['delay_min']} min** (próx. {t['next_station'] or 'n/d'})")

        if (re.search(r"alerta|anomal|situacion|problema|prioridad|grave|critic|propag", q) or not parts) \
                and not wants_procedure:
            if True:
                d = call("detect_anomalies", limit=6)
                if not parts:
                    s = call("network_summary")
                    parts.append(f"**Estado de la red** ({'datos en vivo' if s['data_source'] == 'live' else 'datos de muestra'}): "
                                 f"{s['trains']} trenes, {s['on_time_pct']:.0f}% en hora, {s['delayed_15']} con ≥15 min, "
                                 f"retraso medio {s['avg_delay']:.1f} min; {s['incidents']} incidencias "
                                 f"({s['severe_incidents']} graves).")
                parts.append(f"**Alertas detectadas: {d['count_total']}** (se muestran las {len(d['alerts'])} más graves)")
                for a in d["alerts"]:
                    parts.append(f"- **{a['severity'].upper()}** · {a['title']} — {a['detail'][:180]}")
                if d["alerts"]:
                    kb_query = d["alerts"][0]["query_hint"]

        kb = call("search_procedures", query=kb_query + (" medidas actuaciones pasos" if wants_procedure else ""),
                  k=2 if wants_procedure else 1)
        if kb["results"]:
            parts.append("\n**Procedimiento aplicable:**")
            for r in kb["results"]:
                body = "\n".join(f"> {ln}" for ln in r["text"].splitlines()[:6] if ln.strip())
                parts.append(f"{body}\n> — *Fuente: [{r['citation']}]*")
                resp.citations.append(r["citation"])
        elif wants_procedure:
            parts.append("No he encontrado un procedimiento aplicable en la base de conocimiento.")

        resp.text = "\n".join(parts)
        return resp


class MonitorAgent:
    """Agente proactivo: detecta, prioriza y asocia el procedimiento aplicable."""

    def briefing(self, limit: int = 15) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        data = tools.detect_anomalies(limit=limit)
        out = []
        for a in data["alerts"]:
            kb = tools.search_procedures(a["query_hint"], k=1)["results"]
            a["procedure"] = kb[0]["citation"] if kb else None
            a["procedure_text"] = kb[0]["text"] if kb else ""
            out.append(a)
        metrics.record_request("monitor", (time.perf_counter() - t0) * 1000, True, mode="rules",
                               tools=["detect_anomalies", "search_procedures"])
        return out
