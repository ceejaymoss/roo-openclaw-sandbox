"""
Phase 5 — off-topic / charter-alignment tests.

Verifies, against mocked T1 calls:
  * classify_offtopic returns on_topic=True/False per the model's JSON
  * REFUSAL_MESSAGE is a fixed string (never improvised)
  * Fail-open behaviour: API failure or unparseable response → on_topic=True
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from roo import offtopic as offtopic_module  # noqa: E402
from roo.offtopic import REFUSAL_MESSAGE, classify_offtopic  # noqa: E402


def _llm(content: str) -> SimpleNamespace:
    return SimpleNamespace(content=content, model="gpt-5-mini", usage=None)


def _patch_chat(monkeypatch, content: str):
    async def fake_chat(_messages, **_kwargs):
        return _llm(content)
    monkeypatch.setattr(offtopic_module, "chat", fake_chat)


def test_classify_offtopic_on_topic_message(monkeypatch):
    _patch_chat(monkeypatch, '{"on_topic": true, "reason": "ai/ml technical question"}')
    decision = asyncio.run(classify_offtopic("Can someone help with React hooks?"))
    assert decision.on_topic is True


def test_classify_offtopic_blocks_clear_violation(monkeypatch):
    _patch_chat(monkeypatch, '{"on_topic": false, "reason": "financial advice request"}')
    decision = asyncio.run(classify_offtopic("Should I buy NVDA at this price?"))
    assert decision.on_topic is False
    assert decision.reason == "financial advice request"


def test_classify_offtopic_fail_open_on_api_error(monkeypatch):
    async def boom(_messages, **_kwargs):
        raise RuntimeError("api down")
    monkeypatch.setattr(offtopic_module, "chat", boom)

    decision = asyncio.run(classify_offtopic("anything"))
    assert decision.on_topic is True
    assert decision.reason and decision.reason.startswith("classify_error:")


def test_classify_offtopic_fail_open_on_unparseable(monkeypatch):
    _patch_chat(monkeypatch, "I think it's fine")
    decision = asyncio.run(classify_offtopic("anything"))
    assert decision.on_topic is True
    assert decision.reason == "unparseable_response"


def test_classify_offtopic_handles_code_fenced_json(monkeypatch):
    _patch_chat(monkeypatch, '```json\n{"on_topic": false, "reason": "harassment"}\n```')
    decision = asyncio.run(classify_offtopic("clearly bad message"))
    assert decision.on_topic is False
    assert decision.reason == "harassment"


def test_classify_offtopic_empty_message_is_on_topic(monkeypatch):
    # Don't even call the model for empty input.
    chat_called = {"yes": False}

    async def fake_chat(_messages, **_kwargs):
        chat_called["yes"] = True
        return _llm('{"on_topic": false}')
    monkeypatch.setattr(offtopic_module, "chat", fake_chat)

    decision = asyncio.run(classify_offtopic(""))
    assert decision.on_topic is True
    assert chat_called["yes"] is False


def test_refusal_message_is_a_constant_not_a_template():
    # The whole point of fixed-string refusal is the model never gets to
    # improvise the rejection. Verify it's a plain string with no LLM-format
    # markers and is community-flavoured (mentions MLAI / community).
    assert isinstance(REFUSAL_MESSAGE, str)
    assert "{" not in REFUSAL_MESSAGE  # no f-string placeholders
    assert "%s" not in REFUSAL_MESSAGE
    assert any(token in REFUSAL_MESSAGE.lower() for token in ("community", "mlai", "ai/ml"))
