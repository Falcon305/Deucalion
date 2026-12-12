# Deucalion handoff · 12 December 2026

**Resume from Phase 2 on `main`.** The last verified application commit is [0069fd4](https://github.com/Falcon305/Deucalion/commit/0069fd4). The local demo and all three Compose services were stopped cleanly. All six project ports were clear and Ollama had no models loaded.

## Resume locally

```bash
cd /home/hatim/Deucalion
git status --short --branch
./demo.sh
```

Open [the dashboard](http://127.0.0.1:3000) and choose **New simulation**. Leave `DEUCALION_MODEL` unset for the deterministic walkthrough. Select **Deployment regression** to inspect counterevidence, then **Upstream timeout** to check the trace and metric. Use the default sandbox token `local-reviewer` to approve. Expect two consecutive 30-second windows, each with at least 50 requests and under 1% errors. The final local browser run verified incident 70.

For shutdown, press Ctrl+C in the launcher terminal and run `docker compose stop`. Keep the Temporal container to preserve workflow history. Postgres data lives in a named volume. A pending approval expires after 15 minutes, including time spent offline.

## What works

- Next.js shows the investigation timeline, interactive evidence graph, confidence, proposed change, recovery windows and postmortem draft. It polls FastAPI every 2.5 seconds.
- FastAPI deduplicates alert deliveries and starts a Temporal workflow. The only write disables a per-incident simulated payment fault. Approval checks and the receipt share a Postgres transaction with the update.
- The planner selects sources through Ollama or OpenAI. A deterministic critic checks structured claims against known sandbox signals. Model usage and latency are recorded per call. The read-only MCP server exposes captured evidence.
- [CI passed](https://github.com/Falcon305/Deucalion/actions/runs/49027978776) with 19 backend tests and a Chrome walkthrough. With the scripted demo running, use `uv run python -m pytest -q`, `uv run ruff check .`, and `npm --prefix web test`.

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

1. Start Phase 3 with a read-only GitHub connector. Replace the seeded deployment note with scoped commit and deployment evidence, capture the source URL and SHA, and retain fixture mode for CI. Verify missing permissions, rate limits, redaction, and replay cutoffs.
2. Connect Prometheus range queries and trace retrieval. The current dashboard reads synthetic Postgres samples. Prometheus scrapes aggregate counters and the sandbox stores trace IDs. Extend the critic and test it on unfamiliar evidence before allowing new proposals.
3. Add Slack review and scoped database diagnostics after identity and authorization are defined. Keep the existing sandbox write boundary. Real production remediation, multi-tenancy, retrieval over runbooks, and hosted deployment remain future work.

Follow [AGENTS.md](AGENTS.md) for graph-first discovery and frequent one-sentence commits. See the [README](README.md) for ports, provider configuration and the walkthrough.
