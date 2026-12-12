![Deucalion — two survivors cross the floodwaters toward Mount Parnassus at dawn](docs/deucalion.jpg)

<p align="center">
  <strong>Incident investigation with human approval and measured recovery</strong>
</p>
<p align="center">
  <a href="#run-the-demo">Run the demo</a> ·
  <a href="#five-minute-walkthrough">Walkthrough</a> ·
  <a href="#replay-lab">Replay lab</a> ·
  <a href="#under-the-hood">Architecture</a> ·
  <a href="https://github.com/Falcon305/Deucalion/actions/workflows/checks.yml">CI runs</a>
</p>

**One in three checkouts is failing. A deployment went out three minutes ago. Would you roll it back?**

Deucalion gives you the deployment note, the error counts, and a payment trace. Follow the evidence, decide whether to disable a simulated payment fault, then watch the next minute of traffic to see if checkout recovers.

The name comes from the Greek flood myth. Deucalion and Pyrrha survive the deluge and help repopulate the earth. Their story inspired the last step in this sandbox. After the intervention, you still have to show that life has returned.

## Run the demo

You'll need Docker with Compose v2 or later, Bash, [uv](https://docs.astral.sh/uv/), and Node.js 22 with npm. The scripted investigation runs locally without an API key.

```bash
git clone https://github.com/Falcon305/Deucalion.git
cd Deucalion
./demo.sh
```

