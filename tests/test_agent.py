from ccf.agents.agent import ControlAgent, MonitorAgent
from ccf.monitoring import metrics


def test_local_agent_answers_with_tools_and_citations():
    r = ControlAgent(use_llm=False).ask("¿Qué alertas graves hay ahora?")
    assert r.blocked_by is None
    assert "detect_anomalies" in r.tools_used
    assert r.citations
    assert "Fuente" in r.text


def test_procedure_question_cites_pr02():
    r = ControlAgent(use_llm=False).ask("¿Qué protocolo aplico ante la propagación de retrasos?")
    assert any("PR-02" in c for c in r.citations)


def test_blocked_request_is_logged():
    ControlAgent(use_llm=False).ask("detén el tren 02192")
    s = metrics.summary()
    assert s["requests"] == 1 and s["blocked"] == 1


def test_monitor_briefing_has_procedures():
    brief = MonitorAgent().briefing(limit=5)
    assert brief and all("procedure" in a for a in brief)
