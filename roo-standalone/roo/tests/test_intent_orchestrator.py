"""
Phase 4 — intent expansion + orchestrator tests.

Verifies, against mocked T3 calls:
  1. expand_intent parses well-formed JSON, fenced JSON, and JSON embedded in prose
  2. expand_intent constrains primary/secondary to the supplied skill list
  3. expand_intent's failure modes return passthrough (single-intent, no clarification)
  4. orchestrator fans out to multiple skills and runs the synthesis pass
  5. orchestrator handles missing/unresolvable intents without crashing
  6. agent.handle_mention paths:
        - T0 fast-path still bypasses intent expansion entirely
        - clarification path returns the question and stops
        - multi-intent path goes through the orchestrator
        - single-intent path resolves to a skill via passthrough
"""
from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules.setdefault("frontmatter", SimpleNamespace(load=lambda *args, **kwargs: None))

# Importing roo.skills.executor pulls in the full executor module; for the
# agent-level tests we stub it the same way test_agent_routing.py does so the
# heavy import graph (httpx, pgvector, etc.) is avoided.
fake_executor_module = types.ModuleType("roo.skills.executor")


class _StubSkillResult:
    def __init__(self, success: bool, message: str, data: Any = None,
                 blocks: Any = None, suppress_post: bool = False, error: Any = None):
        self.success = success
        self.message = message
        self.data = data
        self.blocks = blocks
        self.suppress_post = suppress_post
        self.error = error


class _StubSkillExecutor:
    def __init__(self):
        self.calls: List[Dict[str, Any]] = []

    async def execute(self, *, skill, text, user_id, channel_id=None,
                      thread_ts=None, thread_history=None, param_overrides=None, **kwargs):
        self.calls.append({
            "skill": skill.name,
            "text": text,
            "user_id": user_id,
            "channel_id": channel_id,
            "thread_ts": thread_ts,
            "param_overrides": param_overrides,
        })
        return _StubSkillResult(success=True, message=f"[{skill.name}] handled '{text}'")


fake_executor_module.SkillExecutor = _StubSkillExecutor
fake_executor_module.SkillResult = _StubSkillResult
sys.modules["roo.skills.executor"] = fake_executor_module

from roo import intent as intent_module  # noqa: E402
from roo import orchestrator as orchestrator_module  # noqa: E402
from roo.agent import RooAgent  # noqa: E402
from roo.intent import IntentExpansion, expand_intent  # noqa: E402
from roo.orchestrator import OrchestrationResult, orchestrate, single_intent_passthrough  # noqa: E402
from roo.skills.loader import Skill  # noqa: E402


# ---------------------- helpers ----------------------

def _make_skill(name: str, trigger_keywords: Optional[List[str]] = None) -> Skill:
    return Skill(
        name=name,
        description=f"{name} skill",
        content="",
        path=Path("."),
        trigger_keywords=trigger_keywords or [],
    )


def _make_agent(skills: List[Skill]) -> RooAgent:
    agent = object.__new__(RooAgent)
    agent.skills = skills
    agent.skill_executor = _StubSkillExecutor()
    agent._thread_skill_context = {}
    return agent


def _llm_response(content: str) -> SimpleNamespace:
    return SimpleNamespace(content=content, model="gpt-5.5", usage=None)


def _patch_chat(monkeypatch, target_module, content: str):
    """Patch the chat coroutine in a single target module."""
    async def fake_chat(_messages, **_kwargs):
        return _llm_response(content)
    monkeypatch.setattr(target_module, "chat", fake_chat)


# ---------------------- expand_intent ----------------------

def test_expand_intent_parses_clean_json(monkeypatch):
    payload = (
        '{"primary_intent":"mlai-points","secondary_intents":["luma-events"],'
        '"clarification_needed":false,"clarification_question":null,"complexity_tier":"T3"}'
    )
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent(
        "book me in and pull luma stats",
        thread=None,
        available_skills=["mlai-points", "luma-events", "content-factory"],
    ))

    assert result.primary_intent == "mlai-points"
    assert result.secondary_intents == ["luma-events"]
    assert result.is_multi_intent
    assert result.clarification_needed is False
    assert result.complexity_tier == "T3"


