import { useEffect, useState } from "react";
import { Activity, CircleAlert, Coins, RotateCcw, Timer } from "lucide-react";

export type RunEvent = {
  id: number;
  at: number;
  duration_ms: number | null;
  stage: string;
  status: string;
  attempt: number;
  fields: Record<string, string | number | null | string[]>;
};
type Spend = {
  model: string;
  provider: string;
  calls: number;
  unpriced: number;
  failures: number;
  known_usd: number | null;
  mean_ms: number;
};
const labels: Record<string, string> = {
  intake: "Alert intake",
  samples: "Checkout samples",
  fixtures: "Scripted evidence",
  model: "Model call",
  diagnosis: "Diagnosis",
  approval: "Human review",
  execute: "Apply change",
  verify: "Recovery check",
  investigate: "Investigation",
  trace: "Payment trace",
  postgres: "Database activity",
  prometheus: "Prometheus",
  loki: "Loki logs",
  "github-commits": "GitHub commit",
  "github-deployments": "Deployment request",
  "github-statuses": "Deployment status",
};
const problem = (e: RunEvent) =>
  [
    "failed",
    "blocked",
    "unavailable",
    "expired",
    "Recovery unverified",
    "Inconclusive",
  ].includes(e.status);
const money = (cost: number | null) =>
  cost === null ? "Unknown" : "$" + Number(cost.toFixed(8));
const duration = (ms: number | null) =>
  ms === null
    ? "—"
    : ms >= 1000
      ? (ms / 1000).toFixed(2) + " s"
      : ms < 0.01
        ? "<0.01 ms"
        : Number(ms.toFixed(2)) + " ms";

function Costs({ refresh }: { refresh: number }) {
  const [groups, set] = useState<Spend[]>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/costs", { signal: controller.signal, cache: "no-store" })
      .then((res) => {
        if (!res.ok) throw Error();
        return res.json();
      })
      .then((rows) => {
        set(rows);
        fail(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      });
    return () => controller.abort();
  }, [refresh]);
  return (
    <section className="costs">
      <h3>
        <Coins />
        Model costs
      </h3>
      <p>
        Recorded calls across the latest 50 incidents, grouped by provider and
        model.
      </p>
      {failed ? (
        <small>Cost data unavailable</small>
      ) : !groups ? (
        <small>Loading costs…</small>
      ) : !groups.length ? (
        <small>
          No recorded model calls. Scripted investigations use local rules.
        </small>
      ) : (
        groups.map((g) => (
          <div key={g.provider + "/" + g.model}>
            <div className="row">
              <b>
                {g.provider} / {g.model}
              </b>
              <b>{money(g.known_usd)}</b>
            </div>
            <p>
              {g.calls} calls · {duration(g.mean_ms)} average · {g.failures}{" "}
              failed
            </p>
            {!!g.unpriced && (
              <small>
                {g.unpriced} calls have unknown cost and are excluded from the
                estimate.
              </small>
            )}
          </div>
        ))
      )}
    </section>
  );
}

export function RunInspector({
  events,
  state,
  opened,
  reason,
  onSimulate,
  busy,
}: {
  events: RunEvent[];
  state: string;
  opened: number;
  reason?: string;
  onSimulate: () => void;
  busy: boolean;
}) {
  const [choice, select] = useState<number>();
  const [issuesOnly, filter] = useState(false);
  const issues = events.filter(problem);
  const retries = events.filter((e) => e.status === "retry");
  const calls = events.filter((e) => e.stage === "model");
  const unpriced = calls.some((e) => e.fields.cost == null);
  const cost =
    unpriced || !events.length
      ? null
      : calls.reduce((n, e) => n + Number(e.fields.cost), 0);
  const shown = issuesOnly ? issues : events;
  const current =
    shown.find((e) => e.id === choice) ?? shown.find(problem) ?? shown.at(-1);
  const span = Math.max(
    1,
    ...events.map((e) => (e.at - opened) * 1000 + (e.duration_ms ?? 0)),
  );
  return (
    <div className="inspector">
      <div className="heading">
        <h1>Run inspector</h1>
        <b className={"badge " + (state === "Verified" ? "green" : "")}>
          {state}
        </b>
        <button disabled={busy} onClick={onSimulate}>
          <RotateCcw />
          Simulate trace outage
        </button>
      </div>
      <div className="runStats">
        <div>
          <small>Recorded span</small>
          <b>{events.length ? duration(span) : "—"}</b>
        </div>
        <div>
          <small>Retries</small>
          <b>{retries.length}</b>
        </div>
        <div>
          <small>Model calls</small>
          <b>{calls.length}</b>
        </div>
        <div>
          <small>Estimated cost</small>
          <b>{money(cost)}</b>
        </div>
      </div>
      <div className="columns">
        <section className="stages">
          <div className="row">
            <h3>
              <Activity />
              Run timeline
            </h3>
            <button
              aria-pressed={issuesOnly}
              onClick={() => {
                filter(!issuesOnly);
                select(undefined);
              }}
            >
              <CircleAlert />
              {issues.length} issues
            </button>
          </div>
          <p>
            Bars show when each step ran relative to alert intake. Select a step
            to inspect it.
          </p>
          {!shown.length && (
            <p>
              {issuesOnly
                ? "No issues recorded."
                : state === "Investigating"
                  ? "Waiting for activity…"
                  : "No events were saved for this run. Start a new simulation to record a timeline."}
            </p>
          )}
          {shown.map((e) => (
            <button
              key={e.id}
              className="stage"
              data-problem={problem(e)}
              aria-pressed={current?.id === e.id}
              onClick={() => select(e.id)}
            >
              <span>
                {labels[e.stage] ?? e.stage}
                <small>
                  {e.status} · attempt {e.attempt}
                </small>
              </span>
              <span className="track" aria-hidden>
                <span
                  style={{
                    left:
                      Math.min(
                        99,
                        Math.max(0, ((e.at - opened) * 100000) / span),
                      ) + "%",
                    width: ((e.duration_ms ?? 0) * 100) / span + "%",
                  }}
                />
              </span>
              <small>{duration(e.duration_ms)}</small>
            </button>
          ))}
        </section>
        <div>
          {current && (
            <section className="step">
              <h3>
                <Timer />
                Step details
              </h3>
              <h2>
                {labels[current.stage] ?? current.stage} · {current.status}
              </h2>
              <p>
                {new Date(current.at * 1000).toISOString().slice(11, 23)} UTC ·
                attempt {current.attempt}
              </p>
              {current.stage === "diagnosis" && <p>{reason}</p>}
              {current.status === "retry" && (
                <p>Temporal scheduled another attempt of this activity.</p>
              )}
              {current.status === "blocked" && (
                <p>
                  The sandbox executor stopped the change during its final
                  validation.
                </p>
              )}
              <dl>
                {Object.entries(current.fields)
                  .filter(([k, v]) => k !== "reason" || v)
                  .map(([k, v]) => (
                    <div key={k}>
                      <dt>{k.replaceAll("_", " ")}</dt>
                      <dd>
                        {v == null
                          ? "Unknown"
                          : k === "cost"
                            ? money(Number(v))
                            : Array.isArray(v)
                              ? v.join(", ")
                              : String(v)}
                      </dd>
                    </div>
                  ))}
              </dl>
            </section>
          )}
          <Costs refresh={events.at(-1)?.id ?? 0} />
        </div>
      </div>
    </div>
  );
}