Open [the dashboard](http://127.0.0.1:3000), select **New simulation**, and use `local-reviewer` when you're ready to approve or reject the change. The sandbox is designed for one trusted local operator.

<details>
<summary>Stopping and restarting</summary>

Press Ctrl+C to stop the app processes. Run `docker compose stop` to pause the infrastructure and `./demo.sh` to resume. Removing the Temporal development container discards pending workflows. Postgres keeps incident history in a named volume.

</details>

## Five-minute walkthrough

| Time | What to try | What to look for |
| --- | --- | --- |
| 0:00 | Start a simulation | Two of every six synthetic checkout requests fail. The timeline includes a seeded deployment. |
| 1:00 | Open the deployment and payment trace | The deployment changed receipt copy. Both versions are affected, and the failed trace points to payment authorization. |
| 2:00 | Review the proposed change | The only available write turns off `payment.timeout` for this incident. Approval expires after 15 minutes. |
| 3:00 | Watch the chart and expand the postmortem | The worker records a receipt and counts fresh requests. The draft links back to the captured evidence. |
| 4:00 | Open **Replay lab** | Compare R-009 with R-011. In the second case, the trace arrived too late to support a diagnosis. |

> **What counts as recovery?** Two consecutive 30-second windows must each contain at least 50 requests and fewer than 1% errors. A failed window resets the streak. After three minutes without a qualifying pair, the dashboard reports **Recovery unverified**.

## Reading the evidence graph

Choose a hypothesis to highlight its sources. Solid teal lines mark support and dashed coral lines mark contradictions. Select a source to open its captured excerpt. The confidence level describes evidence coverage.

A deterministic critic checks the proposed service and cause against the sandbox trace vocabulary, requires positive error counts and verifies the roles of cited sources. A matching trace and metric provide moderate confidence. Evidence against the competing deployment explanation strengthens the finding. Unverified claims produce an inconclusive verdict and no proposed change. The critic checks structured claims within this sandbox. Arbitrary production logs require their own validators.

## Replay lab

Each strategy sees the same frozen observations up to the incident cutoff. The scorer keeps the answer key separate and checks for an exact match on service and cause. Replay has no path to the action executor.

| Strategy | Development matches | Reserved matches | Development abstentions |
| --- | ---: | ---: | ---: |
| Blame the latest deployment | 3/15 | 1/5 | 0 |
| Follow the evidence rules | 15/15 | 5/5 | 3 |

These results measure scripted behavior on [20 synthetic cases](cases.json) with shared templates and explicit failure markers. Three development cases reward abstaining when evidence is missing. Run the optional model benchmark separately to measure performance on your hardware.

```bash
uv run python replay.py                  # 15 development cases
uv run python replay.py --split release  # 5 reserved cases
uv run python replay.py --model          # Add single-pass and agent runs
```

The JSON report includes per-run timings, p50 and p95 latency, and estimated model costs. Scripted runs spend $0 on inference. The citation score checks allowed source IDs on correct answers. A human still needs to judge whether each source supports the claim.

## Under the hood

```mermaid
flowchart LR
    A[Alert or simulation] --> B[FastAPI] --> C[Temporal workflow]
    C --> D[Capture evidence] --> E{Reviewer}
    E -->|Approve| F[Disable fault]
    E -->|Reject| G[Record decision]
    F --> H[Check fresh traffic] --> I[Postmortem draft]
```

The worker checks the reviewer, proposal digest, switch version, and expiry before applying the change. Postgres records the receipt and switch update in one transaction. If the worker restarts, a retry can read the committed result.

<details>
<summary><strong>Services, telemetry, and MCP</strong></summary>

| Component | Local endpoint | Responsibility |
| --- | --- | --- |
| Next.js | [Dashboard](http://127.0.0.1:3000) | Polls incident history and the selected incident every 2.5 seconds |
| FastAPI | [API docs](http://127.0.0.1:18080/docs) | Accepts alerts, serves evidence, and records reviewer decisions |
| Temporal | `localhost:17233` | Coordinates one workflow per firing alert |
| Postgres | `localhost:55432` | Stores samples, snapshots, switches, decisions, receipts, and recovery windows |
| Prometheus | [Query console](http://127.0.0.1:19090) | Scrapes port 18081 for aggregate `checkout_requests_total` |

The workload creates OpenTelemetry spans and saves trace IDs alongside request counts. The dashboard charts per-incident Postgres samples. Launch the read-only MCP server with `uv run python diagnostics.py` over stdio. Its `evidence` tool accepts an incident number and a source ID such as `metric`, `trace`, or `change`.

</details>

<details>
<summary><strong>Alert intake and approval controls</strong></summary>

Send Alertmanager-compatible deliveries to `POST /api/alerts` with a bearer token. Each firing alert needs `fingerprint` and `startsAt`. Duplicate deliveries share an incident. These fields identify the simulated checkout scenario.

| Setting | Default | Effect |
| --- | --- | --- |
| `ALERT_TOKEN` | `local-alert` | Authenticates alert deliveries |
| `REVIEWER_TOKEN` | `local-reviewer` | Authorizes approval and rejection |
| `ALLOW_SANDBOX_WRITES` | `1` | Set to `0` before startup to block execution |

Responders can inspect evidence without a token. To block execution while the worker is running, create `.stop-writes` at the repository root. Remove it to allow future changes.

</details>

<details>
<summary><strong>Model providers, routing and usage</strong></summary>

Use the default scripted mode for a reproducible demo. For model-driven investigations, configure the worker before starting it. For example, with a running Ollama service and a locally installed model that supports structured output, use the following commands.

```bash
export DEUCALION_PROVIDER=ollama
export DEUCALION_MODEL=qwen2.5:0.5b
./demo.sh
```

Ollama uses the loopback chat endpoint on port 11434. For OpenAI, set `DEUCALION_PROVIDER=openai`, export `OPENAI_API_KEY`, and set `DEUCALION_MODEL` to a model supporting structured Responses output. With either provider, set `DEUCALION_TRIAGE_MODEL` to route source selection to a smaller model automatically. Diagnosis uses the primary model. Both stages share a 100-second budget and the planner can request up to six reads from three allowed sources.

Expand the token count under **Investigation** to see the model, latency and input/output tokens for each call. Ollama reports zero API charges and excludes hardware and power costs. For OpenAI, configure USD rates with `INPUT_PER_MILLION` and `OUTPUT_PER_MILLION`. A distinct triage model uses `TRIAGE_INPUT_PER_MILLION` and `TRIAGE_OUTPUT_PER_MILLION`. Missing prices leave the total unknown.

</details>

## Run the checks

```bash
uv run ruff check .
uv run python -m pytest -q   # Requires Postgres
npm --prefix web test        # Requires Google Chrome and the running scripted demo
```

The backend tests create temporary database rows. The browser test leaves a completed incident in the dashboard so you can inspect the result. [GitHub Actions](.github/workflows/checks.yml) runs both paths.