def test_expand_intent_strips_code_fences(monkeypatch):
    payload = '```json\n{"primary_intent":"mlai-points","secondary_intents":[],"complexity_tier":"T2"}\n```'
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent("points", available_skills=["mlai-points"]))
    assert result.primary_intent == "mlai-points"
    assert result.secondary_intents == []
    assert result.is_multi_intent is False


def test_expand_intent_extracts_json_from_prose(monkeypatch):
    payload = 'Here is the plan: {"primary_intent":"mlai-points","secondary_intents":[]} cheers'
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent("balance", available_skills=["mlai-points"]))
    assert result.primary_intent == "mlai-points"


def test_expand_intent_filters_unknown_skills(monkeypatch):
    payload = (
        '{"primary_intent":"mlai-points","secondary_intents":["not-a-real-skill","luma-events"],'
        '"clarification_needed":false,"complexity_tier":"T3"}'
    )
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent(
        "do stuff",
        available_skills=["mlai-points", "luma-events"],
    ))

    assert result.primary_intent == "mlai-points"
    assert result.secondary_intents == ["luma-events"]


def test_expand_intent_replaces_unknown_primary_with_fallback(monkeypatch):
    payload = '{"primary_intent":"hallucinated","secondary_intents":[],"complexity_tier":"T2"}'
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent(
        "anything",
        available_skills=["mlai-points", "luma-events"],
    ))
    # Falls back to the first allowed skill rather than letting a hallucinated slug through.
    assert result.primary_intent == "mlai-points"


def test_expand_intent_drops_clarification_without_question(monkeypatch):
    payload = '{"primary_intent":"mlai-points","secondary_intents":[],"clarification_needed":true,"clarification_question":null}'
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent("points?", available_skills=["mlai-points"]))
    # Caller must not be asked to post an empty clarification.
    assert result.clarification_needed is False
    assert result.clarification_question is None


def test_expand_intent_preserves_clarification_with_question(monkeypatch):
    payload = (
        '{"primary_intent":"mlai-points","secondary_intents":[],'
        '"clarification_needed":true,"clarification_question":"Whose balance — yours or someone else?"}'
    )
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent("check balance", available_skills=["mlai-points"]))
    assert result.clarification_needed is True
    assert "Whose balance" in result.clarification_question


def test_expand_intent_returns_passthrough_on_garbage_response(monkeypatch):
    _patch_chat(monkeypatch, intent_module, "I don't think so")

    result = asyncio.run(expand_intent("hello", available_skills=["mlai-points"]))
    assert result.primary_intent == "mlai-points"  # falls back to first allowed skill
    assert result.is_multi_intent is False
    assert result.clarification_needed is False


def test_expand_intent_returns_passthrough_on_chat_failure(monkeypatch):
    async def boom(_messages, **_kwargs):
        raise RuntimeError("api down")
    monkeypatch.setattr(intent_module, "chat", boom)

    result = asyncio.run(expand_intent("hello", available_skills=["mlai-points"]))
    assert result.primary_intent == "mlai-points"
    assert result.is_multi_intent is False


def test_expand_intent_dedupes_secondary_against_primary(monkeypatch):
    payload = (
        '{"primary_intent":"mlai-points","secondary_intents":["mlai-points","luma-events"],'
        '"complexity_tier":"T3"}'
    )
    _patch_chat(monkeypatch, intent_module, payload)

    result = asyncio.run(expand_intent(
        "x",
        available_skills=["mlai-points", "luma-events"],
    ))
    assert result.secondary_intents == ["luma-events"]


# ---------------------- orchestrator ----------------------

