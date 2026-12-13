import json

import httpx
import pytest

from github_evidence import github_changes


def test_cutoff_and_redaction():
    def respond(request):
        assert request.url.host == "api.github.com"
        assert request.headers["authorization"] == "Bearer private"
        record = {
            "sha": "a" * 40,
            "payload": "sensitive",
            "commit": {
                "message": "sensitive",
                "committer": {"date": "2026-01-01T00:00:00Z"},
            },
        }
        if request.url.path.endswith("/commits"):
            assert "until" in request.url.params
            return httpx.Response(200, json=[record])
        assert request.url.params["environment"] == "production"
        return httpx.Response(
            200, json=[{**record, "created_at": "2027-01-01T00:00:00Z"}]
        )

    items = github_changes(
        "team/shop", 1790000000, "private", httpx.MockTransport(respond)
    )
    assert items[0]["url"] == "https://github.com/team/shop/commit/" + "a" * 40
    assert items[1]["status"] == "empty"
    assert "sensitive" not in json.dumps(items)


@pytest.mark.parametrize("status", [401, 403, 404, 429])
def test_github_error(status):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, text="private"))
    results = github_changes("team/shop", 1, transport=transport)
    assert all(r["status"] == "unavailable" for r in results)
    assert "private" not in json.dumps(results)
    if status == 429:
        assert "rate limit" in results[0]["detail"]


def test_repo_scope():
    with pytest.raises(ValueError):
        github_changes("team/../other", 1)


def test_paginated_history_and_status_cutoff(monkeypatch):
    monkeypatch.setenv("DEUCALION_ENVIRONMENT", "preview")

    def respond(request):
        assert request.url.host == "api.github.com"
        if request.url.path.endswith("commits"):
            return httpx.Response(200, json=[])
        if request.url.path.endswith("deployments"):
            assert request.url.params["environment"] == "preview"
            if request.url.params["page"] == "1":
                return httpx.Response(
                    200,
                    json=[{"created_at": "2027-01-01T00:00:00Z"}],
                    headers={"link": '<https://other.invalid>; rel="next"'},
                )
            return httpx.Response(
                200,
                json=[
                    {"id": 42, "sha": "c" * 40, "created_at": "2026-01-01T00:00:00Z"}
                ],
            )
        assert request.url.path == "/repos/team/shop/deployments/42/statuses"
        return httpx.Response(
            200,
            json=[
                {"state": "success", "created_at": "2027-01-01T00:00:00Z"},
                {
                    "state": "pending",
                    "created_at": "2026-01-02T00:00:00Z",
                    "description": "secret",
                },
            ],
        )

    _, deployment, status = github_changes(
        "team/shop", 1790000000, transport=httpx.MockTransport(respond)
    )
    assert deployment["sha"] == status["sha"]
    assert status["state"] == "pending" and "secret" not in json.dumps(status)


def test_bounded_history():
    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            200, json=[], headers={"link": '<https://other.invalid>; rel="next"'}
        )
    )
    result = github_changes("team/shop", 100, transport=transport)
    assert result[1]["status"] == "unavailable" and "incomplete" in result[1]["detail"]
