import { useState } from "react";
import { BookOpen, Code2, History, Search } from "lucide-react";
import { useAccess } from "./access";

export type Passage = {
  kind: "incident" | "runbook" | "code";
  title: string;
  location: string;
  text: string;
  citation: string;
};
const kinds = {
  incident: "Prior incident",
  runbook: "Runbook",
  code: "Source code",
};

function Source({ item }: { item: Passage }) {
  const { api } = useAccess();
  const [verification, status] = useState("");
  async function verify() {
    status("Checking…");
    try {
      const { matches } = await api("knowledge/verify", {
        citation: item.citation,
        text: item.text,
      });
      status(
        matches ? "Exact passage confirmed" : "Source changed or unavailable",
      );
    } catch {
      status("Could not verify this passage");
    }
  }
  const Icon =
    item.kind === "incident"
      ? History
      : item.kind === "code"
        ? Code2
        : BookOpen;
  return (
    <details className="passage">
      <summary>
        <span>
          <Icon />
          {kinds[item.kind]}
        </span>
        {item.title}
      </summary>
      {item.kind === "code" ? (
        <pre>
          <code>{item.text}</code>
        </pre>
      ) : (
        <blockquote>{item.text}</blockquote>
      )}
      <div className="locator">
        <b>{item.location}</b>
        <small>Passage SHA-256</small>
        <code>{item.citation}</code>
        <div className="row">
          <button disabled={verification === "Checking…"} onClick={verify}>
            Verify passage
          </button>
          <small role="status">{verification}</small>
        </div>
      </div>
    </details>
  );
}

export function Knowledge({
  references = [],
  withdrawn = 0,
}: {
  references?: Passage[];
  withdrawn?: number;
}) {
  const { api } = useAccess();
  const [result, setResult] = useState<{ query: string; hits: Passage[] }>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState(false);
  return (
    <section className="knowledge" aria-label="Knowledge">
      <h3>
        <BookOpen />
        Knowledge
      </h3>
      <p>
        Reference material only. These passages cannot authorize a change or
        establish the cause of an incident.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const query = String(form.get("query")).trim();
          if (!query) return;
          wait(true);
          fail(false);
          try {
            const hits = await api("knowledge", {
              query,
              kind: form.get("kind"),
            });
            setResult({ query, hits });
          } catch {
            fail(true);
            setResult(undefined);
          } finally {
            wait(false);
          }
        }}
      >
        <input
          type="search"
          aria-label="Search knowledge"
          required
          maxLength={160}
          name="query"
          placeholder="Search runbooks, incidents and code"
        />
        <select aria-label="Source type" name="kind">
          {[
            ["all", "All sources"],
            ["runbook", "Runbooks"],
            ["incident", "Prior incidents"],
            ["code", "Source code"],
          ].map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <button className="primary" disabled={busy}>
          <Search />
          {busy ? "Searching…" : "Search"}
        </button>
      </form>
      {error && <p role="alert">Search unavailable. Try again later.</p>}
      {result ? (
        <div className="row">
          <small>
            {result.hits.length} results for “{result.query}” · current sources
          </small>
          <button onClick={() => setResult(undefined)}>Clear results</button>
        </div>
      ) : (
        <>
          {references.length > 0 && (
            <small>Related passages at alert time</small>
          )}
          {withdrawn > 0 && (
            <p>
              {withdrawn} previously cited{" "}
              {withdrawn === 1 ? "passage is" : "passages are"} no longer
              available in the original form.
            </p>
          )}
        </>
      )}
      {(result?.hits ?? references).map((item) => (
        <Source key={item.citation} item={item} />
      ))}
    </section>
  );
}
