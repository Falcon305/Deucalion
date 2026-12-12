# Deucalion

Investigate a synthetic checkout outage, inspect the evidence behind a diagnosis, approve one isolated change, and watch real request counts determine whether checkout recovered.

## Run locally

Install Docker Compose v2 or later, Bash, uv, and Node.js 22 with npm. From the repository root run `./demo.sh`. Open [the dashboard](http://127.0.0.1:3000) and choose **New simulation**. The default reviewer token is `local-reviewer`. The default investigation is deterministic and requires no API key. The demo is intended for one trusted local operator.

Ctrl+C stops the app processes. Use `docker compose stop` to pause the infrastructure. The Temporal development database lives in its container. Removing that container discards pending workflows. Postgres keeps the incident history in a named volume.

## Five-minute walkthrough

1. **0:00–1:00** Start a simulation. The checkout workload sends six requests per batch and payment authorization fails every third request. Inspect the chart and the recent deployment in the timeline. The deployment is seeded context.
2. **1:00–2:00** Open the metric and payment trace. Compare the observed failures to the deployment note. Each source opens the saved excerpt, including the trace identifier. The read-only MCP server exposes the same source IDs through `uv run python diagnostics.py` over stdio.
3. **2:00–3:00** Review the proposed change to the incident's payment timeout switch. Enter the reviewer token and approve. The worker checks the digest, actor, switch version and 15-minute deadline in the same transaction as the receipt and update. Create a file named `.stop-writes` at the repo root to block execution. Remove it to enable future changes.
4. **3:00–4:00** Inspect two complete 30-second windows. Each needs at least 50 requests and fewer than 1% failures. A failed check resets the streak. After six unsuccessful windows the outcome is unverified. Expand the postmortem draft and revisit its evidence.
5. **4:00–5:00** Open **Replay lab**. Compare the latest deployment heuristic with the evidence rules on R-009, then inspect R-011 where the trace arrives after the cutoff. The rules abstain in that case.

## Architecture and configuration

Next.js proxies /api to FastAPI on port 18080. The dashboard polls the history and selected incident every 2.5 seconds. Each new firing alert starts one Temporal workflow on localhost:17233. Postgres on port 55432 stores the switch, observations, decisions, receipts and recovery windows. The sandbox creates OpenTelemetry spans and stores sample trace IDs alongside counters. [Prometheus](http://127.0.0.1:19090) scrapes the workload on port 18081. Query `checkout_requests_total` for aggregate traffic. Per-incident charts use the Postgres samples.

The Alertmanager-compatible endpoint accepts POST /api/alerts with an Authorization bearer token from ALERT_TOKEN (default local-alert). Each firing alert requires fingerprint and startsAt. Repeated deliveries share the same incident. Only these routing fields are used to start the synthetic checkout scenario. Set REVIEWER_TOKEN before startup to replace the local reviewer credential. Responders can inspect the sandbox without a token. Set ALLOW_SANDBOX_WRITES=0 to disable changes.

For optional OpenAI inference export OPENAI_API_KEY and DEUCALION_MODEL with a model that supports structured Responses output. The worker can select up to six reads from three allowlisted sources within a 100-second model budget. Only the selected synthetic observations reach the diagnosis step. Missing evidence or unavailable inference can yield an inconclusive result. INPUT_PER_MILLION and OUTPUT_PER_MILLION configure USD cost estimates. Without both rates the model cost is unknown.

## Replay and tests

Run `uv run python replay.py` for the 15 development cases and `uv run python replay.py --split release` for five reserved cases. Append `--model` to include single-pass and agent runs using the configured API. Replay never invokes the executor. Git history versions the bundles in cases.json. The scorer filters by observation time before handing sources to each strategy.

| Strategy | Development matches | Release matches | Development abstentions |
| --- | ---: | ---: | ---: |
| Latest change | 3/15 | 1/5 | 0 |
| Evidence rules | 15/15 | 5/5 | 3 |

These are synthetic regression fixtures with shared templates and explicit failure markers. The score counts exact service and category matches, including correct abstentions. The citation counter checks allowed source IDs on correct answers. Semantic support still requires human review. The CLI reports per-run inference time, p50/p95, and estimated model cost. The deterministic baseline costs $0 in model calls. Live model results have yet to be measured.

Run `uv run python -m pytest -q` with Postgres running. Run `npm --prefix web test` with Google Chrome installed and the default scripted demo running. CI runs both paths. The tests create temporary database rows and the browser simulation leaves one inspectable incident.
