# Missing trace evidence

When a trace is missing or unavailable, check the failing batch's trace ID and the incident time window. A successful retry of the investigation does not guarantee that the span was captured.

If the payment span is still unavailable, keep the diagnosis inconclusive. Logs and aggregate counters provide context, but neither establishes the failing operation.
