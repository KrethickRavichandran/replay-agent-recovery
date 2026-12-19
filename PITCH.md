# REPLAY | Three-minute judge demo

**Opening** — “Both spreadsheets total S$955. Would you approve this export? One customer was overcharged S$15 and another was undercharged S$15. A total alone misses both errors.”

**First minute** — Select **Compare a second CSV**. Point to INV-001 and INV-002. Let a judge edit the export. Keep the source unchanged. Click **Run recovery workflow**. Use only synthetic data for cloud runs.

**Second minute** — Show the source checkpoint and the failed amount check. Explain that retrying the same export and removing duplicates each leave the wrong amounts. Reconciliation rebuilds the ledger from the trusted source. The host checks each branch before releasing a CSV. Show the corrected invoice amounts. A clean export stops before any branch runs.

**Final minute** — Point to the providers actually used. In a successful cloud run the selected planner ranks three fixed choices, Daytona isolates each trial and Nosana explains the aggregate checks. Name Nosana as the provider if it hosts the Qwen model. Claim Qwen Cloud usage only when its separate API actually runs. In local mode describe the Python processes and built-in planner. Show the evidence download. If you used Alook, show the separate manual review. Close with “Our workflow needs an authoritative source. It can catch a bad export even when the total looks perfect.”

## Submission summary

REPLAY compares an invoice export with a trusted source and tests three recovery strategies in parallel. The host checks invoice counts, IDs, amounts and totals before releasing a recovered CSV and evidence report. The prototype supports Qwen planning, Daytona sandboxes and optional Nosana review. Alook receives an aggregate summary through a manual handoff. A local rehearsal mode uses separate Python processes.
