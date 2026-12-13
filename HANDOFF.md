# Deucalion handoff · 13 December 2026

**Resume from Phase 4 on `main`.** The default demo uses fixtures. Set `DEUCALION_CONNECTED=1` to collect telemetry and optionally configure GitHub and Slack as described in the [README](README.md#connected-sandbox).

## Resume locally

```bash
cd /home/hatim/Deucalion
git status --short --branch
./demo.sh
```

Open [the dashboard](http://127.0.0.1:3000) and choose **New simulation**. Leave `DEUCALION_MODEL` unset for the deterministic walkthrough. Select **Deployment regression** to inspect counterevidence, then **Upstream timeout** to check the trace and metric. Use the default sandbox token `local-reviewer` to approve. Expect two consecutive 30-second windows, each with at least 50 requests and under 1% errors. In connected mode, expect moderate confidence, a Jaeger link and no seeded deployment.

For shutdown, press Ctrl+C in the launcher terminal and run `docker compose --profile connected stop`. Keep the Temporal container to preserve workflow history. Postgres data lives in a named volume. A pending approval expires after 15 minutes, including time spent offline.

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

1. For Phase 5, build the run inspector from the project brief. Record per-stage durations, retries, connector failures and model costs. Show a failed investigation end to end in the dashboard.
2. Evaluate retrieval over permission-scoped runbooks and historical cases with verifiable passage citations. Keep reference material separate from commands and approval decisions.
3. Verify Slack against a dedicated workspace when credentials and an HTTPS route are available. Only expose the signed endpoint. Multi-tenancy and hosted deployment remain future work.

Follow [AGENTS.md](AGENTS.md) for graph-first discovery and frequent one-sentence commits. See the [README](README.md) for ports, provider configuration and the walkthrough.
