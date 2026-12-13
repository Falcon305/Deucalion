import httpx
import pytest

from investigate import diagnose, snapshot
from telemetry import capture, logs, metrics, trace

TRACE = "a" * 32


def client(data):
    return httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"data": data})
        )
    )


@pytest.mark.parametrize("variant", ["valid", "wrong-id", "early", "healthy", "other"])
def test_connected_trace(variant):
    span = dict(
        operationName="payment.authorize" if variant != "other" else "checkout",
        startTime=1000000 if variant == "early" else 3000000,
        tags=[
            dict(key="error.type", value="upstream_timeout"),
            dict(key="error", value=variant != "healthy"),
        ],
    )
    with client(
        [dict(traceID="b" * 32 if variant == "wrong-id" else TRACE, spans=[span])]
    ) as c:
        observation = capture("trace", "Payment", 5, lambda: trace(c, TRACE, 2, 5))
    evidence = snapshot(
        {"opened": 2},
        [dict(total=6, errors=2, trace=TRACE, observed=4)],
        connected=True,
    )
    assert [x["id"] for x in evidence] == ["metric"]
    if variant == "valid":
        assert observation["status"] == "captured"
        assert diagnose(evidence + [observation])["confidence"] == "Moderate"
    else:
        assert observation["status"] == "empty"
        assert diagnose(evidence)["cause"] == "inconclusive"


def test_scoped_logs_and_metrics():
    with client(
        {
            "result": [
                {
                    "values": [
                        [
                            3000000000,
                            f"incident={i} payment.authorize timeout trace={TRACE}",
                        ]
                        for i in (1, 10)
                    ]
                }
            ]
        }
    ) as c:
        assert logs(c, 1, 2, 4)["detail"].startswith("1 ")
    with client(
        {
            "result": [
                {
                    "metric": {"outcome": "ok"},
                    "values": [[1, "2"], [49, "NaN"], [90, "5"], [101, "7"]],
                }
            ]
        }
    ) as c:
        assert metrics(c, 100)["series"] == {"ok": [[90, 5]]}
    with client({}) as c:
        assert (
            capture("prometheus", "Metrics", 5, lambda: metrics(c, 5))["status"]
            == "unavailable"
        )
