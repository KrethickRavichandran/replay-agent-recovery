# REPLAY — 3-minute pitch and submission text

## Project description (copy into submission)

REPLAY is a recovery layer for autonomous AI workflows. When an agent produces an invalid intermediate artifact, REPLAY restores its last verified checkpoint, plans recovery strategies with Qwen, executes independent candidate branches in Daytona sandboxes, and commits only the output that passes deterministic integrity checks. Our MVP demonstrates a corrupted invoice workflow with three concurrent recovery strategies and provides an auditable evidence report plus a verified CSV. It replaces blind retries with evidence-driven recovery.

**Demo claim:** the project integrates Daytona and Qwen adapters; claim real live usage only after running them successfully with your sponsored credentials. Otherwise identify the run as local.

## 0:00–0:35 | Problem

"Developers have Git. Documents have version history. But autonomous AI agents can spend ten minutes processing a task and fail at the very last step. Blindly retrying can repeat the same mistake, or even make things worse.

We built REPLAY: a recovery layer that helps agents recover from a verified checkpoint instead of restarting blindly."

## 0:35–1:50 | Live demo

[Open dashboard. Confirm live Daytona and Qwen modes if keys are configured. Select mixed fault. Click Run.]

"Here we have six invoices worth $955. The agent's export introduces two controlled errors: it duplicates an invoice and changes another amount. The total is now $1,095. REPLAY detects that the output fails our ledger integrity rules.

We restore the same canonical checkpoint, identified by this SHA-256 hash. Qwen plans and ranks three strategies. Each strategy runs in an independent Daytona sandbox, so one branch can't overwrite another branch's files."

[Point to IDs only if real Daytona run. Wait for results.]

"One strategy retries unchanged. It fails. Another removes duplicates, but the incorrect amount remains. Reconciliation compares the output against the trusted source and passes all four checks. The output is now $955. We commit only the verified result and can download its audit evidence."

[If the review succeeded, show how Nosana explains the failed checks. Show the Alook handoff only if you performed it. For a local run, describe the built-in planner and separate Python processes instead of claiming live API use.]

## 1:50–2:30 | Technical differentiator

"Most AI products treat the model's answer as the result. REPLAY treats it as a candidate. The planner proposes a strategy; independent deterministic verification decides if it can be committed. Daytona gives each candidate its own execution environment and enables concurrent experiments. This prototype is intentionally narrow: file-level, ledger-based recovery."

## 2:30–3:00 | Close

"Imagine applying this pattern to reporting, data migration, and other multi-step business workflows. Instead of only making AI agents smarter, we make their failures recoverable. REPLAY: checkpoint, fork, verify, recover."

## Questions judges may ask

**Why not just retry?**
A deterministic bug can fail repeatedly. Alternative controlled recovery strategies are tested against the same source and only verified work is committed.

**Why Daytona?**
Independent candidate files and processes, real execution evidence, parallel trials, and sandbox lifecycle management.

**Why Qwen?**
The model interprets failure checks and proposes a prioritized recovery plan and justification. It does not control the trusted verifier or run arbitrary code.

**Is this a VM snapshot?**
No. This MVP restores a canonical file-level checkpoint. Future extensions could use richer runtime snapshot features with careful handling of external effects.

**Does it work on every workflow?**
Not yet. This verifies an invoice-export workflow using explicit invariants. The framework can support additional domain-specific adapters later.

**Do the branches always pass?**
No. The demo shows two candidates rejected. If none pass, no verified artifact is emitted. No guaranteed recovery claim.

**What about production use?**
We'd add durable storage, secrets management, authorization, external side-effect controls and pluggable verification tests. The present server is local-only.
