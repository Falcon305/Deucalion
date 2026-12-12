# Deucalion

Prefer codebase-memory-mcp for code discovery. Index the repo first if needed, then use search_graph, trace_path and get_code_snippet. Fall back to text search for configuration, literal strings or gaps in the graph.

Commit each verified increment with one short sentence. Keep investigation tools read-only. Only the sandbox executor may apply an approved change. Keep replay labels outside diagnostic responses.

Run ./demo.sh for the local workspace. With Postgres up, use uv run python -m pytest -q and uv run ruff check . for the backend. From web, use npx tsc --noEmit and npm test with the demo running.
