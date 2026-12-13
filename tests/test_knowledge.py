import time
from dataclasses import replace

import pytest

from knowledge import Passage, documents, rank, resolve


@pytest.mark.parametrize(
    ("query", "location"),
    [
        ("payment authorization timeout", "runbooks/payment"),
        ("missing trace", "runbooks/tracing"),
        ("deployment regression", "runbooks/deploy"),
        ("checkout recovery windows", "runbooks/recovery"),
        ("payment.authorize upstream_timeout", "sandbox.py"),
        ("streak window", "operations.py"),
    ],
)
def test_retrieval(query, location):
    docs = list(documents("local", time.time()))
    results = rank(query, docs)
    assert any(p.location.startswith(location) for p in results[:2])
    assert resolve([results[0].citation], docs) == [results[0].export()]


def test_citation_and_vector():
    p = Passage("runbook", "A", "a.md:1-1", "Missing trace")
    assert rank("absent spans", [p]) == [p]
    assert not rank("unrelated", [p])
    assert not resolve([p.citation], [replace(p, text="An altered sentence")])
    assert not resolve([p.citation], [replace(p, location="b.md:1-1")])


def test_document_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("DEUCALION_RUNBOOKS", str(tmp_path))
    folder = tmp_path / "north"
    (folder / "reviewers").mkdir(parents=True)
    private = folder / "reviewers" / "policy.md"
    private.write_text("# Policy\n\nPrivate zebra")
    (folder / "shared.md").write_text("# Help\n\nCommon giraffe")
    (folder / "link.md").symlink_to(private)
    cutoff = time.time()
    docs = list(documents("north", cutoff, True))
    citation = rank("zebra", docs)[0].citation
    assert not resolve([citation], documents("north", cutoff))
    assert not resolve([citation], documents("south", cutoff, True))
    assert not resolve([citation], documents("north", cutoff - 60, True))
    assert rank("giraffe", documents("north", cutoff))
    private.unlink()
    assert not resolve([citation], documents("north", cutoff, True))
