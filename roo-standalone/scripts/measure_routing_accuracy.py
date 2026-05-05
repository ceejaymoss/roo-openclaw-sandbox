"""
Measure live LLM router accuracy against the frozen routing corpus.

Manual gate before merging Phase 2 (router downgrade) and any later phase that
touches routing. Costs real API tokens — not a CI test.

Usage:
    OPENAI_API_KEY=sk-... python scripts/measure_routing_accuracy.py
    OPENAI_API_KEY=sk-... python scripts/measure_routing_accuracy.py --model gpt-5.4   # baseline
    OPENAI_API_KEY=sk-... python scripts/measure_routing_accuracy.py --model gpt-5-mini # candidate

Output:
    Per-skill accuracy + overall + a confusion list for failed cases.
    Exits 1 if overall accuracy is below --min-accuracy (default 0.85).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import List, Tuple

# Allow running from repo root: `python scripts/measure_routing_accuracy.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Defer imports so --help works without env vars set.
def _bootstrap():
    from roo.tests.routing_corpus import ROUTING_CORPUS  # noqa: WPS433
    from roo.config import model_spec  # noqa: WPS433
    return ROUTING_CORPUS, model_spec


async def _classify_one(text: str, skill_descriptions: str, model: str, reasoning_effort: str) -> str:
    """Mirror roo/agent.py:_select_skill prompt construction (LLM fallback only)."""
    from roo.llm import chat  # local import to defer settings load

    prompt = f"""Choose the best skill for the user's message.

Available skills:
{skill_descriptions}
- none: Use this if no skill is appropriate (general conversation)

User message: "{text}"

Respond with ONLY the skill name (e.g., "connect_users" or "none"):"""

    response = await chat(
        [
            {"role": "system", "content": "You are a skill router. Respond with only the skill name."},
            {"role": "user", "content": prompt},
        ],
        model=model,
        max_tokens=96,
        reasoning_effort=reasoning_effort,
    )
    return response.content.strip().lower().replace("_", "-")


async def _run(
    corpus: List[Tuple[str, str]],
    model: str,
    reasoning_effort: str,
    concurrency: int,
) -> List[Tuple[str, str, str]]:
    skill_descriptions = "\n".join([
        "- content-factory: Write/research articles, scan domains/repos for content gaps",
        "- mlai-points: Points balance, rewards, tasks, coworking booking, coworking reports, points admin",
        "- github-integration: Connect/reconnect GitHub auth",
        "- luma-events: Luma event registrations, attendee CSVs, guest lists",
        "- connect_users: Connect community members for help, mentorship, collaboration",
        "- medhack: Medical diagnosis guesses for the MedHack challenge",
        "- tone_of_voice: Rewrite text to match brand tone",
    ])

    sem = asyncio.Semaphore(concurrency)
    results: List[Tuple[str, str, str]] = []  # (message, expected, predicted)

    async def _one(idx: int, message: str, expected: str):
        async with sem:
            try:
                predicted = await _classify_one(message, skill_descriptions, model, reasoning_effort)
            except Exception as e:  # noqa: BLE001
                predicted = f"ERROR:{e.__class__.__name__}"
            normalised = predicted.replace("_", "-") if not predicted.startswith("ERROR:") else predicted
            results.append((message, expected.replace("_", "-"), normalised))
            print(f"  [{idx+1:>3}/{len(corpus)}] {expected:>20s} -> {normalised:<25s} {message[:60]!r}")

    await asyncio.gather(*[_one(i, m, e) for i, (m, e) in enumerate(corpus)])
    return results


def _report(results: List[Tuple[str, str, str]]) -> float:
    by_skill_total: Counter[str] = Counter()
    by_skill_correct: Counter[str] = Counter()
    failures: List[Tuple[str, str, str]] = []

    for message, expected, predicted in results:
        by_skill_total[expected] += 1
        if expected == predicted:
            by_skill_correct[expected] += 1
        else:
            failures.append((message, expected, predicted))

    print("\n--- Per-skill accuracy ---")
    for skill in sorted(by_skill_total):
        total = by_skill_total[skill]
        correct = by_skill_correct[skill]
        print(f"  {skill:<20s} {correct:>3}/{total:<3} ({correct / total:.1%})")

    overall = sum(by_skill_correct.values()) / max(1, sum(by_skill_total.values()))
    print(f"\n--- Overall accuracy: {overall:.1%} ({sum(by_skill_correct.values())}/{sum(by_skill_total.values())}) ---\n")

    if failures:
        print("--- Failures ---")
        for message, expected, predicted in failures:
            print(f"  expected={expected:<20s} got={predicted:<20s} msg={message!r}")

    return overall


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=None, help="Model id (default: model_spec('router').model)")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--min-accuracy", type=float, default=0.85)
    args = parser.parse_args()

    corpus, model_spec = _bootstrap()
    model = args.model or model_spec("router").model

    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set. This script makes real API calls.", file=sys.stderr)
        return 2

    print(f"Measuring router accuracy: model={model} effort={args.reasoning_effort} corpus_size={len(corpus)}")
    started = time.time()
    results = asyncio.run(_run(corpus, model, args.reasoning_effort, args.concurrency))
    overall = _report(results)
    print(f"\nElapsed: {time.time() - started:.1f}s")

    if overall < args.min_accuracy:
        print(f"FAIL: overall accuracy {overall:.1%} < threshold {args.min_accuracy:.1%}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
