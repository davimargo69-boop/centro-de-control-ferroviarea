"""RAG ligero: indexa los .md de knowledge_base/ por secciones y recupera con TF-IDF.

Se eligió TF-IDF (scikit-learn) en lugar de embeddings neuronales porque:
- funciona sin GPU, sin descargar modelos y sin coste por consulta,
- el corpus es pequeño y técnico (vocabulario muy específico),
- es explicable: se puede ver qué términos han hecho coincidir.
La interfaz `search()` permite cambiarlo por embeddings sin tocar al agente.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ccf.config import settings

SPANISH_STOPWORDS = frozenset(
    "a al algo ante antes como con contra cual cuando de del desde donde durante e el ella ellos en "
    "entre era es esa ese eso esta este esto fue ha hay la las le les lo los mas me mi muy no nos o "
    "otra otro para pero por que se sea segun si sin sobre son su sus tambien te tiene un una uno unos "
    "y ya qué cómo cuál".split()
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class Chunk:
    doc: str
    section: str
    text: str

    @property
    def citation(self) -> str:
        return f"{self.doc} § {self.section}"


@dataclass
class SearchResult:
    chunk: Chunk
    score: float


def load_chunks(folder: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        title_match = re.search(r"^# (.+)$", raw, flags=re.MULTILINE)
        doc = title_match.group(1).strip() if title_match else path.stem
        parts = re.split(r"^## ", raw, flags=re.MULTILINE)
        intro = re.sub(r"^# .+$", "", parts[0], flags=re.MULTILINE).strip()
        if intro:
            chunks.append(Chunk(doc, "Introducción", intro))
        for part in parts[1:]:
            header, _, body = part.partition("\n")
            if body.strip():
                chunks.append(Chunk(doc, header.strip(), body.strip()))
    return chunks


class KnowledgeBase:
    def __init__(self, folder: Path | None = None):
        self.chunks = load_chunks(folder or settings.knowledge_dir)
        self.vectorizer = TfidfVectorizer(preprocessor=_normalize, stop_words=list(SPANISH_STOPWORDS),
                                          ngram_range=(1, 2), sublinear_tf=True)
        corpus = [f"{c.doc} {c.section} {c.section} {c.text}" for c in self.chunks]
        self.matrix = self.vectorizer.fit_transform(corpus) if corpus else None

    def search(self, query: str, k: int = 3, min_score: float = 0.05) -> list[SearchResult]:
        if self.matrix is None or not query.strip():
            return []
        sims = cosine_similarity(self.vectorizer.transform([query]), self.matrix)[0]
        order = sims.argsort()[::-1][:k]
        return [SearchResult(self.chunks[i], float(sims[i])) for i in order if sims[i] >= min_score]


@lru_cache(maxsize=1)
def get_kb() -> KnowledgeBase:
    return KnowledgeBase()
