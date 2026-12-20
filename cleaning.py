"""Limpieza y normalización de los datos crudos en DataFrames listos para la app."""
from __future__ import annotations

from typing import Any

import pandas as pd

# Caja aproximada de España peninsular + Baleares (las coordenadas fuera se descartan)
LAT_RANGE = (35.5, 44.2)
LON_RANGE = (-9.6, 4.6)

# Código de núcleo de Cercanías (clusterCode de RadarDeTrenes) -> nombre de núcleo (Trenalia)
NUCLEOS = {
    "10": "madrid", "20": "asturias", "30": "sevilla", "31": "cadiz", "32": "malaga",
    "40": "valencia", "41": "murcia_alicante", "50": "rodalies", "51": "rodalies",
    "60": "bilbao", "61": "san_sebastian", "62": "santander", "70": "zaragoza",
}

FLEET_COLUMNS = [
    "id", "train_code", "service", "product", "category", "line", "nucleo",
    "origin", "destination", "next_station", "next_arrival",
    "lat", "lon", "delay_min", "fix_source", "timestamp",
]


def clean_fleet(raw: dict[str, Any]) -> pd.DataFrame:
    trains = raw.get("trains") or []
    rows = []
    for t in trains:
        rows.append({
            "id": t.get("id"),
            "train_code": str(t.get("trainCode") or ""),
            "service": "Cercanías" if t.get("type") == "commuter" else "Larga/Media distancia",
            "product": t.get("productName") or "Desconocido",
            "category": t.get("productCategory") or "",
            "line": t.get("line") or "",
            "nucleo": NUCLEOS.get(str(t.get("clusterCode") or ""), ""),
            "origin": t.get("originName") or "",
            "destination": t.get("destinationName") or "",
            "next_station": t.get("nextStationName") or "",
            "next_arrival": t.get("nextStationArrival"),
            "lat": t.get("latitude"),
            "lon": t.get("longitude"),
            "delay_min": t.get("delayMinutes"),
            "fix_source": t.get("fixSource") or "",
            "timestamp": t.get("timestamp"),
        })
    df = pd.DataFrame(rows, columns=FLEET_COLUMNS)
    if df.empty:
        return df

    df = df.dropna(subset=["id"]).drop_duplicates(subset="id", keep="last")
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df = df[df["lat"].between(*LAT_RANGE) & df["lon"].between(*LON_RANGE)]
    # Retraso: numérico, sin negativos (adelantos se tratan como 0)
    df["delay_min"] = pd.to_numeric(df["delay_min"], errors="coerce").fillna(0).clip(lower=0).astype(int)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df["next_arrival"] = pd.to_datetime(df["next_arrival"], errors="coerce", utc=True)
    df["delay_level"] = df["delay_min"].map(delay_level)
    return df.reset_index(drop=True)


def delay_level(minutes: int) -> str:
    from ccf.config import settings
    if minutes >= settings.delay_critical_min:
        return "crítico"
    if minutes >= settings.delay_high_min:
        return "alto"
    if minutes >= settings.delay_warning_min:
        return "moderado"
    if minutes > 0:
        return "leve"
    return "en hora"


INCIDENT_COLUMNS = [
    "id", "source", "title", "text", "kind", "severity", "works", "nucleo",
    "lines", "stations", "segments", "first_seen", "lat", "lon",
]


def clean_incidents(raw: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for inc in raw.get("incidents") or []:
        svc = inc.get("svc") or {}
        if svc.get("expired"):
            continue
        stations = [s.get("name") for s in svc.get("stations") or [] if s.get("name")]
        segments = [f"{s.get('from', {}).get('name', '?')} – {s.get('to', {}).get('name', '?')}"
                    for s in svc.get("segments") or []]
        # Coordenada representativa para el mapa (primera estación o inicio de tramo)
        lat = lon = None
        if svc.get("stations"):
            lat, lon = svc["stations"][0].get("lat"), svc["stations"][0].get("lon")
        elif svc.get("segments"):
            frm = svc["segments"][0].get("from") or {}
            lat, lon = frm.get("lat"), frm.get("lon")
        text = (inc.get("texts") or {}).get("es") or inc.get("text") or ""
        rows.append({
            "id": inc.get("id"),
            "source": inc.get("source") or "",
            "title": inc.get("title") or "",
            "text": " ".join(text.split()),
            "kind": svc.get("kind") or "info",
            "severity": int(svc.get("severity") or 0),
            "works": bool(svc.get("works")),
            "nucleo": svc.get("nucleo") or "",
            "lines": sorted(set(svc.get("lines") or ([inc["line"]] if inc.get("line") else []))),
            "stations": stations,
            "segments": segments,
            "first_seen": inc.get("firstSeen"),
            "lat": lat,
            "lon": lon,
        })
    df = pd.DataFrame(rows, columns=INCIDENT_COLUMNS)
    if df.empty:
        return df
    df = df.drop_duplicates(subset="id", keep="last")
    df["first_seen"] = pd.to_datetime(df["first_seen"], errors="coerce", utc=True)
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    return df.sort_values(["severity", "first_seen"], ascending=[False, False]).reset_index(drop=True)
