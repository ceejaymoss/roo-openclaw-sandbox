"""
Phase 1 plumbing tests:
  - MODEL_TIERS lookup is well-formed and covers every Phase 1 call-site
  - audit.record produces the expected JSONL shape and never raises
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from roo import audit  # noqa: E402
from roo.config import MODEL_TIERS, ModelSpec, model_spec  # noqa: E402


REQUIRED_CALL_SITES = {
    "router",
    "router_fallback",
    "extract_json",
    "classify_short",
    "skill_standard",
    "skill_heavy",
    "skill_reasoning",
}


def test_model_tiers_covers_all_phase1_call_sites():
    missing = REQUIRED_CALL_SITES - set(MODEL_TIERS.keys())
    assert not missing, f"MODEL_TIERS missing call-sites: {missing}"


def test_every_spec_is_well_formed():
    valid_tiers = {"T0", "T1", "T2", "T3", "T4"}
    for name, spec in MODEL_TIERS.items():
        assert isinstance(spec, ModelSpec), f"{name} not a ModelSpec"
        assert spec.tier in valid_tiers, f"{name} has invalid tier {spec.tier}"
        assert spec.model, f"{name} missing model id"
        assert spec.max_tokens > 0, f"{name} has non-positive max_tokens"


def test_model_spec_unknown_raises():
    with pytest.raises(KeyError):
        model_spec("not_a_real_call_site")


def test_phase1_preserves_current_models():
    """Phase 1 promise: behaviour identical to pre-refactor literals."""
    assert model_spec("skill_heavy").model == "gpt-5.2"
    assert model_spec("skill_heavy").max_tokens == 8192
    assert model_spec("skill_heavy").reasoning_effort == "high"
    assert model_spec("skill_reasoning").model == "gpt-5"
    assert model_spec("extract_json").model == "gpt-4o-mini"
    assert model_spec("classify_short").model == "gpt-4o-mini"
    assert model_spec("classify_short").max_tokens == 100


def test_audit_record_writes_jsonl(tmp_path, monkeypatch):
    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("ROO_AUDIT_LOG_PATH", str(log))

    audit.record(audit.AuditEvent(
        timestamp=1700000000.0,
        call_site="router",
        tier="T1",
        model="gpt-5.4",
        tokens_in=42,
        tokens_out=7,
        latency_ms=123,
        channel="C123",
        skill="connect_users",
    ))

    line = log.read_text().strip()
    record = json.loads(line)
    assert record["call_site"] == "router"
    assert record["tier"] == "T1"
    assert record["model"] == "gpt-5.4"
    assert record["tokens_in"] == 42
    assert record["tokens_out"] == 7
    assert record["latency_ms"] == 123
    assert record["channel"] == "C123"
    assert record["skill"] == "connect_users"


def test_audit_record_never_raises(monkeypatch):
    """Audit failures must not surface to the caller — they would break user requests."""
    monkeypatch.setenv("ROO_AUDIT_LOG_PATH", "/proc/1/this/path/cannot/be/written")
    audit.record(audit.AuditEvent(
        timestamp=0.0, call_site="x", tier="T1", model="m",
        tokens_in=0, tokens_out=0, latency_ms=0,
    ))


def test_audit_appends_multiple_events(tmp_path, monkeypatch):
    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("ROO_AUDIT_LOG_PATH", str(log))

    for i in range(3):
        audit.record(audit.AuditEvent(
            timestamp=float(i),
            call_site="extract_json",
            tier="T1",
            model="gpt-4o-mini",
            tokens_in=i,
            tokens_out=i,
            latency_ms=i,
        ))

    lines = [l for l in log.read_text().splitlines() if l.strip()]
    assert len(lines) == 3
    parsed = [json.loads(l) for l in lines]
    assert [r["tokens_in"] for r in parsed] == [0, 1, 2]
