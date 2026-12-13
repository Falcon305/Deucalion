"""Read-only passage retrieval. Never send these documents to a planner or executor."""

import ast
import hashlib
import json
import math
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ALIASES = {
    "payments": "payment",
    "authorize": "authorization",
    "authorise": "authorization",
    "timeouts": "timeout",
    "latency": "timeout",
    "timed": "timeout",
    "traces": "trace",
    "tracing": "trace",
    "span": "trace",
    "spans": "trace",
    "unavailable": "missing",
    "absent": "missing",
    "lost": "missing",
    "deploy": "deployment",
    "release": "deployment",
    "rollout": "deployment",
    "recover": "recovery",
    "recovered": "recovery",
    "healthy": "recovery",
    "health": "recovery",
    "windows": "window",
    "failed": "failure",
    "failures": "failure",
    "errors": "error",
}
STOP = set(
    "in of to is it on as or by at an if and are for from the this that when what how why with can was does not".split()
)


@dataclass(frozen=True)
class Passage:
    kind: str
    title: str
    location: str
    text: str

    @property
    def citation(self):
        return hashlib.sha256(
            json.dumps(asdict(self), sort_keys=True).encode()
        ).hexdigest()

    def export(self):
        return dict(**asdict(self), citation=self.citation)


def markdown(folder, scope, cutoff):
    if folder.is_symlink() or not folder.is_dir():
        return
    for path in sorted(folder.glob("*.md"))[:32]:
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if path.stat().st_mtime > cutoff:
                continue
            with path.open("rb") as file:
                raw = file.read(32769)
            if len(raw) > 32768:
                continue
            lines = raw.decode().splitlines()
        except (OSError, UnicodeError):
            continue
        title = path.stem
        start = None
        for n, line in enumerate(lines + [""], 1):
            if line.strip() and not line.startswith("#"):
                if start is None:
                    start = n
                continue
            if start is not None:
                quote = "\n".join(lines[start - 1 : n - 1])
                if len(quote) <= 1200:
                    yield Passage(
                        "runbook", title, f"{scope}/{path.name}:{start}-{n - 1}", quote
                    )
                start = None
            if line.startswith("#"):
                title = line.lstrip("# ").strip()[:100] or path.stem


@lru_cache(maxsize=8)
def snippet(filename, function, source):
    node = next(
        n
        for n in ast.parse(source).body
        if isinstance(n, ast.FunctionDef) and n.name == function
    )
    return Passage(
        "code",
        function + "()",
        f"{filename}:{node.lineno}-{node.end_lineno}",
        ast.get_source_segment(source, node),
    )


def documents(workspace, cutoff, reviewer=False):
    yield from markdown(ROOT / "runbooks", "runbooks", cutoff)
    if base := os.getenv("DEUCALION_RUNBOOKS"):
        folder = Path(base) / workspace
        if not folder.is_symlink():
            yield from markdown(folder, "workspace", cutoff)
            if reviewer:
                yield from markdown(folder / "reviewers", "reviewers", cutoff)
    for filename, function in (("sandbox.py", "checkout"), ("operations.py", "health")):
        path = ROOT / filename
        try:
            if not path.is_symlink() and path.stat().st_mtime <= cutoff:
                yield snippet(filename, function, path.read_text())
        except (OSError, UnicodeError, SyntaxError, StopIteration):
            continue


def tokens(text):
    return [
        w
        for w in re.findall(r"[^\W_]+", text.casefold())
        if len(w) > 1 and w not in STOP
    ]


def vector(words):
    return Counter(ALIASES.get(w, w) for w in words)


def cosine(a, b):
    numerator = sum(value * b[word] for word, value in a.items())
    return (
        numerator
        / math.sqrt(sum(x * x for x in a.values()) * sum(y * y for y in b.values()))
        if numerator
        else 0
    )


def rank(query, passages, limit=6):
    """Combine BM25 with cosine similarity on sparse, alias-normalized term vectors."""
    words = set(tokens(query))
    query_vector = vector(words)
    if not words:
        return []
    corpus = [(doc, tokens(doc.text)) for doc in passages]
    avg = sum(len(t) for _, t in corpus) / max(1, len(corpus)) or 1
    frequencies = Counter(w for _, terms in corpus for w in words.intersection(terms))
    matches = []
    for doc, terms in corpus:
        counts = Counter(terms)
        similarity = cosine(query_vector, vector(terms))
        if not similarity:
            continue
        bm25 = 0
        for w in sorted(words.intersection(counts)):
            idf = math.log((len(corpus) + 1) / (frequencies[w] + 0.5))
            bm25 += (
                idf
                * counts[w]
                * 2.2
                / (counts[w] + 1.2 * (0.25 + 0.75 * len(terms) / avg))
            )
        score = (
            bm25 / (bm25 + 3)
            + similarity
            + 0.25 * cosine(query_vector, vector(tokens(doc.title)))
        )
        matches.append((score, doc))
    matches.sort(key=lambda pair: (-pair[0], pair[1].location))
    return [doc for _, doc in matches[:limit]]


def resolve(citations, passages):
    """Reconstruct exact quotes only from the caller's currently authorized sources."""
    index = {doc.citation: doc for doc in passages}
    return [index[key].export() for key in citations if key in index]


def corpus(db, workspace, cutoff, reviewer=False):
    """Use the same scoped transaction for every historical passage."""
    yield from documents(workspace, cutoff, reviewer)
    rows = db.execute(
        """
        SELECT i.id, i.report->>'summary' AS summary
        FROM incident i JOIN run_event e ON e.incident=i.id
        WHERE i.workspace=%s AND i.started AND i.state='Verified'
          AND i.opened<%s AND e.stage='verify' AND e.status='Verified'
          AND e.at+coalesce(e.duration_ms,0)/1000 < %s
        ORDER BY e.at DESC,i.id DESC LIMIT 50
    """,
        (workspace, cutoff, cutoff),
    ).fetchall()
    for row in rows:
        if row["summary"]:
            yield Passage(
                "incident",
                f"Verified incident INC-{row['id']:04}",
                f"incident/{row['id']}/report/summary",
                row["summary"],
            )


def related(report, passages):
    """Keep references separate from diagnostic inputs and action selection."""
    if report["cause"] == "inconclusive":
        if any(e["id"] == "trace" for e in report["evidence"]):
            return []
        query = "missing trace unavailable"
        passages = (p for p in passages if p.kind == "runbook")
    else:
        query = report["summary"]
    found = rank(query, passages, limit=100)
    picks = []
    counts = Counter()
    for passage in found:
        if counts[passage.kind] < (2 if passage.kind == "runbook" else 1):
            picks.append(passage.citation)
            counts[passage.kind] += 1
    return picks
