# 🚆 Centro de Control Ferroviario con IA agéntica

Aplicación que monitoriza en tiempo real la red ferroviaria española, **detecta situaciones anómalas**
(retrasos atípicos, retrasos que se propagan, incidencias que afectan a varios servicios), las
**explica y las relaciona con el procedimiento aplicable** de una base de conocimiento, y permite
**consultar en lenguaje natural** el estado de la red y los protocolos.

> Inspirado en [Trenes.pro](https://trenes.pro/): aquella muestra lo que ocurre; esta añade la capa que
> interpreta, prioriza y propone acciones.

## Componentes

| Requisito | Implementación |
|---|---|
| **Datos** | RadarDeTrenes `/fleet` (posición y retraso de ~380 trenes) + Trenalia `/incidents` (avisos de Renfe Cercanías y Rodalies). Limpieza en `src/ccf/data/cleaning.py`. Caché con TTL y respaldo automático a instantáneas locales (`data/sample`). |
| **Agentes** | `MonitorAgent` (proactivo: detecta, prioriza y asocia procedimiento) y `ControlAgent` (conversacional con *tool use*). 6 herramientas de solo lectura. |
| **Guardrails** | Entrada: inyección de instrucciones, acciones operativas, datos personales, fuera de ámbito, longitud. Salida: bloqueo de afirmaciones de acciones ejecutadas + aviso de uso informativo. Diseño: lista blanca de herramientas y límite de pasos. |
| **RAG** | `knowledge_base/*.md` indexado por secciones con TF-IDF; cada respuesta cita `[Documento § Sección]`. |
| **UI** | Streamlit: Panel (KPIs, mapa, alertas, retrasos, incidencias), Consulta (chat), Monitorización. |
| **Monitorización** | SQLite: peticiones, latencias p50/p95, errores, tokens, bloqueos de guardrails, llamadas a fuentes y calidad del dato. |
| **Contenedores** | `Dockerfile` + `docker-compose.yml` (un solo comando). |
| **CI/CD** | GitHub Actions: lint (ruff) + tests (pytest) + build y publicación de la imagen en GHCR. |

## Arquitectura

```mermaid
flowchart LR
  subgraph Fuentes
    R[RadarDeTrenes /fleet]
    T[Trenalia /incidents]
    S[(data/sample)]
  end
  R & T --> C[Limpieza y normalización]
  S -. respaldo .-> C
  C --> Repo[Repositorio con caché]
  Repo --> D[Detectores de anomalías]
  KB[(knowledge_base .md)] --> RAG[RAG TF-IDF]
  D --> MA[MonitorAgent]
  RAG --> MA
  Repo & D & RAG --> TOOLS[Herramientas solo lectura]
  TOOLS --> CA[ControlAgent LLM / modo local]
  G[Guardrails] --- CA
  MA & CA --> UI[Streamlit UI]
  CA & Repo --> M[(Métricas SQLite)] --> UI
```

## Puesta en marcha

### Opción A · Docker (un comando)
```bash
cp .env.example .env        # opcional: añade ANTHROPIC_API_KEY
docker compose up --build
```
Abrir http://localhost:8501

### Opción B · Local
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt && pip install -e .
cp .env.example .env
streamlit run app/Panel.py
```

### Modo LLM vs. modo local
- Con `ANTHROPIC_API_KEY` el `ControlAgent` usa un LLM que decide qué herramientas llamar.
- Sin clave funciona en **modo local** (enrutador de intenciones sobre las mismas herramientas). Así la
  app es siempre ejecutable, testeable y sin coste. Si el LLM falla, se degrada automáticamente a modo local.

## Estructura
```
app/                    UI Streamlit (Panel, Consulta, Monitorización)
src/ccf/
  config.py             configuración desde .env
  data/                 fuentes HTTP, limpieza, repositorio con caché
  analytics/            detectores de anomalías y KPIs
  rag/                  base de conocimiento y búsqueda
  agents/               herramientas, guardrails y agentes
  monitoring/           métricas en SQLite
knowledge_base/         procedimientos (Markdown) para el RAG
data/sample/            instantáneas reales para funcionar sin conexión
scripts/snapshot.py     descarga y guarda dato crudo y procesado
tests/                  pruebas unitarias (pytest)
```

## Detección de anomalías
1. **Retraso anómalo**: retraso ≥ 15 min y atípico frente a su producto (z robusta con mediana/MAD ≥ 3,5) o ≥ 30 min.
2. **Retraso propagado**: ≥ 3 trenes con ≥ 15 min hacia la misma estación o en la misma celda de ~25 km.
3. **Incidencia multiservicio**: severidad ≥ 3, suspensión o bus alternativo, o varias líneas/estaciones; se cruza con los trenes en circulación de esas líneas.

Umbrales configurables en `.env`.

## Pruebas
```bash
pytest -q        # 29 pruebas: limpieza, detectores, RAG, guardrails, agente (incluido bucle LLM simulado)
ruff check src app tests scripts
```

## Datos y atribución
Datos de **Renfe** y **Adif** obtenidos a través de [RadarDeTrenes](https://radardetrenes.com) y
[Trenalia](https://trenalia.org) (Ley 37/2007 de reutilización de la información del sector público).
Cartografía © OpenStreetMap. Respeta los límites de uso de RadarDeTrenes (`/fleet`: 10 peticiones/min por IP; la caché de 30 s los cumple).
**Uso informativo: no apto para la seguridad ferroviaria.**

Los documentos de `knowledge_base/` son procedimientos de referencia elaborados para este proyecto académico,
no normativa oficial de Adif ni Renfe.

## Limitaciones conocidas
- Las incidencias disponibles de forma abierta son sobre todo de Cercanías/Rodalies; las de larga distancia no se cruzan con trenes concretos.
- Parte de las posiciones son estimadas por la fuente (`fixSource = synthetic`); la app lo indica.
- El RAG con TF-IDF depende del vocabulario; con un corpus grande convendría usar embeddings.
