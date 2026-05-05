# Roo Upgrade — Checklist

Companion to `ROO_UPGRADE_PLAN.md`. One PR per phase. Tick as we go.

---

## Phase 1 — Plumbing (no behaviour change)

- [x] Add `MODEL_TIERS` map to `roo/config.py` (call-site keyed → `ModelSpec(tier, model, max_tokens, reasoning_effort)`)
- [x] Add `model_spec(name)` helper in `roo/config.py`
- [x] Replace hardcoded `gpt-5.2` in `roo/skills/executor.py:775` with `model_spec("skill_heavy")`
- [x] Replace hardcoded `gpt-4o-mini` in `roo/skills/executor.py:1009` with `model_spec("extract_json")`
- [x] Replace hardcoded `gpt-5` in `roo/skills/executor.py:1227` with `model_spec("skill_reasoning")`
- [x] Replace hardcoded `gpt-4o-mini` in `roo/skills/executor.py:1266` with `model_spec("classify_short")`
- [x] Replace hardcoded `gpt-5.4` fallback in `roo/skills/executor.py:4887` with `model_spec("router_fallback")`
- [x] Add audit-log writer `roo/audit.py` — `AuditEvent` + crash-safe JSONL `record()`
- [x] Wire audit emission into `roo/llm.py` `OpenAIClient.chat` (opt-in via `audit_context` kwarg)
- [x] Unit tests: tier lookup coverage, spec well-formedness, behaviour preservation, audit JSONL shape, audit failure-suppression — `roo/tests/test_model_tiers_and_audit.py` (7 tests, all pass; full suite 243/243)
- [ ] PR: `chore(roo): introduce model tiers + audit log (no behaviour change)`

## Phase 2 — Router downgrade to T1

- [x] Build frozen routing corpus (104 entries across 8 labels) — `roo/tests/routing_corpus.py`
- [x] Switch `roo/agent.py:743-746` router to T1 via `model_spec("router")` — now `gpt-5-mini` with `reasoning_effort="low"`
- [x] Manual accuracy gate — `scripts/measure_routing_accuracy.py` (run with `--model gpt-5.4` for baseline, `--model gpt-5-mini` for candidate; fails build below 85% by default)
- [x] CI test: trigger-coverage ratchet + misroute guard — `roo/tests/test_routing_corpus.py` (75 tests, all pass)
- [x] Update existing `test_llm_router_uses_gpt_5_4` → `test_llm_router_uses_t1_tier` to assert T1 spec
- [ ] Run live accuracy comparison (gpt-5.4 vs gpt-5-mini) before merging — owner must run `OPENAI_API_KEY=... python scripts/measure_routing_accuracy.py --model {gpt-5.4,gpt-5-mini}`
- [ ] PR: `perf(roo): route classification on gpt-5-mini (10× cheaper)`

## Phase 3 — GPT-5.5 enablement (T3)

- [x] Confirm `gpt-5` prefix detector in `roo/llm.py` covers `gpt-5.5` and `gpt-5.5-pro` (no code change needed; comment updated to document the family + `reasoning_effort` allowed values incl. `xhigh`)
- [x] `reasoning_effort` passthrough hardened — `None` values now dropped instead of forwarded as `null` (defensive against T2 specs without effort)
- [x] T3 specs registered: `intent_expansion`, `thread_synthesis`, `orchestrator_plan` → `gpt-5.5`
- [x] T4 spec registered: `weekly_digest` → `gpt-5.5-pro`
- [x] Mocked smoke tests covering: T3/T4 spec correctness, reasoning-model dispatch (max_completion_tokens, no temperature, reasoning_effort passthrough), audit tier tagging end-to-end — `roo/tests/test_gpt55_t3.py` (15 tests, all pass; full suite 333/333)
- [ ] Live API smoke test: long-thread summarisation + multi-intent prompt → T3 (defer to Phase 4 when call-sites that actually use these specs land; running it now exercises only the dispatch layer, which the mocked tests already cover)
- [ ] PR: `feat(roo): enable gpt-5.5 for T3 reasoning tier`

## Phase 4 — Intent expansion + orchestrator (the actual agentic upgrade)

