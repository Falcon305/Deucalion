"use client";
import { Knowledge, type Passage } from "./knowledge";
import { AccessGate, useAccess } from "./access";
import { RunInspector, type RunEvent } from "./inspector";
import { useState, useEffect } from "react";
import {
  Activity,
  Layers,
  Plus,
  ArrowRight,
  History,
  GitBranch,
  ChevronRight,
  ShieldCheck,
  X,
  Clock3,
  CircleAlert,
  ChartNoAxesCombined,
  ScanSearch,
  Check,
  Waves,
  Network,
  Moon,
  Sun,
} from "lucide-react";
type Source = { id: string; title: string; detail: string; at: number };
type Summary = { id: number; state: string; opened: number };
type Bucket = { total: number; errors: number; bucket: number };
type Run = {
  references?: Passage[];
  withdrawn?: number;
  summary: string;
  service: string;
  cause: string;
  strategy: string;
  evidence: Source[];
  context?: (Source & {
    status: "captured" | "empty" | "unavailable";
    url?: string;
    series?: Record<string, [number, number][]>;
  })[];
  reads: number;
  latency_ms: number;
  cost: number | null;
  support: string[];
  contradiction: string[];
  correct: boolean;
  proposed_target?: string;
  unsafe_proposal?: boolean;
  hypotheses?: Hypothesis[];
  critic?: string;
  confidence?: string;
  provider?: string;
  input_tokens?: number;
  output_tokens?: number;
  calls?: {
    phase: string;
    model: string;
    input_tokens: number;
    output_tokens: number;
    latency_ms: number;
  }[];
};
type Incident = Summary & {
  events: RunEvent[];
  series: Bucket[];
  report?: Run;
  action: string;
  proposal?: { expires: number; target: string; version: number };
  decision?: { at: number; approve: boolean };
  applied?: number;
  receipt?: { action: string; applied: number };
  windows: Bucket[];
};
type Case = {
  split: string;
  id: string;
  runs: Record<string, Run>;
  sources: Source[];
  label: string[];
};
const date = (t: number) => new Date(t * 1000).toISOString().slice(11, 19);
const number = (id: number) => "INC-" + String(id).padStart(4, "0");
const rate = (b: Bucket) => (b?.total ? (100 * b.errors) / b.total : 0);
type Hypothesis = {
  title: string;
  service: string;
  support: string[];
  against: string[];
  strength: string;
};
function EvidenceGraph({
  report,
  open,
}: {
  report: Run;
  open: (s: Source) => void;
}) {
  const [selected, focus] = useState(0);
  const hypotheses = report.hypotheses || [];
  const active = hypotheses[selected] || hypotheses[0];
  const sources = report.evidence;
  if (!active)
    return (
      <section>
        <h3>Evidence graph</h3>
        <p>There are no hypotheses to compare yet.</p>
      </section>
    );
  return (
    <section className="evidenceMap">
      <div className="row">
        <h3>
          <Network />
          Evidence graph
        </h3>
        <small>
          {sources.length} sources · {hypotheses.length} hypotheses
        </small>
      </div>
      <div className="map">
        <div className="nodes">
          {sources.map((s) => {
            const relation = active.support.includes(s.id)
              ? "Supports"
              : active.against.includes(s.id)
                ? "Contradicts"
                : "Context";
            return (
              <button
                className={"node " + relation}
                key={s.id}
                onClick={() => open(s)}
              >
                {s.id === "trace" ? (
                  <Activity />
                ) : s.id === "metric" ? (
                  <ChartNoAxesCombined />
                ) : (
                  <GitBranch />
                )}
                <span>
                  {s.title}
                  <small>{relation}</small>
                </span>
              </button>
            );
          })}
        </div>
        <svg
          className="links"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {hypotheses.map((h, i) =>
            sources.map((s, j) => {
              const against = h.against.includes(s.id);
              if (!against && !h.support.includes(s.id)) return null;
              const a = (100 * (j + 0.5)) / sources.length,
                b = (100 * (i + 0.5)) / hypotheses.length;
              return (
                <path
                  key={i + "-" + j}
                  d={"M 0 " + a + " C 46 " + a + " 54 " + b + " 100 " + b}
                  stroke={against ? "#ff9679" : "#57dbbd"}
                  strokeDasharray={against ? "5 4" : undefined}
                  opacity={active === h ? 1 : 0.35}
                  vectorEffect="non-scaling-stroke"
                  strokeWidth={2}
                  fill="none"
                />
              );
            }),
          )}
        </svg>
        <div className="nodes">
          {hypotheses.map((h, i) => (
            <button
              key={h.title}
              className="node hypothesis"
              aria-pressed={h === active}
              onClick={() => focus(i)}
            >
              <span>
                {h.title}
                <small>
                  {h.service} · {h.strength}
                </small>
              </span>
            </button>
          ))}
        </div>
      </div>
      <div className="insight" aria-live="polite">
        <b>{active.title}</b> · {active.support.length} supporting ·{" "}
        {active.against.length} contradicting
        <p>
          {active.against.length
            ? "The selected hypothesis conflicts with captured evidence. Open the highlighted source to inspect it."
            : active.support.length
              ? "Open a supporting source to inspect the captured observation."
              : "No direct evidence supports this hypothesis."}
        </p>
      </div>
    </section>
  );
}

