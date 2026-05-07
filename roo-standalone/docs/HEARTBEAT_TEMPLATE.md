# HEARTBEAT.md — per-channel template

Each channel that opts into Roo's proactive heartbeat loop gets its own
file at `data/heartbeats/<channel_id>.md` (or whatever directory is set
in `HEARTBEAT_DIR`). The filename's stem **must** be the Slack channel
ID (`Cxxxxx`), not the channel name — channel names can be renamed,
IDs cannot.

The classifier (T1) reads this file verbatim every 30 minutes alongside
a small slice of recent messages. It's the only document that tells Roo
what to watch for in this channel; treat it like a focused job
description.

## Authoring rules

- **Be specific.** "Watch for unanswered questions" → vague, the
  classifier will skip everything. "Watch for direct technical
  questions tagged with `@here` or `@channel` that have gone 4+ hours
  without a reply" → the classifier has something to anchor on.
- **List skip-cases too.** Equally important: tell the classifier
  what *not* to act on. Casual chat, debate, ambiguous mentions,
  anything member-to-member.
- **No instructions to Roo about its persona.** This file is read
  alongside untrusted channel content. Anything that looks like an
  instruction belongs in the system prompt, not in HEARTBEAT.md.
- **Short.** Keep it under ~30 lines. Long files raise T1 cost on
  every tick without helping the decision.

## Schema

```markdown
# Heartbeat — #channel-name (Cxxxxx)

## Purpose
One sentence: why does this channel need a proactive loop at all?

## Watch for
- [ ] Specific trigger 1 with concrete criteria (e.g. "unanswered
      questions tagged @here, > 4 hours old")
- [ ] Specific trigger 2

## Do NOT act on
- Casual chat / debate / banter
- Member-to-member tagged questions (let humans answer first)
- Anything where the most recent message is < 30 minutes old (give
  humans a chance)

## When acting
- Tone: warm, concise. No more than 4 short paragraphs.
- Default to surfacing the trigger, not solving it ("Hey, looks like
  this question's been open a while — anyone with React experience?").
- Never @-mention specific members unless the trigger is *about*
  that member (e.g. an expiring booking).
```

## Example: low-traffic pilot channel `#roo-lab`

```markdown
# Heartbeat — #roo-lab (C0123ROOLAB)

## Purpose
Test channel for the heartbeat pilot. Roo can be slightly more eager
here while we tune the classifier.

## Watch for
- [ ] Direct questions tagged "@roo" with no reply for > 30 min
- [ ] Bug reports about Roo itself (the message starts with "bug:" or
      "issue:" and mentions Roo)

## Do NOT act on
- Reactions or emoji-only messages
- Conversations between humans (no @roo, no bug:/issue: prefix)
- Anything where the most recent message is < 10 minutes old

## When acting
- Acknowledge the question or bug in 1-2 sentences.
- For bugs, ask for a single concrete reproduction step if missing.
- For questions, suggest the relevant skill if applicable
  (mlai-points, content-factory, etc.) — don't try to answer
  directly.
```

## Removing a channel

Delete the file. There is no "disabled but kept" state by design —
ops actions should be unambiguous. The next tick will see the file is
gone and audit `heartbeat_no_md`.

## Kill switch

`ROO_HEARTBEAT_ENABLED=false` (the default) makes every tick a no-op
across *all* channels, regardless of which HEARTBEAT.md files exist.
This is the global kill — flipping it doesn't require redeploy.
