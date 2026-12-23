"""Herramientas (solo lectura) que el agente puede usar.

Cada herramienta: función Python + esquema JSON para el LLM. Ninguna modifica nada:
el agente analiza y recomienda, no actúa sobre la red (guardrail de diseño).
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd

from ccf.analytics import anomalies
from ccf.data.repository import get_repository
from ccf.rag.knowledge_base import get_kb


def _snap():
    return get_repository().snapshot()


def network_summary() -> dict[str, Any]:
    s = _snap()
    k = anomalies.network_kpis(s.fleet, s.incidents)
    by_product = (s.fleet.groupby("product")["delay_min"].agg(["count", "mean", "max"])
                  .round(1).reset_index().to_dict("records")) if len(s.fleet) else []
    return {"data_source": s.source, "updated_at": s.fetched_at.isoformat(), **k, "by_product": by_product}


def list_delayed_trains(min_delay: int = 15, product: str | None = None, limit: int = 15) -> dict[str, Any]:
    f = _snap().fleet
    df = f[f["delay_min"] >= int(min_delay)]
    if product:
        df = df[df["product"].str.contains(product, case=False, na=False)]
    df = df.sort_values("delay_min", ascending=False).head(max(1, min(int(limit), 50)))
    cols = ["train_code", "product", "line", "origin", "destination", "next_station", "delay_min", "fix_source"]
    return {"count_total": int((f["delay_min"] >= int(min_delay)).sum()), "trains": df[cols].to_dict("records")}


def get_train(train_code: str) -> dict[str, Any]:
    f = _snap().fleet
    df = f[f["train_code"] == str(train_code).strip()]
    if df.empty:
        return {"found": False, "train_code": train_code}
    r = df.iloc[0]
    return {"found": True, **{k: (v.isoformat() if isinstance(v, pd.Timestamp) else v)
                              for k, v in r.drop(labels=["timestamp"]).to_dict().items()
                              if not (isinstance(v, float) and pd.isna(v))}}


def list_incidents(nucleo: str | None = None, line: str | None = None, min_severity: int = 0,
                   limit: int = 10) -> dict[str, Any]:
    i = _snap().incidents
    df = i[i["severity"] >= int(min_severity)]
    if nucleo:
        df = df[df["nucleo"].str.contains(nucleo, case=False, na=False)]
    if line:
        df = df[df["lines"].apply(lambda ls: line.upper() in [x.upper() for x in ls])]
    df = df.head(max(1, min(int(limit), 30)))
    cols = ["id", "source", "title", "kind", "severity", "nucleo", "lines", "stations", "segments", "text"]
    return {"count_total": len(df), "incidents": df[cols].to_dict("records")}


def detect_anomalies(limit: int = 10) -> dict[str, Any]:
    s = _snap()
    alerts = anomalies.detect_all(s.fleet, s.incidents)
    return {"count_total": len(alerts), "alerts": [a.to_dict() for a in alerts[: max(1, min(int(limit), 30))]]}


def search_procedures(query: str, k: int = 3) -> dict[str, Any]:
    results = get_kb().search(query, k=k)
    return {"results": [{"citation": r.chunk.citation, "score": round(r.score, 3), "text": r.chunk.text}
                        for r in results]}


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "network_summary": network_summary,
    "list_delayed_trains": list_delayed_trains,
    "get_train": get_train,
    "list_incidents": list_incidents,
    "detect_anomalies": detect_anomalies,
    "search_procedures": search_procedures,
}

TOOL_SCHEMAS = [
    {"name": "network_summary",
     "description": "Resumen del estado de la red: nº de trenes, puntualidad, retraso medio, incidencias y desglose por producto.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "list_delayed_trains",
     "description": "Lista los trenes en circulación con retraso igual o mayor que min_delay minutos, opcionalmente filtrando por producto (AVE/Alta Velocidad, Alvia, Cercanías...).",
     "input_schema": {"type": "object", "properties": {
         "min_delay": {"type": "integer", "default": 15},
         "product": {"type": "string"},
         "limit": {"type": "integer", "default": 15}}}},
    {"name": "get_train",
     "description": "Detalle de un tren en circulación por su número (trainCode).",
     "input_schema": {"type": "object", "properties": {"train_code": {"type": "string"}}, "required": ["train_code"]}},
    {"name": "list_incidents",
     "description": "Incidencias y avisos activos de Cercanías/Rodalies. Filtros: nucleo (madrid, rodalies, valencia...), line (C3, R2...), min_severity (0-3).",
     "input_schema": {"type": "object", "properties": {
         "nucleo": {"type": "string"}, "line": {"type": "string"},
         "min_severity": {"type": "integer", "default": 0}, "limit": {"type": "integer", "default": 10}}}},
    {"name": "detect_anomalies",
     "description": "Ejecuta los detectores: retrasos anómalos, retrasos propagados y incidencias multiservicio. Devuelve alertas priorizadas.",
     "input_schema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}},
    {"name": "search_procedures",
     "description": "Busca en la base de conocimiento de procedimientos/protocolos. Devuelve fragmentos con su cita (documento § sección). Úsala siempre que recomiendes una actuación.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}, "k": {"type": "integer", "default": 3}},
                      "required": ["query"]}},
]


def run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name not in TOOLS:  # lista blanca
        return {"error": f"Herramienta no permitida: {name}"}
    try:
        return TOOLS[name](**(args or {}))
    except TypeError as exc:
        return {"error": f"Argumentos inválidos: {exc}"}
