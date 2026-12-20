from ccf.rag.knowledge_base import get_kb


def test_retrieves_relevant_section_with_citation():
    res = get_kb().search("medidas para contener la propagación de retrasos", k=3)
    assert res
    assert any("PR-02" in r.chunk.citation for r in res)
    assert "§" in res[0].chunk.citation


def test_alternative_transport():
    res = get_kb().search("servicio alternativo por carretera autobuses", k=1)
    assert "PR-05" in res[0].chunk.citation


def test_irrelevant_query_returns_nothing():
    assert get_kb().search("receta de tortilla de patatas") == []
