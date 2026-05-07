# MCP Vetting Policy

This document is the binding policy for adding any Model Context Protocol
(MCP) server to Roo. It exists because the cost of getting MCP wrong is
arbitrary code execution against a Slack workspace with thousands of
members. Treat additions like third-party dependencies, not like skills.

Reference: **CVE-2026-30623** — ~200K MCP STDIO servers exposed without
authentication, demonstrating that the community-MCP attack surface is
already actively exploited. See ROO_UPGRADE_PLAN.md §5.

## Approval gates

A new MCP server may be enabled in Roo only after **all** of the following:

1. **Vendor source.** The MCP must be published by the same vendor as
   the underlying service (e.g. Slack's official MCP for Slack, Linear's
   for Linear). Community MCPs are not approved by default — they
   require an explicit security review (§Community MCPs below) and
   sign-off from a maintainer with merge rights.
2. **Pinned version.** The MCP version is pinned in `requirements.txt`
   (or the equivalent install manifest). Floating tags (`latest`,
   unpinned semver ranges) are not permitted.
3. **SKILL.md review.** A maintainer reads the MCP's `SKILL.md` (or
   equivalent capability descriptor) end-to-end and documents which of
   its tools Roo will actually invoke. Tools we do not invoke must be
   disabled at the server level, not just left unused.
4. **Process isolation.** The MCP runs in its own process — separate
   container or, at minimum, a separate user account — with the
   smallest credential scope that lets the integration work. No
   sharing of the Roo bot token with an MCP unless the MCP demonstrably
   needs the same scopes.
5. **Audit-log integration.** Every Roo→MCP tool call lands in the same
   audit log as LLM calls (`roo/audit.py`). If the MCP cannot be
   instrumented from outside, the integration is not approved.

## Community MCPs

Community-authored MCPs are presumed unsafe until proven otherwise. To
approve one:

- Read the source. The whole source. Look for `subprocess`, `eval`, raw
  network egress beyond the documented service, and any code path that
  reads from the filesystem outside the MCP's own working directory.
- Pin to a specific commit hash, not a tag — tags can be re-pointed.
- Run it in the most restricted sandbox the deployment supports
  (`firejail` / `nsjail` / a dedicated container with no network egress
  except the documented service domain).
- Document the review in this file under §Approved MCPs, with the
  reviewer's name, the commit hash, and the date.

## Approved MCPs

_(Empty as of 2026-05-07. Add an entry per approved server.)_

| MCP | Source | Version / Commit | Reviewer | Date | Notes |
|-----|--------|------------------|----------|------|-------|

## Removal

If an approved MCP is found to be compromised, mis-scoped, or otherwise
unsafe, it is removed by:

1. Disabling the integration in Roo's config (do not wait for a deploy).
2. Rotating any credentials the MCP held.
3. Filing an incident note under `roo-standalone/docs/incidents/`.
4. Removing the entry from §Approved MCPs above with a brief reason.

## Out of scope

- This policy does not cover Anthropic-supplied tools delivered via the
  Claude API directly (those are governed by the API's own audit log).
- Skills under `roo-standalone/skills/` are not MCPs and follow the
  separate skill-review process.
