"""Métricas del sistema y del dato, guardadas en SQLite.

Tablas:
- requests:     cada consulta al asistente (latencia, ok/error, tokens, herramientas, guardrail)
- fetches:      cada llamada a una fuente externa (latencia, ok/error)
- data_quality: estado del dato en cada refresco (nº trenes, retraso medio, % descartes...)
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any

import pandas as pd

from ccf.config import settings

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    ts REAL, kind TEXT, latency_ms REAL, ok INTEGER, error TEXT,
    mode TEXT, input_tokens INTEGER, output_tokens INTEGER,
    tools TEXT, blocked_by TEXT
);
CREATE TABLE IF NOT EXISTS fetches (
    ts REAL, source TEXT, latency_ms REAL, ok INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS data_quality (
    ts REAL, data_source TEXT, trains INTEGER, delayed_15 INTEGER,
    avg_delay REAL, max_delay INTEGER, incidents INTEGER, severe_incidents INTEGER,
    synthetic_positions_pct REAL, stale_positions_pct REAL
);
"""


@contextmanager
def _conn():
    settings.metrics_db.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        con = sqlite3.connect(settings.metrics_db)
        try:
            con.executescript(SCHEMA)
            yield con
            con.commit()
        finally:
            con.close()


def record_request(kind: str, latency_ms: float, ok: bool, *, error: str | None = None,
                   mode: str = "", input_tokens: int = 0, output_tokens: int = 0,
                   tools: list[str] | None = None, blocked_by: str | None = None) -> None:
    try:
        with _conn() as con:
            con.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (time.time(), kind, latency_ms, int(ok), error, mode,
                         input_tokens, output_tokens, json.dumps(tools or []), blocked_by))
    except sqlite3.Error:
        pass  # la monitorización nunca debe tumbar la app


def record_fetch(source: str, latency_ms: float, ok: bool, error: str | None = None) -> None:
    try:
        with _conn() as con:
            con.execute("INSERT INTO fetches VALUES (?,?,?,?,?)",
                        (time.time(), source, latency_ms, int(ok), error))
    except sqlite3.Error:
        pass


def record_data_quality(snapshot: Any) -> None:
    f, i = snapshot.fleet, snapshot.incidents
    n = len(f)
    now = pd.Timestamp.now(tz="UTC")
    stale = ((now - f["timestamp"]).dt.total_seconds() > 300).mean() * 100 if n else 0.0
    try:
        with _conn() as con:
            con.execute("INSERT INTO data_quality VALUES (?,?,?,?,?,?,?,?,?,?)", (
                time.time(), snapshot.source, n,
                int((f["delay_min"] >= settings.delay_warning_min).sum()) if n else 0,
                float(f["delay_min"].mean()) if n else 0.0,
                int(f["delay_min"].max()) if n else 0,
                len(i), int((i["severity"] >= 3).sum()) if len(i) else 0,
                float((f["fix_source"] == "synthetic").mean() * 100) if n else 0.0,
                float(stale),
            ))
    except sqlite3.Error:
        pass


def read_table(name: str, since_s: float = 24 * 3600) -> pd.DataFrame:
    if name not in {"requests", "fetches", "data_quality"}:
        raise ValueError(name)
    with _conn() as con:
        df = pd.read_sql_query(f"SELECT * FROM {name} WHERE ts >= ?", con, params=(time.time() - since_s,))
    if not df.empty:
        df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("Europe/Madrid")
    return df


def summary(since_s: float = 24 * 3600) -> dict[str, Any]:
    r = read_table("requests", since_s)
    f = read_table("fetches", since_s)
    out = {
        "requests": len(r),
        "errors": int((r["ok"] == 0).sum()) if len(r) else 0,
        "blocked": int(r["blocked_by"].notna().sum()) if len(r) else 0,
        "p50_ms": float(r["latency_ms"].quantile(0.5)) if len(r) else 0.0,
        "p95_ms": float(r["latency_ms"].quantile(0.95)) if len(r) else 0.0,
        "input_tokens": int(r["input_tokens"].sum()) if len(r) else 0,
        "output_tokens": int(r["output_tokens"].sum()) if len(r) else 0,
        "fetches": len(f),
        "fetch_errors": int((f["ok"] == 0).sum()) if len(f) else 0,
    }
    out["error_rate"] = out["errors"] / out["requests"] if out["requests"] else 0.0
    return out
