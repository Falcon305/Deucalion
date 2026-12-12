"use client";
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
  AudioLines,
} from "lucide-react";
type Source = { id: string; title: string; detail: string; at: number };
type Summary = { id: number; state: string; opened: number };
type Bucket = { total: number; errors: number; bucket: number };
type Run = {
  summary: string;
  service: string;
  cause: string;
  strategy: string;
  evidence: Source[];
  reads: number;
  latency_ms: number;
  cost: number | null;
  support: string[];
  contradiction: string[];
  correct: boolean;
};
type Incident = Summary & {
  series: Bucket[];
  report?: Run;
  action: string;
  proposal?: { expires: number; target: string; version: number };
  decision?: { at: number; approve: boolean };
  applied?: number;
  windows: Bucket[];
};
type Case = {
  id: string;
  runs: Record<string, Run>;
  sources: Source[];
  label: string[];
};
const date = (t: number) => new Date(t * 1000).toISOString().slice(11, 19);
const number = (id: number) => "INC-" + String(id).padStart(4, "0");
const rate = (b: Bucket) => (b?.total ? (100 * b.errors) / b.total : 0);
async function api(path: string, body?: object, token = "") {
  const response = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: "Bearer " + token,
          },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (!response.ok)
    throw Error((await response.json()).detail || "Request failed");
  return response.json();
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
  const [cases, setCases] = useState<Case[]>([]),
    [index, select] = useState(0);
  useEffect(() => {
    api("replay").then(setCases);
  }, []);
  const item = cases[index];
  if (!item) return <p>Loading comparisons…</p>;
  return (
    <>
      <h1>Replay lab</h1>
      <p>
        Compare two strategies against the same frozen evidence. Development set
        · 15 scripted cases
      </p>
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
            <h2>
              {run.service} · {run.cause}
            </h2>
            <p>{run.summary}</p>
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
  async function submit(approve?: boolean) {
    wait(true);
    fail("");
    try {
      if (approve === undefined) {
        const id = await api("demo", {});
        select(id);
        set(undefined);
        tabTo("Incidents");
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
            <AudioLines />
            Deucalion
          </strong>
          {["Incidents", "Replay lab"].map((t, i) => (
            <button
              className={tab === t ? "active" : ""}
              key={t}
              onClick={() => tabTo(t)}
            >
              {i ? <History /> : <Layers />}
              {t}
            </button>
          ))}
          <span className="env">
            <i /> Local sandbox
          </span>
        </nav>
      </header>
      <main>
        <div className="row toolbar">
          <select
            aria-label="Incident history"
            value={data?.id || ""}
            onChange={(e) => {
              select(+e.target.value);
              tabTo("Incidents");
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
          <button
            className="primary"
            disabled={!ready || busy}
            onClick={() => submit()}
          >
            <Plus />
            New simulation
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        {tab === "Replay lab" ? (
          <Replay />
        ) : !data ? (
          <section>
            <h1>Checkout sandbox</h1>
            <p>
              Start a simulation to investigate failed checkout requests and
              review a payment fault.
            </p>
          </section>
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
                <Chart series={data.series} />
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
                  {r && (
                    <small>
                      {r.reads} reads · {r.latency_ms} ms ·{" "}
                      {r.cost === null ? "Cost unavailable" : "$" + r.cost}
                    </small>
                  )}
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
                    {data.state === "Review" && (
                      <>
                        <small>
                          Version {data.proposal.version} · Expires{" "}
                          {date(data.proposal.expires)} UTC
                        </small>
                        <input
                          type="password"
                          placeholder="Reviewer token"
                          aria-label="Reviewer token"
                          value={token}
                          onChange={(e) => identify(e.target.value)}
                        />
                        <div className="actions">
                          <button disabled={busy} onClick={() => submit(false)}>
                            Reject
                          </button>
                          <button
                            disabled={busy}
                            className="primary"
                            onClick={() => submit(true)}
                          >
                            <Check />
                            Approve change
                          </button>
                        </div>
                      </>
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