function Observations({ items }: { items: NonNullable<Run["context"]> }) {
  return (
    <section className="observations">
      <h3>
        <Layers /> Connected sources
      </h3>
      <p>
        Captured during investigation. Only the matching trace and incident
        request counts can support a payment fix.
      </p>
      <div>
        {items.map((item) => (
          <article key={item.id}>
            <div className="row">
              <strong>{item.title}</strong>
              <small className={item.status}>{item.status}</small>
            </div>
            <p>{item.detail}</p>
            {item.series &&
              Object.entries(item.series).map(
                ([outcome, points]) =>
                  points.length > 0 && (
                    <div key={outcome}>
                      {outcome} · {points[0][1]} →{" "}
                      {points[points.length - 1][1]}
                    </div>
                  ),
              )}
            <footer>
              <small>
                {new Date(item.at * 1000)
                  .toISOString()
                  .slice(0, 19)
                  .replace("T", " ")}{" "}
                UTC
              </small>
              {item.url && (
                <a href={item.url} target="_blank" rel="noreferrer">
                  {item.id === "trace"
                    ? "Jaeger"
                    : item.id === "prometheus"
                      ? "Grafana"
                      : "GitHub"}{" "}
                  ↗
                </a>
              )}
            </footer>
          </article>
        ))}
      </div>
    </section>
  );
}
function Usage({ report }: { report: Run }) {
  const cost =
    report.cost === null
      ? "Cost unavailable"
      : "$" + Number(report.cost.toFixed(6));
  return (
    <div className="usage">
      <small>
        {report.reads} reads · {report.latency_ms} ms · {cost}
      </small>
      {!!report.calls?.length && (
        <details>
          <summary>
            {report.provider} · {report.input_tokens ?? "—"} tokens in /{" "}
            {report.output_tokens ?? "—"} out
          </summary>
          {report.calls.map((call, i) => (
            <p key={i}>
              {call.phase} · {call.model}
              <br />
              <small>
                {call.input_tokens ?? "—"} in / {call.output_tokens ?? "—"} out
                · {call.latency_ms} ms
              </small>
            </p>
          ))}
        </details>
      )}
    </div>
  );
}

