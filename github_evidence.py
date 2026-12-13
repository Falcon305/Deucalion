"""Capture only scoped GitHub metadata, never commit messages or deployment payloads."""

import os
import re
from datetime import datetime, timezone

import httpx


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def github_changes(repo, cutoff, token=None, transport=None):
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo) or repo.split("/")[
        1
    ] in (".", ".."):
        raise ValueError("Expected owner/repository")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    until = datetime.fromtimestamp(cutoff, timezone.utc).isoformat()
    endpoints = [
        ("commits", {"until": until, "per_page": 1}, "GitHub commit"),
        (
            "deployments",
            {
                "per_page": 30,
                "environment": os.getenv("DEUCALION_ENVIRONMENT", "production"),
            },
            "Deployment request",
        ),
    ]
    results = []
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{repo}/",
        headers=headers,
        timeout=4,
        transport=transport,
    ) as client:
        for endpoint, params, title in endpoints:
            source = {
                "id": "github-" + endpoint,
                "title": title,
                "at": cutoff,
                "status": "unavailable",
            }
            results.append(source)
            try:
                response = client.get(endpoint, params=params)
                if response.status_code in (403, 429) and (
                    response.status_code == 429
                    or response.headers.get("x-ratelimit-remaining") == "0"
                    or "retry-after" in response.headers
                ):
                    source.update(detail="GitHub rate limit reached.")
                    continue
                response.raise_for_status()
                records = response.json()
                if not isinstance(records, list):
                    raise ValueError
                source.update(
                    status="empty",
                    detail="No matching activity before the cutoff in this page.",
                )
                candidates = []
                for record in records:
                    at = timestamp(
                        record["created_at"]
                        if endpoint == "deployments"
                        else record["commit"]["committer"]["date"]
                    )
                    sha = record["sha"]
                    if at <= cutoff and re.fullmatch("[a-f0-9]{40}", sha):
                        candidates.append((at, sha))
                if candidates:
                    at, sha = max(candidates)
                    source.update(
                        status="captured",
                        detail=f"{repo} · {title} · {sha[:12]}",
                        at=at,
                        sha=sha,
                        url=f"https://github.com/{repo}/commit/{sha}",
                    )
            except httpx.HTTPStatusError as exc:
                source.update(
                    detail=f"GitHub returned HTTP {exc.response.status_code}. Check repository access."
                )
            except (
                httpx.RequestError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
            ):
                source.update(
                    status="unavailable",
                    detail="GitHub response unavailable or invalid.",
                )
    return results
