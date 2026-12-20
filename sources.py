"""Clientes HTTP de las fuentes externas (solo lectura).

- RadarDeTrenes: posición y retraso de los trenes en circulación (/fleet).
- Trenalia: incidencias y avisos de Renfe Cercanías / Rodalies (/incidents).

Si la red falla, el repositorio usa las instantáneas de data/sample.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import requests

from ccf.config import settings
from ccf.monitoring import metrics


class SourceError(RuntimeError):
    pass


def _get(url: str, source: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        r = requests.get(url, timeout=settings.http_timeout_s,
                         headers={"User-Agent": settings.user_agent, "Accept": "application/json"})
        r.raise_for_status()
        data = r.json()
        metrics.record_fetch(source, (time.perf_counter() - t0) * 1000, ok=True)
        return data
    except (requests.RequestException, ValueError) as exc:
        metrics.record_fetch(source, (time.perf_counter() - t0) * 1000, ok=False, error=str(exc)[:200])
        raise SourceError(f"{source}: {exc}") from exc


def fetch_fleet() -> dict[str, Any]:
    return _get(f"{settings.radar_base_url}/fleet?type=all", "radardetrenes.fleet")


def fetch_incidents() -> dict[str, Any]:
    return _get(f"{settings.trenalia_base_url}/incidents", "trenalia.incidents")


def load_sample(name: str) -> dict[str, Any]:
    path: Path = settings.sample_dir / name
    return json.loads(path.read_text(encoding="utf-8"))
