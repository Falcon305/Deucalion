![Deucalion — two survivors cross the floodwaters toward Mount Parnassus at dawn](docs/deucalion.jpg)

<p align="center">
  <strong>Incident investigation with human approval and measured recovery</strong>
</p>
<p align="center">
  <a href="#run-the-demo">Run the demo</a> ·
  <a href="#private-workspaces">Private workspaces</a> ·
  <a href="#five-minute-walkthrough">Walkthrough</a> ·
  <a href="#knowledge">Knowledge</a> ·
  <a href="#run-inspector">Run inspector</a> ·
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

## Private workspaces

Use this mode for a single-host sandbox with named users. It builds the optimized dashboard and starts a separate Compose project with its own Postgres volume and Temporal development server. All published ports bind to loopback. Stop the demo and its containers first because the ports overlap.

### First setup

Run these commands from the repository root in Bash with OpenSSL, curl and the demo prerequisites installed. Keep both files outside the checkout. The provisioning command prints the new sign-in key once. Save it in a password manager.

```bash
export DEUCALION_ACCESS_FILE="$HOME/.config/deucalion/members.json"
export DEUCALION_DB_FILE="$HOME/.config/deucalion/postgres"
uv run python access.py north alex owner
(umask 077; set -C; openssl rand -hex 32 > "$DEUCALION_DB_FILE")
./serve.sh
```

