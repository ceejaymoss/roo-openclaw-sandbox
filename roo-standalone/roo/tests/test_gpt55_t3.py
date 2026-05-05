"""
Phase 3 — GPT-5.5 / T3 enablement tests.

Verifies:
  1. T3/T4 specs are registered in MODEL_TIERS pointing at gpt-5.5 / gpt-5.5-pro
  2. llm.py treats gpt-5.5 + gpt-5.5-pro as reasoning models (max_completion_tokens,
     no temperature, reasoning_effort passthrough)
  3. reasoning_effort=None is dropped (a None spec must not poison OpenAI kwargs)
  4. Audit trail tags T3 calls with tier="T3"

No real API calls — uses a stub OpenAI client.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from roo import audit, llm  # noqa: E402
from roo.config import MODEL_TIERS, model_spec  # noqa: E402


def _stub_openai_response(model: str, content: str = "ok") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        model=model,
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


def _make_client_with_capture(model: str) -> tuple[llm.OpenAIClient, Dict[str, Any]]:
    """Build an OpenAIClient whose underlying SDK call is captured rather than executed."""
    client = object.__new__(llm.OpenAIClient)
    client.model = model
    captured: Dict[str, Any] = {}

    async def fake_create(**kwargs):
        captured.update(kwargs)
        return _stub_openai_response(kwargs.get("model", model))

    client.client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create))
    )
    return client, captured


# ---- MODEL_TIERS T3/T4 registration --------------------------------------

def test_t3_call_sites_use_gpt_5_5():
    for name in ("intent_expansion", "thread_synthesis", "orchestrator_plan"):
        spec = model_spec(name)
        assert spec.tier == "T3", f"{name}: expected T3, got {spec.tier}"
        assert spec.model == "gpt-5.5", f"{name}: expected gpt-5.5, got {spec.model}"
        assert spec.reasoning_effort in {"low", "medium", "high"}


def test_t4_weekly_digest_uses_gpt_5_5_pro():
    spec = model_spec("weekly_digest")
    assert spec.tier == "T4"
    assert spec.model == "gpt-5.5-pro"
    assert spec.reasoning_effort in {"medium", "high", "xhigh"}


# ---- llm.py reasoning-model detection -----------------------------------

@pytest.mark.parametrize("model", ["gpt-5.5", "gpt-5.5-pro", "gpt-5", "gpt-5.4", "gpt-5-mini", "o1", "o3-mini"])
def test_reasoning_models_use_max_completion_tokens(model):
    import asyncio

    client, captured = _make_client_with_capture(model)
    asyncio.run(client.chat([{"role": "user", "content": "hi"}], model=model, max_tokens=4096))

    assert "max_completion_tokens" in captured
    assert captured["max_completion_tokens"] == 4096
    assert "max_tokens" not in captured
    assert "temperature" not in captured  # reasoning models reject non-default temperature


@pytest.mark.parametrize("model", ["gpt-4o-mini", "gpt-3.5-turbo"])
def test_legacy_models_use_max_tokens_and_temperature(model):
    import asyncio

    client, captured = _make_client_with_capture(model)
    asyncio.run(client.chat([{"role": "user", "content": "hi"}], model=model, max_tokens=1024))

    assert "max_tokens" in captured
    assert "temperature" in captured
    assert "max_completion_tokens" not in captured


def test_reasoning_effort_passes_through_for_gpt_5_5():
    import asyncio

    client, captured = _make_client_with_capture("gpt-5.5")
    asyncio.run(client.chat(
        [{"role": "user", "content": "hi"}],
        model="gpt-5.5",
        max_tokens=4096,
        reasoning_effort="xhigh",
    ))
    assert captured["reasoning_effort"] == "xhigh"


def test_none_reasoning_effort_is_dropped_not_forwarded():
    """A spec with reasoning_effort=None must not send `reasoning_effort: null` to OpenAI."""
    import asyncio

    client, captured = _make_client_with_capture("gpt-5.4")
    asyncio.run(client.chat(
        [{"role": "user", "content": "hi"}],
        model="gpt-5.4",
        max_tokens=4096,
        reasoning_effort=None,
    ))
    assert "reasoning_effort" not in captured


# ---- T3 call-site smoke test (audit + dispatch) -------------------------

def test_t3_smoke_thread_synthesis_dispatches_to_gpt_5_5(tmp_path, monkeypatch):
    """End-to-end: caller pulls model_spec('thread_synthesis'), dispatches via llm.chat,
    audit log tags the call with tier=T3 and model=gpt-5.5."""
    import asyncio

    monkeypatch.setenv("ROO_AUDIT_LOG_PATH", str(tmp_path / "audit.jsonl"))

    spec = model_spec("thread_synthesis")
    client, captured = _make_client_with_capture(spec.model)

    asyncio.run(client.chat(
        [
            {"role": "system", "content": "Synthesize the thread."},
            {"role": "user", "content": "msg1\nmsg2\nmsg3"},
        ],
        model=spec.model,
        max_tokens=spec.max_tokens,
        reasoning_effort=spec.reasoning_effort,
        audit_context={
            "call_site": "thread_synthesis",
            "channel": "C123",
            "skill": "intent_expansion",
            "decision_path": "orchestrator->synthesis",
        },
    ))

    assert captured["model"] == "gpt-5.5"
    assert captured["max_completion_tokens"] == spec.max_tokens
    assert captured["reasoning_effort"] == spec.reasoning_effort
    assert "temperature" not in captured

    audit_path = Path(tmp_path / "audit.jsonl")
    record = json.loads(audit_path.read_text().strip())
    assert record["call_site"] == "thread_synthesis"
    assert record["tier"] == "T3"
    assert record["model"] == "gpt-5.5"
    assert record["channel"] == "C123"
    assert record["decision_path"] == "orchestrator->synthesis"


def test_t4_smoke_weekly_digest_dispatches_to_gpt_5_5_pro(tmp_path, monkeypatch):
    import asyncio

    monkeypatch.setenv("ROO_AUDIT_LOG_PATH", str(tmp_path / "audit.jsonl"))
    spec = model_spec("weekly_digest")
    client, captured = _make_client_with_capture(spec.model)

    asyncio.run(client.chat(
        [{"role": "user", "content": "summarise the week"}],
        model=spec.model,
        max_tokens=spec.max_tokens,
        reasoning_effort=spec.reasoning_effort,
        audit_context={"call_site": "weekly_digest"},
    ))

    assert captured["model"] == "gpt-5.5-pro"
    assert captured["max_completion_tokens"] == spec.max_tokens
    record = json.loads(Path(tmp_path / "audit.jsonl").read_text().strip())
    assert record["tier"] == "T4"
    assert record["model"] == "gpt-5.5-pro"