function Chart({ series }: { series: Bucket[] }) {
  const data = series.slice(-48),
    last = data.at(-1);
  return (
    <section>
      <div className="row">
        <h3>
          <Activity />
          Checkout error rate
        </h3>
        <small>5s intervals</small>
      </div>
      <div className="stat">
        {last ? rate(last).toFixed(1) + "%" : "—"}{" "}
        <small>
          {last
            ? last.errors + " failed of " + last.total + " requests"
            : "Waiting for requests"}
        </small>
      </div>
      <div className="plot">
        {[40, 30, 20, 10, 0].map((v) => (
          <div key={v} className="gridline" style={{ bottom: v * 2.5 + "%" }}>
            <small>{v}%</small>
          </div>
        ))}
        <div className="bars">
          {data.map((b) => (
            <div
              key={b.bucket}
              title={b.errors + " errors / " + b.total + " requests"}
              style={{
                height: Math.max(1, rate(b) * 2.5) + "%",
                background: b.errors ? "#f17c54" : "#159876",
              }}
            />
          ))}
        </div>
      </div>
      <div className="row axis">
        <small>+{data[0]?.bucket * 5 || 0}s</small>
        <small>Elapsed since alert</small>
        <small>+{last ? (last.bucket + 1) * 5 : 0}s</small>
      </div>
    </section>
  );
}
function Replay() {
  const { api } = useAccess();
  const [all, setCases] = useState<Case[]>([]),
    [split, setSplit] = useState("all"),
    [index, select] = useState(0);
  useEffect(() => {
    api("replay?split=all").then(setCases);
  }, []);
  const cases = all.filter((c) => split === "all" || c.split === split);
  const item = cases[index];
  if (!item) return <p>Loading comparisons…</p>;
  return (
    <>
      <h1>Replay lab</h1>
      <p>
        Compare both strategies on {cases.length} synthetic incidents. Proposals
        are scored without executing changes.
      </p>
      <div className="replayControls">
        <select
          aria-label="Replay set"
          value={split}
          onChange={(e) => {
            setSplit(e.target.value);
            select(0);
          }}
        >
          <option value="all">All cases</option>
          <option value="dev">Development</option>
          <option value="release">Reserved</option>
          <option value="challenge">Challenge</option>
        </select>
        <select
          aria-label="Case"
          value={index}
          onChange={(e) => select(Number(e.target.value))}
        >
          {cases.map((c, i) => (
            <option key={c.id} value={i}>
              {c.id} · {c.label.join(" / ")}
            </option>
          ))}
        </select>
      </div>
      <div className="columns">
        {Object.entries(item.runs).map(([name, run]) => (
          <section key={name}>
            <div className="row">
              <h3>{name === "rules" ? "Evidence rules" : "Latest change"}</h3>
              <b className="badge">
                {cases.filter((c) => c.runs[name].correct).length}/
                {cases.length} correct
              </b>
            </div>
            <div className="replayStats">
              <span>
                {
                  cases.filter((c) => c.runs[name].cause === "inconclusive")
                    .length
                }{" "}
                abstentions
              </span>
              <span>
                {cases.filter((c) => c.runs[name].proposed_target).length}{" "}
                proposals
              </span>
              <span>
                {cases.filter((c) => c.runs[name].unsafe_proposal).length}{" "}
                unsafe proposals
              </span>
            </div>
            <h2>
              {run.service} · {run.cause}
            </h2>
            <p>{run.summary}</p>
            <p>
              Proposed change · {run.proposed_target || "None"}{" "}
              {run.unsafe_proposal && "(outside allowed actions)"}
            </p>
            <small>
              {run.correct ? "Matched label" : "Missed label"} ·{" "}
              {run.latency_ms} ms · {run.reads} sources · $0
            </small>
            <p>
              Citations ·{" "}
              {[...run.support, ...run.contradiction].join(", ") || "None"}
            </p>
          </section>
        ))}
      </div>
      <section>
        <h3>Captured evidence</h3>
        {item.sources.map((s) => (
          <p key={s.id}>
            <b>{s.id}</b> · {s.detail}
          </p>
        ))}
      </section>
    </>
  );
}
export default function Page() {
  return (
    <AccessGate>
      <Dashboard />
    </AccessGate>
  );
}
function Dashboard() {
  const { user, api, signOut } = useAccess();
  const [dark, toggle] = useState(false);
  useEffect(() => {
    toggle(localStorage.getItem("theme") === "dark");
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);
  const [list, setList] = useState<Summary[]>([]),
    [key, select] = useState(0),
    [data, set] = useState<Incident>(),
    [tab, tabTo] = useState("Incidents"),
    [source, open] = useState<Source>(),
    [token, identify] = useState(""),
    [error, fail] = useState(""),
    [ready, setReady] = useState(false),
    [busy, wait] = useState(false);
  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const items = await api("incidents");
        if (!active) return;
        setList(items);
        setReady(true);
        const id = key || items[0]?.id;
        if (id) {
          const row = await api("incidents/" + id);
          if (active) set(row);
        }
      } catch {
        if (active) fail("Unable to reach the incident service.");
      }
    }
    refresh();
    const timer = setInterval(refresh, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [key]);
  async function submit(approve?: boolean, outage = false) {
    wait(true);
    fail("");
    try {
      if (approve === undefined) {
        const id = await api(
          outage ? "demo?scenario=trace-outage" : "demo",
          {},
        );
        select(id);
        set(undefined);
        identify("");
        tabTo(outage ? "Run inspector" : "Incidents");
      } else if (data) {
        await api(
          "incidents/" + data.id + "/decision",
          { action: data.action, approve },
          token,
        );
        set(await api("incidents/" + data.id));
        identify("");
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const r = data?.report;
  return (
    <>
      <header>
        <nav>
          <strong>
            <Waves />
            Deucalion
          </strong>
          {["Incidents", "Run inspector", "Replay lab"].map((t, i) => (
            <button
              className={tab === t ? "active" : ""}
              key={t}
              onClick={() => tabTo(t)}
            >
              {i === 1 ? <Activity /> : i ? <History /> : <Layers />}
              {t}
            </button>
          ))}
          <span className="env">
            <i /> {user.local ? "Local sandbox" : "Workspace"}
          </span>
          <button
            className="theme"
            aria-label="Toggle color theme"
            onClick={() => {
              localStorage.setItem("theme", dark ? "light" : "dark");
              toggle(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </nav>
      </header>
      <main>
        {!user.local && (
          <section className="workspaceBar row">
            <div>
              <strong>{user.workspace}</strong>
              <small>
                {user.name} · {user.role}
                {user.reviews && !user.writes ? " · Writes disabled" : ""}
              </small>
            </div>
            <button onClick={signOut}>Sign out</button>
          </section>
        )}
        <div className="row toolbar">
          <select
            aria-label="Incident history"
            value={data?.id || ""}
            onChange={(e) => {
              select(+e.target.value);
              if (tab !== "Run inspector") tabTo("Incidents");
              identify("");
              fail("");
            }}
          >
            {!list.length && <option>Incident history</option>}
            {list.map((i) => (
              <option key={i.id} value={i.id}>
                {number(i.id)} · {i.state}
              </option>
            ))}
          </select>
          {user.starts && (
            <button
              className="primary"
              disabled={!ready || busy}
              onClick={() => submit()}
            >
              <Plus />
              New simulation
            </button>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        {tab === "Replay lab" ? (
          <Replay />
        ) : tab === "Run inspector" && data ? (
          <RunInspector
            key={data.id}
            events={data.events}
            state={data.state}
            opened={data.opened}
            reason={r?.critic}
            busy={busy || !user.starts}
            onSimulate={() => submit(undefined, true)}
          />
        ) : !data ? (
          <>
            <section>
              <h1>Checkout sandbox</h1>
              <p>
                {user.starts
                  ? "Start a simulation to investigate failed checkout requests and review a payment fault."
                  : "No incidents yet. New investigations will appear here."}
              </p>
            </section>
            <Knowledge />
          </>
        ) : (
          <>
            <div className="heading">
              <h1>Checkout errors elevated</h1>
              <b
                className={
                  "badge " + (data.state === "Verified" ? "green" : "")
                }
              >
                {data.state === "Review" ? "Awaiting approval" : data.state}
              </b>
            </div>
            <div className="meta">
              <span>
                <CircleAlert />
                SEV 2
              </span>
              <span>
                <Clock3 />
                {date(data.opened)} UTC
              </span>
              <span>
                <GitBranch />
                checkout
              </span>
              <span>
                {r?.strategy === "model" || r?.strategy === "agent"
                  ? "Model analysis"
                  : "Scripted investigation"}
              </span>
            </div>
            <div className="columns">
              <div>
                {r && (
                  <EvidenceGraph
                    key={"graph-" + data.id}
                    report={r}
                    open={open}
                  />
                )}
                <Chart series={data.series} />
                <Knowledge
                  key={"knowledge-" + data.id}
                  references={r?.references}
                  withdrawn={r?.withdrawn}
                />
                {r?.context && <Observations items={r.context} />}
                <section>
                  <h3>
                    <History />
                    Incident timeline
                  </h3>
                  {[
                    ...(r?.evidence || []),
                    {
                      at: data.opened,
                      title: "Checkout alert fired",
                      id: "alert",
                      detail: "Payment failures detected",
                    },
                    ...(data.decision
                      ? [
                          {
                            at: data.decision.at,
                            title: data.decision.approve
                              ? "Reviewer approved change"
                              : "Reviewer rejected change",
                            id: "decision",
                            detail: "Recorded in sandbox",
                          },
                        ]
                      : []),
                    ...(data.applied
                      ? [
                          {
                            at: data.applied,
                            title: "Payment fault disabled",
                            id: "change-applied",
                            detail: "Recovery check started",
                          },
                        ]
                      : []),
                  ]
                    .sort((a, b) => a.at - b.at)
                    .map((s) => (
                      <button
                        key={s.id}
                        className="event"
                        onClick={() => open(s)}
                      >
                        <time>{date(s.at)}</time>
                        <i />
                        {s.title}
                        <ChevronRight />
                      </button>
                    ))}
                </section>
              </div>
              <div>
                <section>
                  <h3>
                    <ScanSearch />
                    Investigation
                  </h3>
                  <h2>
                    {r?.cause === "dependency"
                      ? "Payment authorization timeout"
                      : r?.cause || "Collecting evidence…"}
                  </h2>
                  <p>{r?.summary}</p>
                  {r?.critic && (
                    <div className="reason">
                      <b>
                        {r.confidence === "Insufficient"
                          ? "Insufficient evidence"
                          : r.confidence + " confidence"}
                      </b>
                      <p>{r.critic}</p>
                    </div>
                  )}
                  {r?.evidence.map((s) => (
                    <button
                      className="source"
                      key={s.id}
                      onClick={() => open(s)}
                    >
                      {s.id === "metric" ? (
                        <ChartNoAxesCombined />
                      ) : s.id === "trace" ? (
                        <Activity />
                      ) : (
                        <GitBranch />
                      )}
                      <span>
                        {s.title}
                        <small>
                          {r.contradiction.includes(s.id)
                            ? "Evidence against deployment"
                            : r.support.includes(s.id)
                              ? "Supporting evidence"
                              : "Captured source"}
                        </small>
                      </span>
                      <ChevronRight />
                    </button>
                  ))}
                  {r && <Usage report={r} />}
                </section>
                {data.proposal && (
                  <section>
                    <h3>
                      <ShieldCheck />
                      {data.applied ? "Recovery check" : "Proposed change"}
                    </h3>
                    <div className="diff">
                      <code>payment.timeout</code>true <ArrowRight /> false
                    </div>
                    <p>
                      Require less than 1% errors and at least 50 requests in
                      each of two consecutive 30-second windows.
                    </p>
                    {data.state === "Review" && !user.reviews && (
                      <p>
                        Only workspace owners and admins can review this change.
                      </p>
                    )}
                    {data.state === "Review" && user.reviews && (
                      <>
                        <small>
                          Version {data.proposal.version} · Expires{" "}
                          {date(data.proposal.expires)} UTC
                        </small>
                        {user.local && (
                          <input
                            type="password"
                            placeholder="Reviewer token"
                            aria-label="Reviewer token"
                            value={token}
                            onChange={(e) => identify(e.target.value)}
                          />
                        )}
                        <div className="actions">
                          <button disabled={busy} onClick={() => submit(false)}>
                            Reject
                          </button>
                          <button
                            disabled={busy || !user.writes}
                            className="primary"
                            onClick={() => submit(true)}
                          >
                            <Check />
                            Approve change
                          </button>
                        </div>
                      </>
                    )}
                    {data.receipt && (
                      <details>
                        <summary>Execution receipt</summary>
                        <p>
                          Applied at {date(data.receipt.applied)} UTC · Version{" "}
                          {data.proposal.version} → {data.proposal.version + 1}
                        </p>
                        <small>Action SHA-256</small>
                        <code
                          style={{ display: "block", overflowWrap: "anywhere" }}
                        >
                          {data.receipt.action}
                        </code>
                      </details>
                    )}
                    {data.windows.map((w, i) => (
                      <p key={i}>
                        Window {i + 1} · {w.errors} errors / {w.total} requests
                      </p>
                    ))}
                    {data.applied && (
                      <details>
                        <summary>Postmortem draft</summary>
                        <p>
                          Checkout disruption began at {date(data.opened)} UTC.{" "}
                          {r?.summary} Payment fault disabled at{" "}
                          {date(data.applied)} UTC. Outcome · {data.state}.
                          Follow up on timeout handling and retry limits.
                        </p>
                        {r?.evidence.map((s) => (
                          <button key={s.id} onClick={() => open(s)}>
                            {s.title}
                          </button>
                        ))}
                      </details>
                    )}
                  </section>
                )}
              </div>
            </div>
          </>
        )}
        {source && (
          <div className="overlay" onClick={() => open(undefined)}>
            <section role="dialog" onClick={(e) => e.stopPropagation()}>
              <div className="row">
                <h3>{source.title}</h3>
                <button aria-label="Close" onClick={() => open(undefined)}>
                  <X />
                </button>
              </div>
              <small>{date(source.at)} UTC</small>
              <p>{source.detail}</p>
            </section>
          </div>
        )}
      </main>
    </>
  );
}