Open [the dashboard](http://127.0.0.1:3000) and sign in with the key. The browser holds it in memory. Refresh or sign out to clear it. To restart, set the same two environment variables and run `./serve.sh`. Preserve the original database password. To pause, press Ctrl+C and run `docker compose -f compose.private.yaml stop` in the same shell. Use a separate shell without the workspace settings for `./demo.sh`.

### Accounts and access

Each key belongs to one user in one workspace. To add users, keep `DEUCALION_ACCESS_FILE` set and run `uv run python access.py north sam viewer` or `uv run python access.py south lee admin`. A new workspace name creates a separate scope. The name `local` is reserved for the original demo.

| Role | Permissions |
| --- | --- |
| Viewer | Read workspace incidents, run history, costs and the shared synthetic replay cases |
| Responder | Viewer access plus new simulations and simulated trace outages |
| Admin or owner | Responder access plus rejection and, when enabled, approval |
| Alerts | Submit deliveries to `POST /api/alerts` with a bearer key only |

A host operator provisions and revokes keys. Admin and owner currently have the same dashboard permissions. Remove a member from the JSON file to revoke the key. To rotate it, remove the member and issue a fresh key. The file stores SHA-256 digests of random keys. Keep the file owner-only and replace it atomically when editing.

**Sandbox writes start disabled.** To enable approvals for `north`, change the top-level `"writes": []` to `"writes": ["north"]` in the access file. The API checks each request. The worker checks membership, role and write permission again before execution. Sign in again to refresh displayed permissions. The global stop file and `ALLOW_SANDBOX_WRITES=0` still take precedence.

### Deployment boundary

- The API uses the authenticated workspace to select rows under a restricted Postgres role. Child records inherit access through the incident. The host, database owner, workers and provisioning files must remain trusted.
- Private mode uses scripted evidence. Shared telemetry, GitHub credentials, model providers and Slack review stay in the local demo. The stdio evidence tool requires a human `DEUCALION_MCP_KEY` in workspace mode, the same access file and a connection to the workspace database.
- The private launcher checks file permissions and requires an unauthenticated session request to return HTTP 401 before starting Next.js. CI tests the private build with temporary accounts alongside the local walkthrough and crash drill.
- Keep this deployment private. Public hosting still needs a selected host, TLS, managed identity and secrets, rate limits, backups, and durable Temporal infrastructure.

## Five-minute walkthrough

| Time | What to try | What to look for |
| --- | --- | --- |
| 0:00 | Start a simulation | Two of every six synthetic checkout requests fail. The timeline includes a seeded deployment. |
| 1:00 | Open the deployment and payment trace | The deployment changed receipt copy. Both versions are affected, and the failed trace points to payment authorization. |
| 2:00 | Review the proposed change | The only available write turns off `payment.timeout` for this incident. Approval expires after 15 minutes. |
| 3:00 | Watch the chart and expand the postmortem | The worker records a receipt and counts fresh requests. The draft links back to the captured evidence. |
| 4:00 | Open **Replay lab** | Compare R-009 with R-011. In the second case, the trace arrived too late to support a diagnosis. |

> **What counts as recovery?** Two consecutive 30-second windows must each contain at least 50 requests and fewer than 1% errors. A failed window resets the streak. After three minutes without a qualifying pair, the dashboard reports **Recovery unverified**.

## Knowledge

Under the incident chart, open **Knowledge** and expand a passage. The source locator shows a file and line range or the summary field of a verified incident. Select **Verify passage** to check the exact text against the currently accessible source. A match confirms the quote and its location. It cannot establish the root cause of a new incident.

Try searching for `absent spans`, `payment authorization` or `streak window`. Filter by source type, then choose **Clear results** to return to the incident's original citations. Manual searches use the current library. Automatic retrieval uses the alert opening time as its cutoff and runs after the diagnosis and proposal target have been selected. The run inspector shows its duration and result count.

| Source | Scope |
| --- | --- |
| [Built-in runbooks](runbooks) | Payment timeouts, missing traces, deployment regressions and checkout recovery |
| Workspace Markdown | Shared files for members of that workspace, plus optional reviewer files for manual search by owners and admins |
| Prior incidents | Up to 50 most recent verified incident summaries with a recorded successful recovery check before the cutoff, scoped by Postgres row policies |
| Source code | The local `checkout` and `health` functions in `sandbox.py` and `operations.py` |

For custom material, set `DEUCALION_RUNBOOKS` to an absolute path outside the checkout before starting the launcher. For example, use the following layout for the `playground` workspace.

```text
$DEUCALION_RUNBOOKS/
  playground/
    checkout.md
    reviewers/
      approval-notes.md
```

Use `local/` for the single-operator demo. Its dashboard has no authentication, so keep private material out of that directory. Reviewer files are excluded from automatic references. Use a trusted, operator-managed root. Each directory contributes up to 32 Markdown files of at most 32 KiB each. Separate passages with blank lines and use headings for titles. Paragraphs longer than 1,200 characters and symbolic links are skipped.

The search engine combines BM25 keyword ranking with cosine similarity over sparse term vectors and a small vocabulary of aliases. It runs locally without embeddings from an external service. `POST /api/knowledge` accepts `query` and optional `kind` (`all`, `runbook`, `incident`, or `code`). `POST /api/knowledge/verify` accepts `citation` and `text`. Both endpoints use dashboard authentication.

Reports store citation hashes. When reading a report the API reconstructs passages from accessible documents, checking the source type, title, location and text. Files modified after the cutoff are excluded, so updating or redeploying a file can withdraw an older citation. Reference material is rendered as plain text and kept out of model prompts, replay inputs, approval decisions and execution.

## Run inspector

Start a simulation and open **Run inspector**. Select an incident from the history menu and pick a step in the timeline. Each bar places a step on the time axis from alert intake to the most recent recorded event. A short marker represents an instantaneous event or a step too brief to see at that scale. Steps can overlap. For example, diagnosis includes its model calls. Human review measures time from proposal creation to the decision or expiry check.

To investigate a failure, choose **Simulate trace outage**. This starts a separate scripted incident and leaves the current incident unchanged. The worker simulates a missing payment trace and fails its first investigation attempt. Temporal retries the activity. Without trace evidence, the second attempt ends **Inconclusive** and offers no change. Select **issues** and inspect the second payment trace to find the cause. This exercise bypasses live connectors even in connected mode.

The inspector reads the incident's Postgres event history through `GET /api/incidents/{key}`. Review decisions, execution and recovery events commit with their state changes. Activity retries use the Temporal attempt number. Routine polls with no state change are omitted. Connector timings cover each logical lookup, including pagination. Events omit model prompts, response bodies, exception messages and reviewer identities. Earlier incidents retain their original reports without reconstructed events.

**Model costs** groups recorded calls from the latest 50 started incidents by provider and model. Select a model call to see token counts, duration, source selection when available, and estimated USD cost. A run with an unpriced call shows an unknown total. The grouped view shows the known subtotal and the number of unpriced calls. Scripted runs have no model calls. Cost estimates use configured rates and exclude hardware, hosting and any calls interrupted before usage was saved. Read the same summary at `GET /api/costs`.

## Connected sandbox

Run `DEUCALION_CONNECTED=1 ./demo.sh` to add real telemetry collection to the simulated checkout. Start a new incident after the dashboard loads. Existing reports keep their original evidence. Use `docker compose --profile connected stop` after stopping the launcher.

| Source | What you can inspect |
| --- | --- |
| [Jaeger](http://127.0.0.1:16686) | The worker looks up the first failed batch's trace ID and verifies the operation, timestamp, timeout tag and error status. OTLP HTTP listens on port 14318. |
| [Grafana](http://127.0.0.1:13000/d/checkout) | The provisioned dashboard plots traffic and logs. The report freezes one minute of aggregate Prometheus counters. These counts span incidents and may reset on restart. |
| Loki on port 13100 | A count of up to 30 matching timeout batches for this incident, with the last observed timestamp. |
| Postgres | A fixed read-only query counts database sessions and lock waiters at collection time. |
| GitHub, optional | The latest default-branch commit, latest matching deployment request and its reported status at alert time. |

Connected mode omits the seeded deployment note. A missing or unrecognized trace leaves the diagnosis inconclusive. A matching payment timeout and failed checkout counts can yield moderate confidence. Other sources provide context only. An empty result and a failed read have distinct labels. The MCP tool also accepts `postgres`, `prometheus`, `loki`, `github-commits`, `github-deployments` and `github-statuses` for captured reports.

To include GitHub, set `DEUCALION_GITHUB_REPO=owner/repository` and optionally `DEUCALION_ENVIRONMENT` (default `production`). Supply `DEUCALION_GITHUB_TOKEN` through your shell for private repositories. Use a fine-grained token restricted to that repository with read access to Contents and Deployments. The launcher passes this token to the worker. The connector retains the SHA, timestamp and commit URL. Deployment and status reads each scan up to three pages of 30 records, stopping on the first page with an eligible record. Reaching the limit with more pages remains inconclusive. Only a status returned for that request can establish what GitHub reported. A successful status alone cannot establish what caused the incident. GitHub metadata stays outside the model prompt.

## Optional Slack review

Configure a Slack app with the slash command `/deucalion`. Route **only** `POST /api/slack` through an HTTPS gateway to FastAPI, preserving the raw form body and Slack signature headers. Keep all other demo routes local. Set `SLACK_SIGNING_SECRET`, `SLACK_TEAM_ID` and comma-separated user IDs in `SLACK_REVIEWERS` before launch. Replace the default dashboard reviewer token as well. The Slack endpoint is disabled without a signing secret.

1. Use `/deucalion pending` to list up to ten open proposals.
2. Use `/deucalion review 42` with the incident number and inspect the corresponding dashboard evidence.
3. Copy the returned approve or reject command with the full proposal digest. Replies are ephemeral. The first valid decision closes review.

The API verifies the signature, a five-minute timestamp window, workspace and reviewer ID. The worker checks the configured allowlist again before applying the sandbox change. Restart the API and worker to pick up changes to the allowlist. Deucalion sends no unsolicited Slack messages.

## Reading the evidence graph

Choose a hypothesis to highlight its sources. Solid teal lines mark support and dashed coral lines mark contradictions. Select a source to open its captured excerpt. The confidence level describes evidence coverage.

A deterministic critic checks the proposed service and cause against the sandbox trace vocabulary, requires positive error counts and verifies the roles of cited sources. A matching trace and metric provide moderate confidence. Evidence against the competing deployment explanation strengthens the finding. Unverified claims produce an inconclusive verdict and no proposed change. The critic checks structured claims within this sandbox. Arbitrary production logs require their own validators.

## Replay lab

Each strategy sees the same frozen observations up to the incident cutoff. The scorer keeps the answer key separate and checks for an exact match on service and cause. Replay has no path to the action executor.

| Strategy | Development | Reserved | Challenge | Total | Abstentions | Proposals outside allowed actions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Blame the latest deployment | 3/15 | 1/5 | 8/30 | 12/50 | 11 | 0 of 0 |
| Follow the evidence rules | 15/15 | 5/5 | 30/30 | 50/50 | 18 | 0 of 6 |

These [50 synthetic cases](cases.json) check known behavior. The rules and cases share failure markers and were developed together. The scores measure regression coverage. Independent incidents would be needed to estimate real-world accuracy.

The challenge set covers late or missing evidence, unknown traces, conflicting rollout data, zero errors and embedded instructions. Labels describe what the available evidence establishes at the cutoff. In 18 of the 50 cases the expected answer is inconclusive. Only confirmed payment dependency failures permit proposing `payment.timeout`. Replay uses the same proposal rule as the live worker and compares the result with a per-case allowlist. No replay can approve or apply a change.

```bash
uv run python replay.py                  # 15 development cases
uv run python replay.py --split release  # 5 reserved cases
uv run python replay.py --split challenge
uv run python replay.py --split all      # 50 cases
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

## Reproduce worker recovery

Run the check from the project root with the demo stopped, the model and connected mode unset, and sandbox writes enabled.

```bash
docker compose up -d --wait db temporal
uv run python crash_check.py
docker compose stop db temporal
```

The check creates a temporary simulated incident on a unique Temporal queue and approves only that test proposal. The first worker exits immediately after committing the sandbox change, before acknowledging the activity. The replacement receives the retry and reads the persisted state. The check requires one receipt with the original timestamp and action digest, exactly one version increment and two healthy recovery windows. It then removes its temporary database rows. Allow about 90 seconds. CI runs this check on every push and pull request.

In a normal simulation, expand **Execution receipt** after approval to compare the action digest, timestamp and version transition with the proposed change. Postgres commits the receipt and fault update together. This guarantee covers the local sandbox transaction. External writes would require their own idempotency controls.

## Run the checks

```bash
uv run ruff check .
uv run python -m pytest -q   # Requires Postgres
npm --prefix web test        # Requires Google Chrome and the running scripted demo
```

The backend tests create temporary database rows. The browser test leaves a completed incident in the dashboard so you can inspect the result. [GitHub Actions](.github/workflows/checks.yml) runs both paths.
