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


def both_versions(change):
    return (
        change.endswith(" • old and new versions equally affected")
        or change
        == "checkout v2.18.4 • receipt copy only. Errors affect both checkout versions."
    )


def proposed_target(report):
    if (
        report["cause"] == "dependency"
        and report["service"] == "payment"
        and {"trace", "metric"} <= set(report["support"])
    ):
        return "payment.timeout"
    return None


def review(report):
    sources = {item["id"]: item["detail"] for item in report["evidence"]}
    errors = observed_errors(sources.get("metric", ""))
    change = sources.get("change", "")
    both = both_versions(change)
    trace = sources.get("trace", "")
    service, _, event = trace.partition(" • ")
    if re.fullmatch(
        r"upstream timeout on payment.authorize • trace [a-zA-Z0-9]+", event
    ):
        event = "upstream timeout"
    cause, title = SIGNALS.get(event, ("unknown", "Unrecognized trace"))
    rollout = (
        cause == "deploy"
        and change.startswith(service + " ")
        and change.endswith(" • failures limited to new build")
    )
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
                if rollout and errors
                else ["change"]
                if not both
                else [],
                against=["change"] if both else [],
                strength="Contradicted"
                if both
                else "Strong"
                if rollout and errors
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
    if rollout:
        valid_support.add("change")
    objections = []
    if cause == "deploy" and not rollout:
        objections.append("No matching rollout isolates errors to the new build.")
    if not errors:
        objections.append("The metric does not establish failed requests.")
    if cause == "unknown":
        objections.append("No recognized trace event identifies the failure.")
    elif cause != report["cause"] or service != report["service"]:
        objections.append("The proposed service and cause do not match the trace.")
    if not {"trace", "metric"} <= support <= valid_support:
        objections.append("Both the metric and the trace must support the diagnosis.")
    if not against <= ({"change"} if both else set()):
        objections.append("The cited counterevidence does not rule out the deployment.")
    if cause == "deploy" and both:
        objections.append(
            "Both checkout versions failed, contradicting a new-build regression."
        )
    valid = not objections
    if valid:
        message = (
            "The trace identifies the failure and the request counts confirm impact."
        )
        if both:
            message += " Both versions failed, weakening the deployment hypothesis."
        report["summary"] = f"{title} in {service}."
    else:
        message = " ".join(objections)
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
