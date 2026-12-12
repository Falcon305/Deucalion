"""Validate claims against the sandbox's closed vocabulary of observations."""

import re

SIGNALS = {
    "upstream timeout": ("dependency", "Upstream timeout"),
    "regression in new build": ("deploy", "Deployment regression"),
    "invalid setting": ("configuration", "Invalid configuration"),
    "pool exhausted": ("database", "Connection pool exhaustion"),
    "request burst": ("traffic", "Traffic surge"),
}


def observed_errors(metric):
    sample = re.fullmatch(
        r"(\d+)/(\d+) requests failed \([\d.]+%\) in the captured window\.", metric
    )
    if sample:
        return 0 < int(sample[1]) <= int(sample[2])
    replay = re.fullmatch(r"[\w-]+ errors (\d+)% of requests", metric)
    return bool(replay and 0 < int(replay[1]) <= 100)


def review(report):
    sources = {item["id"]: item["detail"] for item in report["evidence"]}
    errors = observed_errors(sources.get("metric", ""))
    change = sources.get("change", "")
    both = (
        "old and new versions equally affected" in change
        or "Errors affect both checkout versions." in change
    )
    trace = sources.get("trace", "")
    service, _, event = trace.partition(" • ")
    if re.fullmatch(
        r"upstream timeout on payment.authorize • trace [a-zA-Z0-9]+", event
    ):
        event = "upstream timeout"
    cause, title = SIGNALS.get(event, ("unknown", "Unrecognized trace"))
    hypotheses = []
    if cause not in ("unknown", "deploy"):
        hypotheses.append(
            dict(
                title=title,
                service=service,
                support=["trace"] + (["metric"] if errors else []),
                against=[],
                strength="Strong" if errors and both else "Partial",
            )
        )
    if change:
        hypotheses.append(
            dict(
                title="Deployment regression",
                service=change.split()[0],
                support=["trace", "metric", "change"]
                if cause == "deploy" and errors
                else ["change"]
                if not both
                else [],
                against=["change"] if both else [],
                strength="Contradicted"
                if both
                else "Strong"
                if cause == "deploy" and errors
                else "Partial",
            )
        )
    if cause in ("unknown", "deploy") and "metric" in sources:
        hypotheses.append(
            dict(
                title="Upstream timeout",
                service="payment",
                support=[],
                against=["trace"] if cause == "deploy" else [],
                strength="Contradicted" if cause == "deploy" else "Unconfirmed",
            )
        )
    support = set(report["support"])
    against = set(report["contradiction"])
    valid_support = {"trace", "metric"}
    if (
        cause == "deploy"
        and change.startswith(service + " ")
        and "failures limited to new build" in change
    ):
        valid_support.add("change")
    valid = (
        errors
        and cause != "unknown"
        and cause == report["cause"]
        and service == report["service"]
        and {"trace", "metric"} <= support <= valid_support
        and against <= ({"change"} if both else set())
        and not (cause == "deploy" and both)
    )
    if valid:
        message = (
            "The trace identifies the failure and the request counts confirm impact."
        )
        if both:
            message += " Both versions failed, weakening the deployment hypothesis."
        report["summary"] = f"{title} in {service}."
    else:
        message = "A diagnosis needs matching service and failure evidence, a positive error count and consistent citations."
        report.update(
            service="unknown",
            cause="inconclusive",
            support=[],
            contradiction=[],
            summary="Evidence is insufficient to recommend a change.",
        )
    report.update(
        hypotheses=hypotheses,
        critic=message,
        confidence=("High" if both or cause == "deploy" else "Moderate")
        if valid
        else "Insufficient",
    )
    return report
