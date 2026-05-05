"""
Frozen routing corpus.

Hand-labelled (message, expected_skill) pairs used to:
  1. Catch trigger-keyword regressions in CI (test_routing_corpus.py)
  2. Measure live LLM router accuracy out-of-CI (scripts/measure_routing_accuracy.py)

Add new cases here when bugs are reported. Do NOT delete cases — the corpus is a
ratchet; removing entries hides regressions.

`expected_skill` of "none" means "general conversation, no skill should be picked".
"""
from typing import List, Tuple

# (message, expected_skill)
ROUTING_CORPUS: List[Tuple[str, str]] = [

    # --- content-factory: writing/research ---
    ("write me an article about how to build an ai agent harness", "content-factory"),
    ("write me an article about 'How to build an ai agent harness for long-running specific tasks'", "content-factory"),
    ("write an article on prompt engineering best practices", "content-factory"),
    ("please research the best article for me to write", "content-factory"),
    ("research and draft a blog post on rag patterns", "content-factory"),
    ("draft a blog post about agentic workflows", "content-factory"),
    ("plan a content series on ai safety for startups", "content-factory"),
    ("suggest target keywords for an article on observability", "content-factory"),
    ("scaffold a blog page for the topic 'ai for healthcare'", "content-factory"),

    # --- content-factory: domain/repo scans ---
    ("scan the domain mlai.au", "content-factory"),
    ("scan the domain woofya.com.au", "content-factory"),
    ("scan the repo for the domain mlai.au", "content-factory"),
    ("scan the repo for woofya.com.au", "content-factory"),
    ("can you do an SEO scan on birdpsychology.com.au", "content-factory"),
    ("scan example.com and tell me what content gaps exist", "content-factory"),

    # --- content-factory: thread follow-ups (need thread context to route correctly) ---
    ("write it for my domain", "content-factory"),
    ("scan it", "content-factory"),
    ("publish this article as a PR", "content-factory"),
    ("publish this bundle as a PR", "content-factory"),
    ("turn this bundle into a PR", "content-factory"),
    ("open a draft PR for this bundle", "content-factory"),
    ("push this bundle to PR", "content-factory"),
    ("push this article to PR", "content-factory"),

    # --- mlai-points: balance/rewards ---
    ("what's my points balance", "mlai-points"),
    ("how many points do I have", "mlai-points"),
    ("show me the rewards", "mlai-points"),
    ("what rewards can I redeem", "mlai-points"),
    ("redeem 100 points for a coffee", "mlai-points"),

    # --- mlai-points: task creation/management ---
    ("create a task called fix docs worth 5 points", "mlai-points"),
    ("create a task 'review PR #123' worth 3 points", "mlai-points"),
    ("add a new task: write release notes, 10 points", "mlai-points"),
    ("list open tasks", "mlai-points"),
    ("mark task 42 as done", "mlai-points"),

    # --- mlai-points: requesting points ---
    ("request 5 points for helping at the event", "mlai-points"),
    ("request 10 points for organising the meetup", "mlai-points"),
    ("can I get points for the workshop I ran", "mlai-points"),

    # --- mlai-points: admin ---
    ("promote <@U123ABC> to roo points admin", "mlai-points"),
    ("remove <@U123ABC> as roo points admin", "mlai-points"),
    ("change <@U123ABC> weekly points allowance to 150", "mlai-points"),
    ("increase the number of points <@U123ABC> can give out weekly to 48", "mlai-points"),

    # --- mlai-points: coworking booking ---
    ("book me in", "mlai-points"),
    ("book me in today", "mlai-points"),
    ("book me in for tomorrow", "mlai-points"),
    ("check <@U123ABC> in today", "mlai-points"),
    ("book <@U123ABC> in today", "mlai-points"),
    ("also book <@U123ABC> in today", "mlai-points"),
    ("book the coworking space for thursday", "mlai-points"),
    ("can I get a desk on friday", "mlai-points"),

    # --- mlai-points: coworking reports ---
    ("coworking report last 3 months", "mlai-points"),
    ("coworking summary last 6 months", "mlai-points"),
    ("coworking overview from 2026-01-01 to 2026-03-31", "mlai-points"),
    ("how many people used the coworking space this week", "mlai-points"),
    ("give me a report for how many people used the coworking space last week", "mlai-points"),
    ("Roo how many peopel used the coworkign space last week and how does that usage compare to the week prior?", "mlai-points"),
    ("which day was busiest for coworking last month", "mlai-points"),
    ("how did coworking usage last week compare to the week prior", "mlai-points"),
    ("show coworking trends for the last 3 months and recommendations", "mlai-points"),

    # --- github-integration ---
    ("connect github", "github-integration"),
    ("connect my github account", "github-integration"),
    ("reconnect github", "github-integration"),
    ("reconnect github for woofya.com.au", "github-integration"),
    ("github auth", "github-integration"),
    ("set up github integration", "github-integration"),
    ("my github connection is broken, can you reconnect it", "github-integration"),

    # --- luma-events ---
    ("how many people registered for the april 29 event", "luma-events"),
    ("how many registrations were there for the 2026-04-29 event", "luma-events"),
    ("give me a report for how many people registered for the april 29 event", "luma-events"),
    ("give me CSVs for the past 3 MLAI events", "luma-events"),
    ("can you give me past csv documents for the past 3 MLAI events", "luma-events"),
    ("download the attendee list for last week's meetup", "luma-events"),
    ("guest list for the workshop on friday", "luma-events"),
    ("export attendees for the may 14 event", "luma-events"),
    ("luma registration count for the AI ethics panel", "luma-events"),

    # --- connect_users ---
    ("can someone help me with React hooks", "connect_users"),
    ("anyone here know langchain well", "connect_users"),
    ("looking for a co-founder with ML ops experience", "connect_users"),
    ("I need help debugging a kubernetes deployment", "connect_users"),
    ("who's good at financial modelling for startups", "connect_users"),
    ("anyone available to mentor on go-to-market", "connect_users"),
    ("does anyone have experience with vector databases", "connect_users"),

    # --- medhack ---
    ("I think it's lupus", "medhack"),
    ("my guess is type 2 diabetes", "medhack"),
    ("could it be a pulmonary embolism", "medhack"),
    ("the diagnosis is acute pancreatitis", "medhack"),
    ("guessing rheumatoid arthritis", "medhack"),

    # --- tone_of_voice ---
    ("rewrite this in our tone of voice", "tone_of_voice"),
    ("apply the brand voice to this paragraph", "tone_of_voice"),
    ("can you make this sound more on-brand", "tone_of_voice"),
    ("polish this draft to match our tone", "tone_of_voice"),

    # --- none / general conversation ---
    ("hi roo", "none"),
    ("g'day mate", "none"),
    ("thanks!", "none"),
    ("you're awesome", "none"),
    ("what can you do", "none"),
    ("who built you", "none"),
    ("what's the meaning of life", "none"),
    ("tell me a joke", "none"),
    ("good morning", "none"),
    ("ok cool", "none"),
    ("nevermind", "none"),
    ("how's it going", "none"),

    # --- ambiguous edge cases (these test for reasonable defaults) ---
    ("can you help me", "none"),  # too vague — should not pick a skill
    ("Roo?", "none"),
    ("are you there", "none"),
]


def assert_corpus_invariants() -> None:
    """Sanity checks. Called at import-time by tests so corpus errors fail loudly."""
    assert len(ROUTING_CORPUS) >= 100, f"corpus must be ≥100 entries, got {len(ROUTING_CORPUS)}"
    valid_skills = {
        "content-factory", "mlai-points", "github-integration", "luma-events",
        "connect_users", "medhack", "tone_of_voice", "none",
    }
    for msg, skill in ROUTING_CORPUS:
        assert skill in valid_skills, f"unknown expected_skill {skill!r} for message {msg!r}"
        assert msg.strip(), "empty message in corpus"


assert_corpus_invariants()