def test_single_intent_passthrough_returns_matching_skill():
    skills = [_make_skill("mlai-points"), _make_skill("luma-events")]
    expansion = IntentExpansion(primary_intent="mlai-points", secondary_intents=[])

    matched = single_intent_passthrough(expansion, skills)
    assert matched is not None
    assert matched.name == "mlai-points"


def test_single_intent_passthrough_returns_none_when_multi_intent():
    skills = [_make_skill("mlai-points")]
    expansion = IntentExpansion(primary_intent="mlai-points", secondary_intents=["luma-events"])
    assert single_intent_passthrough(expansion, skills) is None


def test_orchestrator_fans_out_and_synthesises(monkeypatch):
    skills = [_make_skill("mlai-points"), _make_skill("luma-events")]
    executor = _StubSkillExecutor()
    expansion = IntentExpansion(
        primary_intent="mlai-points",
        secondary_intents=["luma-events"],
        complexity_tier="T3",
    )
    _patch_chat(monkeypatch, orchestrator_module, "Booked you in. Pulled the Luma CSV — 42 attendees.")

    result = asyncio.run(orchestrate(
        expansion=expansion,
        skills=skills,
        skill_executor=executor,
        text="book me in and give me luma counts",
        user_id="U1",
    ))

    assert isinstance(result, OrchestrationResult)
    assert result.primary_skill == "mlai-points"
    assert {step.skill_name for step in result.steps} == {"mlai-points", "luma-events"}
    assert all(step.succeeded for step in result.steps)
    assert "Booked" in result.message and "Luma" in result.message
    # Both skills got invoked exactly once.
    assert sorted(call["skill"] for call in executor.calls) == ["luma-events", "mlai-points"]


def test_orchestrator_returns_honest_message_when_no_skill_matches(monkeypatch):
    skills = [_make_skill("mlai-points")]
    executor = _StubSkillExecutor()
    expansion = IntentExpansion(
        primary_intent="ghost-skill",
        secondary_intents=["another-ghost"],
        complexity_tier="T3",
    )
    # Synthesis chat should not be reached, but stub it anyway.
    _patch_chat(monkeypatch, orchestrator_module, "should not be used")

    result = asyncio.run(orchestrate(
        expansion=expansion,
        skills=skills,
        skill_executor=executor,
        text="ambiguous",
        user_id="U1",
    ))

    assert result.primary_skill is None
    assert result.steps == []
    assert "couldn't match" in result.message
    assert executor.calls == []


def test_orchestrator_falls_back_to_concatenation_on_synthesis_failure(monkeypatch):
    skills = [_make_skill("mlai-points"), _make_skill("luma-events")]
    executor = _StubSkillExecutor()
    expansion = IntentExpansion(
        primary_intent="mlai-points",
        secondary_intents=["luma-events"],
    )

    async def boom(_messages, **_kwargs):
        raise RuntimeError("synthesis api down")
    monkeypatch.setattr(orchestrator_module, "chat", boom)

    result = asyncio.run(orchestrate(
        expansion=expansion,
        skills=skills,
        skill_executor=executor,
        text="multi-intent",
        user_id="U1",
    ))

    # Concatenation fallback preserves both skill messages.
    assert "[mlai-points]" in result.message
    assert "[luma-events]" in result.message


def test_orchestrator_resolves_underscore_slug_variants(monkeypatch):
    skills = [_make_skill("mlai-points"), _make_skill("luma-events")]
    executor = _StubSkillExecutor()
    expansion = IntentExpansion(
        primary_intent="mlai_points",
        secondary_intents=["luma_events"],
    )
    _patch_chat(monkeypatch, orchestrator_module, "ok")

    result = asyncio.run(orchestrate(
        expansion=expansion,
        skills=skills,
        skill_executor=executor,
        text="x",
        user_id="U1",
    ))
    assert {step.skill_name for step in result.steps} == {"mlai-points", "luma-events"}


# ---------------------- agent.handle_mention wiring ----------------------

def _patch_agent_dependencies(monkeypatch):
    """Stub Slack history fetch + bot id so agent tests don't hit the network."""
    from roo import agent as agent_module
    monkeypatch.setattr(agent_module, "get_thread_messages", lambda **_: [])
    monkeypatch.setattr(agent_module, "_agent", None, raising=False)


