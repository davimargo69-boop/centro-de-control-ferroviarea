"""Configuración central. Todo se lee de variables de entorno (.env), nunca del código."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "si", "sí"}


@dataclass(frozen=True)
class Settings:
    # Fuentes de datos
    radar_base_url: str = os.getenv("RADAR_BASE_URL", "https://radardetrenes.com/api/v1")
    trenalia_base_url: str = os.getenv("TRENALIA_BASE_URL", "https://trenalia.org/api/v1")
    data_mode: str = os.getenv("DATA_MODE", "auto")  # auto | live | sample
    http_timeout_s: float = float(os.getenv("HTTP_TIMEOUT_S", "10"))
    cache_ttl_s: int = int(os.getenv("CACHE_TTL_S", "30"))
    user_agent: str = os.getenv("USER_AGENT", "centro-control-ferroviario/1.0 (proyecto academico)")

    # Umbrales de detección
    delay_warning_min: int = int(os.getenv("DELAY_WARNING_MIN", "15"))
    delay_high_min: int = int(os.getenv("DELAY_HIGH_MIN", "30"))
    delay_critical_min: int = int(os.getenv("DELAY_CRITICAL_MIN", "60"))
    propagation_min_trains: int = int(os.getenv("PROPAGATION_MIN_TRAINS", "3"))

    # LLM
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY") or None
    llm_model: str = os.getenv("LLM_MODEL", "claude-haiku-5-5")
    llm_max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "1200"))
    agent_max_steps: int = int(os.getenv("AGENT_MAX_STEPS", "6"))
    use_llm: bool = _bool("USE_LLM", True)

    # Rutas
    sample_dir: Path = ROOT_DIR / "data" / "sample"
    processed_dir: Path = ROOT_DIR / "data" / "processed"
    knowledge_dir: Path = ROOT_DIR / "knowledge_base"
    metrics_db: Path = field(default_factory=lambda: Path(os.getenv("METRICS_DB", str(ROOT_DIR / "data" / "metrics.db"))))

    @property
    def llm_enabled(self) -> bool:
        return self.use_llm and bool(self.anthropic_api_key)


settings = Settings()
