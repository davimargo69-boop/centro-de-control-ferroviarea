"""Punto único de acceso a los datos de la red (caché + modo en vivo/muestra)."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import pandas as pd

from ccf.config import settings
from ccf.data import cleaning, sources
from ccf.monitoring import metrics


@dataclass
class NetworkSnapshot:
    fleet: pd.DataFrame
    incidents: pd.DataFrame
    source: str          # "live" | "sample" | "mixed"
    fetched_at: datetime


class NetworkRepository:
    def __init__(self, mode: str | None = None, ttl_s: int | None = None):
        self.mode = mode or settings.data_mode
        self.ttl_s = settings.cache_ttl_s if ttl_s is None else ttl_s
        self._lock = threading.Lock()
        self._cache: NetworkSnapshot | None = None
        self._cache_t = 0.0

    def snapshot(self, force: bool = False) -> NetworkSnapshot:
        with self._lock:
            if not force and self._cache and time.time() - self._cache_t < self.ttl_s:
                return self._cache
            snap = self._load()
            self._cache, self._cache_t = snap, time.time()
            metrics.record_data_quality(snap)
            return snap

    def _load(self) -> NetworkSnapshot:
        used = []
        fleet_raw = self._get(sources.fetch_fleet, "fleet_sample.json", used)
        inc_raw = self._get(sources.fetch_incidents, "incidents_sample.json", used)
        source = used[0] if len(set(used)) == 1 else "mixed"
        return NetworkSnapshot(
            fleet=cleaning.clean_fleet(fleet_raw),
            incidents=cleaning.clean_incidents(inc_raw),
            source=source,
            fetched_at=datetime.now(UTC),
        )

    def _get(self, fetch, sample_name: str, used: list[str]) -> dict:
        if self.mode != "sample":
            try:
                data = fetch()
                used.append("live")
                return data
            except sources.SourceError:
                if self.mode == "live":
                    raise
        used.append("sample")
        return sources.load_sample(sample_name)


_repo: NetworkRepository | None = None


def get_repository() -> NetworkRepository:
    global _repo
    if _repo is None:
        _repo = NetworkRepository()
    return _repo
