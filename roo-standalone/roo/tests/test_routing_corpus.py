"""
CI-safe routing-corpus regression test.

Does NOT call any LLM — runs the corpus through the trigger-keyword fast-path
only and asserts the trigger-coverage ratchet does not regress. Live LLM
accuracy is measured manually via scripts/measure_routing_accuracy.py.

Why this matters: most routing decisions take the trigger-keyword path before
the LLM ever runs. A change that accidentally drops a trigger keyword silently
shifts traffic onto the LLM (more cost, more latency, more variance). This
test catches that shift.
"""
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules.setdefault("frontmatter", SimpleNamespace(load=lambda *args, **kwargs: None))
fake_executor_module = types.ModuleType("roo.skills.executor")
fake_executor_module.SkillExecutor = type("SkillExecutor", (), {})
fake_executor_module.SkillResult = type("SkillResult", (), {})
sys.modules.setdefault("roo.skills.executor", fake_executor_module)

from roo.agent import RooAgent  # noqa: E402
from roo.skills.loader import Skill  # noqa: E402
from roo.tests.routing_corpus import ROUTING_CORPUS  # noqa: E402


# Minimum fraction of corpus entries (per skill) that the trigger-keyword path
# must already resolve correctly. Below this, real Slack traffic falls onto the
# LLM more often than designed. Treat as a ratchet: bump up over time, never down.
TRIGGER_COVERAGE_FLOOR = {
    "content-factory": 0.30,
    "mlai-points":     0.55,
    "github-integration": 0.40,
    "luma-events":     0.30,
    # The skills below have few/no trigger keywords today and rely on the LLM router.
    # Floors of 0 just mean "no regression vs current".
    "connect_users":   0.0,
    "medhack":         0.0,
    "tone_of_voice":   0.0,
    "none":            0.0,
}


def _make_skills() -> list[Skill]:
    """Mirrors the skill set + trigger keywords used in production routing."""
    def make(name: str, triggers: list[str]) -> Skill:
        return Skill(
            name=name,
            description=name,
            content="",
            path=Path("."),
            trigger_keywords=triggers,
        )

    return [
        make("content-factory", [
            "write me an article", "write an article", "write article",
            "research the best article", "blog post", "target keyword",
            "scan the domain", "scan the repo", "scan it",
            "publish this article", "publish this bundle", "turn this bundle into a pr",
            "open a draft pr", "push this bundle", "push this article",
        ]),
        make("mlai-points", [
            "points", "balance", "coworking", "book", "task", "tasks",
            "reward", "rewards", "promote", "remove", "allowance",
            "request", "redeem",
        ]),
        make("github-integration", [
            "connect github", "github integration", "reconnect github", "github auth",
        ]),
        make("luma-events", [
            "luma", "attendees", "guest list", "csv", "csv documents",
            "past csv documents", "mlai events", "registered for", "registrations",
        ]),
        make("connect_users", []),
        make("medhack", []),
        make("tone_of_voice", []),
    ]


def _make_agent() -> RooAgent:
    agent = object.__new__(RooAgent)
    agent.skills = _make_skills()
    agent.skill_executor = SimpleNamespace()
    agent._thread_skill_context = {}
    return agent


def test_corpus_size_has_not_shrunk():
    """Ratchet: corpus is append-only."""
    assert len(ROUTING_CORPUS) >= 100


def test_trigger_coverage_floor_per_skill():
    agent = _make_agent()

    by_skill_total: dict[str, int] = {}
    by_skill_trigger_correct: dict[str, int] = {}

    for message, expected in ROUTING_CORPUS:
        by_skill_total.setdefault(expected, 0)
        by_skill_trigger_correct.setdefault(expected, 0)
        by_skill_total[expected] += 1

        if expected == "none":
            continue  # trigger path can't return "none"; LLM/general handles those

        picked = agent._select_skill_from_triggers(message)
        if picked is not None and picked.name == expected:
            by_skill_trigger_correct[expected] += 1

    failures = []
    for skill, floor in TRIGGER_COVERAGE_FLOOR.items():
        total = by_skill_total.get(skill, 0)
        if total == 0:
            continue
        correct = by_skill_trigger_correct.get(skill, 0)
        ratio = correct / total
        if ratio < floor:
            failures.append(f"{skill}: trigger coverage {ratio:.0%} < floor {floor:.0%} ({correct}/{total})")

    assert not failures, "Trigger coverage regressed:\n  " + "\n  ".join(failures)


@pytest.mark.parametrize("message,expected", [
    (m, e) for m, e in ROUTING_CORPUS
    if e in {"content-factory", "mlai-points", "github-integration", "luma-events"}
])
def test_trigger_path_does_not_misroute_to_wrong_skill(message: str, expected: str):
    """If the trigger path picks any skill at all, it must not pick the *wrong* one.

    Returning None (deferring to LLM) is acceptable; returning a different
    skill name than expected is a real bug — that's the user getting silently
    wrong-routed.
    """
    agent = _make_agent()
    picked = agent._select_skill_from_triggers(message)
    if picked is None:
        return  # OK — defers to LLM
    assert picked.name == expected, (
        f"trigger path misrouted {message!r}: expected {expected!r}, got {picked.name!r}"
    )
