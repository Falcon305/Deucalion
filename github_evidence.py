"""Capture only scoped GitHub metadata, never commit messages or deployment payloads."""

import os
import re
from datetime import datetime, timezone

import httpx

from run_log import timed_read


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
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{repo}/",
        headers=headers,
        timeout=4,
        transport=transport,
    ) as client:
        commit = lookup(
            client, "commits", "GitHub commit", cutoff, {"until": until, "per_page": 1}
        )
        deploy = lookup(
            client,
            "deployments",
            "Deployment request",
            cutoff,
            {
                "environment": os.getenv("DEUCALION_ENVIRONMENT", "production"),
                "per_page": 30,
            },
        )
        results = [commit, deploy]
        for source in results:
            if source["status"] == "captured":
                sha = source["sha"]
                source.update(
                    detail=f"{repo} · {source['title']} · {sha[:12]}",
                    url=f"https://github.com/{repo}/commit/{sha}",
                )
        if "deployment_id" in deploy:
            status = lookup(
                client,
                f"deployments/{deploy['deployment_id']}/statuses",
                "Deployment status",
                cutoff,
                {"per_page": 30},
            )
            if status["status"] == "captured":
                status.update(
                    sha=deploy["sha"],
                    url=deploy["url"],
                    detail=f"{deploy['sha'][:12]} · GitHub reported {status['state']}.",
                )
            results.append(status)
        return results


@timed_read
def lookup(client, path, title, cutoff, params):
    kind = path.split("/")[-1]
    item = dict(id="github-" + kind, title=title, at=cutoff, status="unavailable")
    try:
        for page in range(1, 4):
            # Rebuild each scoped request locally. Never pass credentials to a Link URL.
            response = client.get(path, params={**params, "page": page})
            if response.status_code == 429 or (
                response.status_code == 403
                and (
                    response.headers.get("x-ratelimit-remaining") == "0"
                    or "retry-after" in response.headers
                )
            ):
                return dict(item, detail="GitHub rate limit reached.")
            response.raise_for_status()
            records = response.json()
            if not isinstance(records, list):
                raise ValueError
            candidates = []
            for record in records:
                at = timestamp(
                    record["commit"]["committer"]["date"]
                    if kind == "commits"
                    else record["created_at"]
                )
                if at <= cutoff:
                    candidates.append((at, record))
            if candidates:
                at, record = max(candidates, key=lambda pair: pair[0])
                if kind == "statuses":
                    state = record["state"]
                    if state not in (
                        "error",
                        "failure",
                        "inactive",
                        "in_progress",
                        "queued",
                        "pending",
                        "success",
                    ):
                        raise ValueError
                    item.update(state=state)
                else:
                    sha = record["sha"]
                    if not re.fullmatch("[a-f0-9]{40}", sha):
                        raise ValueError
                    if kind == "deployments":
                        if type(record["id"]) is not int or record["id"] <= 0:
                            raise ValueError
                        item.update(deployment_id=record["id"])
                    item.update(sha=sha)
                return dict(item, status="captured", at=at)
            if "next" not in response.links:
                return dict(
                    item,
                    status="empty",
                    detail="No matching activity before the cutoff.",
                )
        return dict(item, detail="Search incomplete after three pages.")
    except httpx.HTTPStatusError as exc:
        return dict(
            item,
            detail=f"GitHub returned HTTP {exc.response.status_code}. Check repository access.",
        )
    except (
        httpx.RequestError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
    ):
        return dict(item, detail="GitHub response unavailable or invalid.")
