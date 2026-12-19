# REPLAY — Autonomous Agent Recovery Infrastructure
## Live demo with two providers

Run START_HERE.bat and choose 2. Fill DAYTONA_API_KEY and NOSANA_API_KEY locally. Leave QWEN_API_KEY blank if you lack an active Qwen Cloud account. The default inference model is qwen/qwen3.8-27b. Confirm availability in the Nosana playground. Select Daytona execution and Nosana planning. Optional review sends a second request to the same provider. This route uses a Qwen model hosted by Nosana. Only select Qwen Cloud if you have that separate service configured.

If the model returns malformed JSON, select the built-in planner and keep Daytona and Nosana review enabled. Live requests consume credits. Check the runtime IDs, actual planner and review result in the evidence file before claiming live usage.

## Try the equal-total test

Choose **Compare a second CSV**. The sample moves S$15 between two invoices while keeping the total at S$955. Edit the export to challenge the checks. The source must be trusted. Reconciliation restores those original values and discards unmatched changes. Use synthetic data only. See [the demo script](PITCH.md).


> Failure isn't final. Checkpoint. Fork. Verify. Recover.

For the **Daytona HackSprint — End of Year Hack (19 December 2026)**.

## Run on Windows

Extract the archive. With Python 3.10+ installed, double-click **START_HERE.bat**.

1. Choose **1** for the offline rehearsal. Click **Run recovery workflow**. Expect S$1,095 to recover to S$955.
2. For live mode close the server and choose **2**. This creates a virtual environment, installs the SDK and opens .env in Notepad. Save your own credentials, then close Notepad. Choose **3** for later runs.
3. Check the selected providers and use synthetic data. A configured key alone does not prove live execution. Inspect three Daytona IDs, branch checks, Qwen planning events and the Nosana review. Download the JSON report before closing the app.

The event [starter](https://github.com/TeckTinkerere/hacksprint-sg-starter) lists [Daytona](https://qr.mohdaslam.dev/r/hs-daytona), [Qwen](https://qr.mohdaslam.dev/r/hs-qwen) and [Nosana](https://qr.mohdaslam.dev/r/hs-nosana) credits. Use the Alook code on the organizer slide. No keys are bundled.

- Set DAYTONA_API_KEY and keep DAYTONA_VERSION=v0 to match the starter.
- Set QWEN_API_KEY. Use your console's compatible base URL if the sample endpoint fails.
- Set NOSANA_API_KEY and NOSANA_MODEL using the exact deployment model ID. Nosana receives only the failure category and summary checks and returns an advisory explanation. Its failure cannot overturn a verified result.
- Alook is a manual handoff. With Node.js 22.12+ run ALOOK.bat, open http://localhost:15210 and set up planner and reviewer agents. After a run click **Copy Alook handoff**, inspect the aggregate results and paste into your Alook channel. No automatic sending.
- Keep .env private. Never commit keys. Cloud execution can consume credits. Check your Daytona dashboard if cleanup fails.
- macOS/Linux users can run `python3 replay.py --local`. For live execution install requirements.txt in a virtual environment, copy .env.example to .env, configure it and run `python3 replay.py`.

## Product

AI agents are increasingly entrusted with multistep processes. A bad tool call or corrupted intermediate artifact can invalidate an entire workflow. Existing retry mechanisms can repeat the same fault. REPLAY restores a trusted checkpoint, runs competing recovery strategies independently, verifies outputs with deterministic tests, and commits only a verified artifact.

### Architecture

```
Source CSV -> canonical JSON checkpoint + SHA-256
                     |
              fault-injected export
                     |
             integrity check fails
                     |
              Qwen recovery planner
                     |
        +------------+------------+
        |            |            |
  Daytona A     Daytona B     Daytona C
  Retry         Deduplicate   Reconcile source
        |            |            |
        +------------+------------+
                     |
         Deterministic verification
                     |
         Commit verified CSV + JSON evidence
```

- **Daytona integration:** each candidate gets a separate cloud sandbox, receives the same hashed source checkpoint, writes a checkpoint file and a result file in its own environment, executes the trusted recovery worker, returns evidence marked with its sandbox ID, and is cleaned up. Runs are submitted concurrently.
- **Qwen integration:** sends the fault class and failed check names over the OpenAI-compatible API; asks for a ranked set of three allowlisted strategies plus rationale. Only those known strategies can execute. Qwen cannot override the independent checks. No invoice records or API credentials are included in the planning prompt.
- **Independent verification:** exact invoice cardinality, set of IDs, every amount, and total. The result is accepted only if all tests pass. Canonical SHA-256 hashes identify checkpoint and result artifacts. The artifact is exported only when verified. If no branch succeeds, the workflow retains checkpoint evidence and refuses to commit an invalid result.
- **Fallback:** local child processes use independent temporary directories and execute exactly the same trusted worker. These are not security sandboxes. The built-in planner is deterministic, not AI.
- **Privacy:** local server binds to 127.0.0.1. In Daytona mode, invoice data is transmitted to the Daytona cloud; use synthetic demo data, not sensitive customer data.
- **Scope:** prototype for a bounded ledger workflow; deliberate fault injection is a controlled demo. File and workflow state checkpoints, not full machine snapshots. No arbitrary model-generated code, no generic external API compensation, no persistence across application restart. Future work: plug-in workflow adapters, durable encrypted checkpoint storage, richer policy tests, and safe compensation for external side effects.
- The host recomputes all checks before selecting a result. Sponsor adapter tests use simulated responses. Confirm the event's sponsor requirements before submitting.

## Demo results (default synthetic ledger)

Source: 6 invoices, S$955.00. Mixed fault: a duplicate INV-001 (+S$125) and a changed INV-002 (+S$15), total S$1,095.00.

| Strategy | Expected result |
|---|---|
| Retry unchanged | Rejected; duplicate and incorrect amount persist |
| Deduplicate | Rejected; incorrect amount persists |
| Reconcile source | Passes all four checks, restores S$955.00 |

Actual executions and timings appear on the dashboard. The CSV and JSON report buttons download the actual output, not precomputed examples.

## Tests

`python -m unittest discover -s tests -v`

Coverage: all three fault types × three local strategies; checkpoint hash mismatch; invalid CSV; complete workflow. HTTP endpoints were smoke-tested end-to-end including both artifacts. Live provider credentials were not available during initial development, so live execution must be validated with the hackathon account.

## Official technical references

- Daytona v2 SDK quickstart: https://www.daytona.com/docs/quickstart
- Daytona v2 sandbox reference: https://www.daytona.com/docs/python-sdk/sandbox
- Daytona v0 SDK: https://www.daytona.io/docs/python-sdk/
- Qwen API format and workspace base URLs: https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope
- Event: https://luma.com/daytonasgdec