- [ ] Add `openai-agents` SDK to `requirements.txt`
- [ ] New `roo/intent.py` with `expand_intent(message, thread) -> IntentExpansion` (T1)
- [ ] `IntentExpansion` schema: `{primary_intent, secondary_intents[], clarification_needed, complexity_tier}`
- [ ] Wire `expand_intent` into `roo/agent.py` between L532 and L713
- [ ] If `clarification_needed`: post a single targeted clarification question, do not guess
- [ ] New `roo/orchestrator.py` using OpenAI Agents SDK handoff primitive
- [ ] Orchestrator: when `secondary_intents` non-empty, fan out skills (sequential or parallel), then T3 synthesis pass
- [ ] Replace single-skill dispatch in `roo/executor.py:112-129` with orchestrator call
- [ ] Preserve T0 fast-path at `roo/agent.py:473-532` (no regression on $0 paths)
- [ ] Tests: multi-intent decomposition, clarification path, single-intent passthrough
- [ ] PR: `feat(roo): intent expansion + orchestrator-workers via Agents SDK`

## Phase 5 — Enterprise harness

- [ ] System-prompt template wraps all untrusted content in `<channel_message>...</channel_message>`
- [ ] Per-channel skill allowlist in `roo/config.py` (channel_id → set[skill_name])
- [ ] Enforce allowlist in router; reject + audit on mismatch
- [ ] Output filter: strip non-allowlisted URL domains
- [ ] Output filter: detect markdown link cloaking (visible text ≠ href domain)
- [ ] Output filter: reject responses containing known prompt-injection sigils
- [ ] Off-topic classifier (T1) loaded with community charter; fixed-string refusal (no LLM-improvised refusal)
- [ ] MCP vetting policy doc in `docs/MCP_POLICY.md`; pin versions in `requirements.txt`
- [ ] Tests: prompt-injection corpus, link-cloaking corpus, off-topic corpus
- [ ] PR: `feat(roo): enterprise harness — delimiting, allowlist, output filter, off-topic gate`

## Phase 6 — Heartbeat loop

- [ ] Per-channel `HEARTBEAT.md` template
- [ ] Cron entry in backend scheduler (every 30 min)
- [ ] `roo/heartbeat.py` reads `HEARTBEAT.md`, runs T1 with `lightContext`
- [ ] Escalation gate: only if T1 says "act", spend a T3 call
- [ ] Log every tick + every skipped tick to audit log
- [ ] Kill-switch env var: `ROO_HEARTBEAT_ENABLED`
- [ ] Pilot in one low-traffic channel for 1 week before broader rollout
- [ ] PR: `feat(roo): proactive heartbeat loop (T1-gated)`

## Phase 7 — Ephemeral tool invention (Voyager-style)

- [ ] Feature flag `ROO_EPHEMERAL_SKILLS` (default `false`)
- [ ] Sandbox runner (separate container; no network except allowlist; no host FS; CPU/mem/wall caps)
- [ ] `roo/primitives.py` — vetted-only imports surface for generated code
- [ ] Generation prompt constraining imports to `roo.primitives`
- [ ] `skills/_ephemeral/` directory; cache key = hash(intent, signature)
- [ ] Cache TTL + eviction
- [ ] Output of ephemeral function wrapped as untrusted data before any downstream model sees it
- [ ] Promotion path: ≥X cross-user hits → auto-open PR with generated code; **no silent promotion**
- [ ] Pilot in `#roo-lab` only; broader rollout requires clean audit log for 1 week
- [ ] PR: `feat(roo): ephemeral tool invention (flagged off, sandboxed)`

---

## Cross-cutting

- [ ] Update `roo-standalone/QUESTS.md` with the new architecture overview
- [ ] Update `roo-standalone/README.md` (or equivalent) with tier table + harness layers
- [ ] Add a `docs/TIERS.md` cheat-sheet for skill authors (which tier should my skill declare?)
- [ ] Dashboard wired to audit log: cost/day, latency p50/p95, routing accuracy, off-topic rejections, ephemeral-skill hits

## Definition of done (whole programme)

- [ ] Routing accuracy on frozen test set ≥ pre-upgrade baseline
- [ ] p95 latency for T0/T1 prompts not regressed
- [ ] Audit log present for 100% of LLM calls
- [ ] No hardcoded model strings remain in `roo/executor.py` or `roo/agent.py`
- [ ] Prompt-injection corpus passes (Slack-AI class blocked)
- [ ] Off-topic corpus passes (charter-aligned refusal)
- [ ] One channel running heartbeat for ≥1 week without incident
- [ ] Issue [MLAI-AUS-Inc/mlai-au#409](https://github.com/MLAI-AUS-Inc/mlai-au/issues/409) closed with link to merged PRs
