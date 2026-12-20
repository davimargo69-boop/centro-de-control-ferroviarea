FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml requirements.txt ./
COPY src ./src
RUN pip install -r requirements.txt && pip install --no-deps .

COPY app ./app
COPY knowledge_base ./knowledge_base
COPY data/sample ./data/sample
COPY .streamlit ./.streamlit

RUN useradd -m appuser && mkdir -p /app/data/processed /data && chown -R appuser /app /data
USER appuser

ENV METRICS_DB=/data/metrics.db
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app/Panel.py", "--server.port=8501", "--server.address=0.0.0.0"]
