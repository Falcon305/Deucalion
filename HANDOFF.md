# Deucalion handoff · 13 December 2026

**Resume from Phase 7 on `main`.** The default demo uses fixtures. Set `DEUCALION_CONNECTED=1` to collect telemetry and optionally configure GitHub and Slack as described in the [README](README.md#connected-sandbox).

## Resume locally

```bash
cd /home/hatim/Deucalion
git status --short --branch
./demo.sh
```

Open [the dashboard](http://127.0.0.1:3000) and choose **New simulation**. Leave `DEUCALION_MODEL` unset for the deterministic walkthrough. Select **Deployment regression** to inspect counterevidence, then **Upstream timeout** to check the trace and metric. Use the default sandbox token `local-reviewer` to approve. Expect two consecutive 30-second windows, each with at least 50 requests and under 1% errors. In connected mode, expect moderate confidence, a Jaeger link and no seeded deployment.

For shutdown, press Ctrl+C in the launcher terminal and run `docker compose --profile connected stop`. Keep the Temporal container to preserve workflow history. Postgres data lives in a named volume. A pending approval expires after 15 minutes, including time spent offline.

## Phase 7 knowledge retrieval

The private stack is stopped. The existing `playground` workspace, Postgres volume and owner key are preserved. To resume that stack, set the two paths in [Private workspaces](README.md#private-workspaces) and run `./serve.sh`. Keep the existing password and membership file.

Open **Knowledge** on the incident dashboard. New reports include exact passage citations. Older reports can still use live search. The [knowledge guide](README.md#knowledge) describes workspace and reviewer-only Markdown, history cutoffs, code excerpts and the verification endpoint. The local search uses keyword and sparse vector scoring. These passages do not feed the diagnostic model or executor.

## Phase 6 private workspaces

Use the [workspace guide](README.md#private-workspaces) to provision accounts and start `./serve.sh`. This mode uses a separate private Compose project and an optimized Next.js build. The dashboard holds the key in memory. Approval requires an owner or admin and explicit enablement for that workspace. The worker rechecks the directory before execution. Tests use temporary credentials only.

Postgres row policies scope request access to incidents, samples, receipts and events. The worker and migrations use a privileged connection. A dedicated CI job tests the private build across two workspaces, while the default job exercises the local demo. Shared connectors and model credentials remain local-only. There is no public endpoint.

## Phase 5 run inspector

Start a simulation, open **Run inspector**, then choose **Simulate trace outage**. The first investigation attempt fails and the retry ends inconclusive. Inspect each payment trace and the reason on the diagnosis. A normal approved simulation records the review, one applied change and its recovery windows. Older runs have no historical event log.

The `run_event` table stores timings, statuses, retry attempts and selected metadata. `/api/costs` groups model calls from the last 50 started incidents. Backend tests use mocked OpenAI usage followed by a timeout. No paid model calls are required. The crash drill also checks that a real executor retry was recorded.

## Phase 4 verification

- `uv run python crash_check.py` interrupted the executor after commit. A replacement worker completed the workflow with the same timestamp, one receipt and one version increment. Both 30-second windows passed with 330 requests total and no errors. See the [recovery check](README.md#reproduce-worker-recovery) before repeating it.
- Replay Lab includes 30 new challenge cases. Run `uv run python replay.py --split all` for all 50 synthetic cases. Rules matched all labels including 18 abstentions and proposed six allowed changes. These are regression fixtures.
- A read-only check of public `withastro/docs` with `DEUCALION_ENVIRONMENT=Production` returned different commit and deployment SHAs and a successful deployment status. Status evidence remains separate from causal evidence.

## What works

- Next.js shows the investigation timeline, interactive evidence graph, confidence, proposed change, recovery windows and postmortem draft. It polls FastAPI every 2.5 seconds.
- FastAPI deduplicates alert deliveries and starts a Temporal workflow. The only write disables a per-incident simulated payment fault. Approval checks and the receipt share a Postgres transaction with the update.
- The planner selects sources through Ollama or OpenAI. A deterministic critic checks structured claims against known sandbox signals. Model usage and latency are recorded per call. The read-only MCP server exposes captured evidence.
- Connected incident 101 captured Prometheus, Loki, Jaeger, Postgres and a GitHub commit. GitHub returned no deployment requests. Stopping Jaeger for incident 102 produced an inconclusive report with no proposal.
- Signed Slack requests were tested locally with synthetic identities. No Slack workspace is connected. The API and worker must share the team and reviewer configuration.
- Run `uv run python -m pytest -q` with Postgres running and `uv run ruff check .`. In `web`, run `npx tsc --noEmit` and `npm test` with the default demo or `DEUCALION_CONNECTED=1 npm test` with the connected demo. Leave the model disabled for browser checks.

## Local model baseline

Run from the repository root with Ollama running and the named model installed. Change the model to `qwen2.5:0.5b` to repeat the smaller-model run.

```bash
DEUCALION_PROVIDER=ollama DEUCALION_MODEL=llama3.2:1b uv run python replay.py --model --split release
```

| Strategy | Exact matches | Abstentions | Median per case |
| --- | ---: | ---: | ---: |
| Qwen 2.5 0.5B, single pass | 0/5 | 5 | 11.4 s |
| Qwen 2.5 0.5B, agent | 0/5 | 5 | 26.5 s |
| Llama 3.2 1B, single pass | 2/5 | 3 | 14.4 s |
| Llama 3.2 1B, agent | 2/5 | 3 | 35.3 s |

The same five synthetic cases produced 5/5 for evidence rules and 1/5 for the latest change heuristic. These small, templated cases informed prompt refinement. Use fresh cases for independent evaluation. OpenAI routing and pricing were tested with mocks. Live OpenAI performance is unknown.

## Next session

1. Select a hosting target and identity provider before any public rollout. Plan TLS, rate limits, backups, managed Temporal and database credentials with separate service privileges.
2. Measure search relevance on fresh operator queries. Consider retaining immutable runbook revisions for historical citation review while respecting permission changes.
3. Scope connector credentials and model spending per workspace. Verify Slack with a dedicated workspace and an HTTPS route when available.

Follow [AGENTS.md](AGENTS.md) for graph-first discovery and frequent one-sentence commits. See the [README](README.md) for ports, provider configuration and the walkthrough.
