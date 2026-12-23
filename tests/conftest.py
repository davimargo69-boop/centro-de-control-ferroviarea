import os

import pytest

os.environ["DATA_MODE"] = "sample"
os.environ["USE_LLM"] = "false"


@pytest.fixture(autouse=True)
def _tmp_metrics(tmp_path, monkeypatch):
    from ccf.config import settings
    object.__setattr__(settings, "metrics_db", tmp_path / "metrics.db")
    object.__setattr__(settings, "data_mode", "sample")
    object.__setattr__(settings, "use_llm", False)
    import ccf.data.repository as repo
    repo._repo = None
    yield
