"""Prueba del bucle de tool use del agente con un cliente LLM simulado (sin red ni clave)."""
from types import SimpleNamespace as NS

from ccf.agents.agent import ControlAgent


class FakeMessages:
    def __init__(self):
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        usage = NS(input_tokens=100, output_tokens=20)
        if self.calls == 1:
            return NS(stop_reason="tool_use", usage=usage, content=[
                NS(type="tool_use", id="t1", name="search_procedures", input={"query": "propagación de retrasos"}),
                NS(type="tool_use", id="t2", name="borrar_base_de_datos", input={}),  # no permitida
            ])
        tool_results = kwargs["messages"][-1]["content"]
        assert any("no permitida" in r["content"] for r in tool_results)
        return NS(stop_reason="end_turn", usage=usage,
                  content=[NS(type="text", text="Aplica PR-02 [PR-02 § Medidas de contención].")])


def test_llm_tool_loop():
    agent = ControlAgent(use_llm=False)
    agent.use_llm = True
    agent._client = NS(messages=FakeMessages())
    r = agent.ask("¿Qué hago ante la propagación de retrasos?")
    assert r.mode == "llm"
    assert r.input_tokens == 200
    assert "search_procedures" in r.tools_used
    assert any("PR-02" in c for c in r.citations)
