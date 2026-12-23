"""Detección de situaciones relevantes en la red.

Tres detectores deterministas (reglas explicables, sin "caja negra"):

1. Retraso anómalo por tren: supera el umbral de aviso Y es atípico respecto al resto
   de su producto (puntuación robusta con mediana y MAD).
2. Retraso propagado: varios trenes con retraso coinciden en la misma zona
   (celda de ~25 km) o en la misma próxima estación -> posible cuello de botella.
3. Incidencia multiservicio: incidencia grave (severidad >= 3, suspensión, bus
   alternativo) o que afecta a varias líneas/estaciones, cruzada con los trenes
   en circulación de esas líneas.

El agente usa estas alertas como punto de partida y las explica.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from ccf.config import settings

SEVERITY_ORDER = {"crítica": 3, "alta": 2, "media": 1, "baja": 0}


@dataclass
class Alert:
    kind: str            # retraso_anomalo | retraso_propagado | incidencia_multiservicio
    severity: str        # baja | media | alta | crítica
    title: str
    detail: str
    lat: float | None = None
    lon: float | None = None
    trains: list[str] = field(default_factory=list)
    query_hint: str = ""  # consulta sugerida para la base de conocimiento

    def to_dict(self) -> dict:
        return asdict(self)


def _robust_z(values: pd.Series) -> pd.Series:
    med = values.median()
    mad = (values - med).abs().median()
    if mad == 0:
        mad = max(values.std(ddof=0), 1.0)
    return 0.6745 * (values - med) / mad


def detect_train_anomalies(fleet: pd.DataFrame) -> list[Alert]:
    if fleet.empty:
        return []
    df = fleet.copy()
    df["z"] = df.groupby("product")["delay_min"].transform(
        lambda s: _robust_z(s) if len(s) >= 5 else pd.Series(np.zeros(len(s)), index=s.index))
    mask = (df["delay_min"] >= settings.delay_warning_min) & (
        (df["z"] >= 3.5) | (df["delay_min"] >= settings.delay_high_min))
    alerts = []
    for _, r in df[mask].sort_values("delay_min", ascending=False).iterrows():
        d = int(r["delay_min"])
        sev = "crítica" if d >= settings.delay_critical_min else "alta" if d >= settings.delay_high_min else "media"
        alerts.append(Alert(
            kind="retraso_anomalo", severity=sev,
            title=f"{r['product']} {r['train_code']}: +{d} min",
            detail=(f"{r['origin']} → {r['destination']}. Próxima parada: {r['next_station'] or 'n/d'}. "
                    f"Retraso {d} min" + (f" (z robusta {r['z']:.1f} frente a otros {r['product']})." if r["z"] > 0 else ".")),
            lat=float(r["lat"]), lon=float(r["lon"]), trains=[r["train_code"]],
            query_hint=f"protocolo retraso {sev} {d} minutos",
        ))
    return alerts


def detect_propagation(fleet: pd.DataFrame) -> list[Alert]:
    if fleet.empty:
        return []
    late = fleet[fleet["delay_min"] >= settings.delay_warning_min].copy()
    if late.empty:
        return []
    late["cell"] = (late["lat"] / 0.25).round().astype(int).astype(str) + ":" + \
                   (late["lon"] / 0.25).round().astype(int).astype(str)
    alerts, seen = [], set()
    for key in ("next_station", "cell"):
        for name, g in late.groupby(key):
            if not name or len(g) < settings.propagation_min_trains:
                continue
            ids = frozenset(g["train_code"])
            if ids in seen:
                continue
            seen.add(ids)
            avg = g["delay_min"].mean()
            where = f"la estación {name}" if key == "next_station" else \
                f"la zona de {g['next_station'].mode().iat[0] or g['origin'].iat[0]}"
            sev = "alta" if len(g) >= 5 or avg >= settings.delay_high_min else "media"
            alerts.append(Alert(
                kind="retraso_propagado", severity=sev,
                title=f"{len(g)} trenes con retraso en torno a {where}",
                detail=(f"Retraso medio {avg:.0f} min (máx. {g['delay_min'].max()} min). "
                        f"Productos: {', '.join(sorted(g['product'].unique()))}. "
                        "Posible propagación o cuello de botella."),
                lat=float(g["lat"].mean()), lon=float(g["lon"].mean()),
                trains=sorted(g["train_code"].tolist()),
                query_hint="propagación de retrasos varios trenes misma zona regulación",
            ))
    return alerts


def detect_incident_impact(incidents: pd.DataFrame, fleet: pd.DataFrame) -> list[Alert]:
    if incidents.empty:
        return []
    alerts = []
    for _, inc in incidents.iterrows():
        n_lines, n_st = len(inc["lines"]), len(inc["stations"]) + len(inc["segments"])
        serious = inc["severity"] >= 3 or inc["kind"] in {"bus", "suspension", "delay"}
        if not (serious or n_lines >= 2 or n_st >= 2):
            continue
        affected = pd.DataFrame()
        if not fleet.empty and inc["lines"]:
            affected = fleet[(fleet["line"].isin(inc["lines"])) &
                             ((fleet["nucleo"] == inc["nucleo"]) | (inc["nucleo"] == ""))]
        sev = "alta" if inc["severity"] >= 3 else "media"
        if inc["severity"] >= 3 and len(affected) >= 5:
            sev = "crítica"
        scope = ", ".join(inc["lines"]) or "sin línea"
        alerts.append(Alert(
            kind="incidencia_multiservicio", severity=sev,
            title=f"{inc['title'] or inc['source']} ({scope})",
            detail=(f"{inc['text'][:220]}{'…' if len(inc['text']) > 220 else ''} "
                    f"| Trenes en circulación en las líneas afectadas: {len(affected)}."),
            lat=None if pd.isna(inc["lat"]) else float(inc["lat"]),
            lon=None if pd.isna(inc["lon"]) else float(inc["lon"]),
            trains=affected["train_code"].tolist()[:20] if len(affected) else [],
            query_hint=("servicio alternativo por carretera" if inc["kind"] == "bus"
                        else "incidencia de infraestructura afecta varios servicios"),
        ))
    return alerts


def detect_all(fleet: pd.DataFrame, incidents: pd.DataFrame) -> list[Alert]:
    alerts = detect_train_anomalies(fleet) + detect_propagation(fleet) + \
        detect_incident_impact(incidents, fleet)
    return sorted(alerts, key=lambda a: SEVERITY_ORDER.get(a.severity, 0), reverse=True)


def network_kpis(fleet: pd.DataFrame, incidents: pd.DataFrame) -> dict:
    n = len(fleet)
    return {
        "trains": n,
        "on_time_pct": float((fleet["delay_min"] < 5).mean() * 100) if n else 0.0,
        "delayed_15": int((fleet["delay_min"] >= settings.delay_warning_min).sum()) if n else 0,
        "avg_delay": float(fleet["delay_min"].mean()) if n else 0.0,
        "max_delay": int(fleet["delay_min"].max()) if n else 0,
        "incidents": len(incidents),
        "severe_incidents": int((incidents["severity"] >= 3).sum()) if len(incidents) else 0,
    }
