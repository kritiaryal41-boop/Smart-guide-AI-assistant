import sys
from types import SimpleNamespace

from app.config import settings
from app import agents


def test_crew_uses_configured_gemini_key_and_model(monkeypatch):
    observed = {}

    class FakeLLM:
        def __init__(self, **kwargs):
            observed["llm"] = kwargs

    class FakeAgent:
        def __init__(self, **kwargs):
            observed.setdefault("agents", []).append(kwargs)

    class FakeTask:
        def __init__(self, **kwargs):
            pass

    class FakeCrew:
        def __init__(self, **kwargs):
            observed["crew"] = kwargs

        def kickoff(self):
            return "Gemini-generated guide"

    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini/test-model")
    monkeypatch.setitem(
        sys.modules,
        "crewai",
        SimpleNamespace(
            Agent=FakeAgent,
            Crew=FakeCrew,
            LLM=FakeLLM,
            Process=SimpleNamespace(sequential="sequential"),
            Task=FakeTask,
        ),
    )

    result = agents.draft_guide("LangGraph", "Beginner", "# LangGraph\nStores state.", "- Basics", None)

    assert result == "Gemini-generated guide"
    assert observed["llm"] == {"model": "gemini/test-model", "api_key": "test-gemini-key"}
    assert len(observed["agents"]) == 4
    assert all(agent["llm"] is not None for agent in observed["agents"])