def test_handle_mention_clarification_path(monkeypatch):
    _patch_agent_dependencies(monkeypatch)
    from roo import agent as agent_module

    payload = (
        '{"primary_intent":"mlai-points","secondary_intents":[],'
        '"clarification_needed":true,"clarification_question":"Whose balance — yours or someone else?"}'
    )
    # Only intent.expand_intent fires here; we patch its module-local chat.
    _patch_chat(monkeypatch, intent_module, payload)

    agent = _make_agent([_make_skill("mlai-points"), _make_skill("luma-events")])

    result = asyncio.run(agent.handle_mention(
        text="balance",
        user_id="U1",
    ))

    assert result["skill_used"] == "clarification"
    assert "Whose balance" in result["message"]
    assert agent.skill_executor.calls == []  # no skill ran


def test_handle_mention_multi_intent_runs_orchestrator(monkeypatch):
    _patch_agent_dependencies(monkeypatch)
    from roo import agent as agent_module

    expand_payload = (
        '{"primary_intent":"mlai-points","secondary_intents":["luma-events"],'
        '"clarification_needed":false,"complexity_tier":"T3"}'
    )
    _patch_chat(monkeypatch, intent_module, expand_payload)
    _patch_chat(monkeypatch, orchestrator_module, "Booked + Luma stats pulled.")

    agent = _make_agent([_make_skill("mlai-points"), _make_skill("luma-events")])

    result = asyncio.run(agent.handle_mention(
        text="book me in and pull luma stats",
        user_id="U1",
        channel_id="C1",
        thread_ts="100.001",
    ))

    assert result["skill_used"] == "mlai-points"
    assert "Booked" in result["message"]
    assert sorted(c["skill"] for c in agent.skill_executor.calls) == ["luma-events", "mlai-points"]
    # Orchestration data carries the per-intent breakdown.
    assert result["data"]["intents"][0]["skill"] == "mlai-points"


def test_handle_mention_single_intent_passthrough(monkeypatch):
    _patch_agent_dependencies(monkeypatch)
    from roo import agent as agent_module

    expand_payload = (
        '{"primary_intent":"mlai-points","secondary_intents":[],'
        '"clarification_needed":false,"complexity_tier":"T2"}'
    )
    _patch_chat(monkeypatch, intent_module, expand_payload)

    agent = _make_agent([_make_skill("mlai-points"), _make_skill("luma-events")])

    result = asyncio.run(agent.handle_mention(
        text="give me my points",
        user_id="U1",
    ))

    assert result["skill_used"] == "mlai-points"
    assert agent.skill_executor.calls == [
        {
            "skill": "mlai-points",
            "text": "give me my points",
            "user_id": "U1",
            "channel_id": None,
            "thread_ts": None,
            "param_overrides": None,
        }
    ]


def test_handle_mention_t0_fast_path_skips_expansion(monkeypatch):
    """T0 fast-path must run before intent expansion so $0 paths stay free."""
    _patch_agent_dependencies(monkeypatch)

    expansion_called = {"yes": False}

    async def should_not_run(*args, **kwargs):
        expansion_called["yes"] = True
        return IntentExpansion(primary_intent="should-not-fire")

    monkeypatch.setattr("roo.agent.expand_intent", should_not_run)

    agent = _make_agent([_make_skill("mlai-points")])

    async def fake_fast_path(self, text, user_id, channel_id=None, thread_ts=None):
        return {
            "message": "Balance: 42",
            "skill_used": "mlai-points (fast)",
            "data": {"action": "balance"},
        }
    monkeypatch.setattr(RooAgent, "_try_fast_path", fake_fast_path)

    result = asyncio.run(agent.handle_mention(
        text="points",
        user_id="U1",
    ))

    assert result["skill_used"] == "mlai-points (fast)"
    assert expansion_called["yes"] is False
