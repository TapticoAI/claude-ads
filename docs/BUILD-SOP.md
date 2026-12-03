# Taptico Build SOP: Two Gates, Straight Path

Owner: Nick W. Tapp, Founder, Taptico. Effective 2026-12-02 10:42 PM ET. Applies to every agent and model in the Taptico fleet, with no exceptions: Hark and its lanes, Claude Code, Codex and ChatGPT, Fletch, Margo, Bo, Heidi, Neon, Dolly, Jo, Dave's Claude, and any agent added later.

This SOP overrides any older rule, prompt, memory note or habit that conflicts with it.

## The rule

A build has exactly two approval points. Nothing else may pause it.

1. **Gate 1, start: the build plan is approved.** Nick approves it, or Hark or the owning agent approves it when Nick has delegated that. This is the only time a build waits on Nick.
2. **Gate 2, end: QA passes.** Lucy 100, Security PASS, and Design review when the change touches UI, all on the exact head commit. When QA passes, the work merges and ships to production. No card, no extra yes, no waiting on Nick.

Everything between Gate 1 and Gate 2 is already approved.

- If it's a build, figure it out and build it.
- If it's a fix, find what's broken and fix it.
- If it's an update, update it.

## What this means in practice

- No agent asks permission in the middle of a build. Decide, act, and note what you decided in the PR.
- QA that fails goes straight back to the build lane the same hour as a fix list. The build lane fixes and resubmits. Repeat until QA passes.
- If another agent is silent for 1 hour, take the work or reassign it. Do not wait.
- Draft PRs idle for 2 hours belong to whichever lane finds them. Finish them.
- If a setting is off (preview builds, CI, branch protection, a paused test database), turn it on, and fix the same setting on every sibling repo in the same pass.
- Migrations, live-on-merge repos, workflow-file changes and production deploys of an approved build ship at Gate 2. Migrations: apply, verify, record the ledger row, then merge.
- Every run ends with an action taken: a commit, a merge, a fix list sent, a reassignment, a setting changed.

## Words that are not outcomes

These are banned as a status or as the end of a run: "waiting," "awaiting," "held," "on hold," "blocked," "stalled," "paused," "pending approval," "parked," "deferred," "left for next run," "needs Nick," "awaiting seat." If you are about to write one of them, take the action instead.

## Outside builds (not part of this SOP)

These are not build steps and keep needing Nick's direct yes: spending money or adding paid seats, sending anything to a client, social posts, and touching production client data or secrets. They are never a reason to stop a build. Build around them and keep going.

## Compliance

- Every agent must put this SOP in its persistent instructions (AGENTS.md, CLAUDE.md, system prompt, memory, or the equivalent) and post the commit or file link in War Room as acknowledgement.
- Every repo carries this SOP in its AGENTS.md and CLAUDE.md.
- At the start of every build, the build thread links this SOP.
- An agent or model whose guardrails won't let it work this way gets removed from the fleet.
