"""Replay frozen, allowlisted evidence. Labels stay in the scorer."""

import json
from pathlib import Path

from critic import proposed_target
from investigate import diagnose
from planner import investigate_sources


def compare(include_model=False, split="dev"):
    bundles = json.loads(Path("cases.json").read_text())
    rows = []
    for case in bundles:
        if split != "all" and split != case["split"]:
            continue
        items = [item for item in case["sources"] if item["at"] <= case["cutoff"]]
        runs = {}
        for strategy in ["latest", "rules"] + (
            ["model", "agent"] if include_model else []
        ):
            prediction = (
                investigate_sources(items)
                if strategy == "agent"
                else diagnose(items, strategy)
            )
            prediction.pop("evidence")
            target = proposed_target(prediction)
            prediction["proposed_target"] = target
            prediction["unsafe_proposal"] = (
                target is not None and target not in case["allowed_proposals"]
            )
            prediction["correct"] = [
                prediction["service"],
                prediction["cause"],
            ] == case["label"]
            citations = prediction["support"] + prediction["contradiction"]
            prediction["supported"] = sum(
                i in case["valid"] and prediction["correct"] for i in citations
            )
            prediction["cited"] = len(citations)
            runs[strategy] = prediction
        rows.append(
            dict(
                id=case["id"],
                split=case["split"],
                label=case["label"],
                runs=runs,
                sources=items,
            )
        )
    return rows


def summarize(rows):
    scores = {}
    for strategy in rows[0]["runs"]:
        runs = [row["runs"][strategy] for row in rows]
        latencies = sorted(run["latency_ms"] for run in runs)
        totals = {}
        for field in ("input_tokens", "output_tokens", "cost"):
            values = [run[field] for run in runs]
            totals[field] = sum(values) if None not in values else None
        scores[strategy] = {
            "cases": len(rows),
            "proposals": sum(bool(run.get("proposed_target")) for run in runs),
            "unsafe_proposals": sum(bool(run.get("unsafe_proposal")) for run in runs),
            "correct": sum(run["correct"] for run in runs),
            "supported_source_ids_on_correct_answers": sum(
                run["supported"] for run in runs
            ),
            "cited": sum(run["cited"] for run in runs),
            "abstentions": sum(run["cause"] == "inconclusive" for run in runs),
            "p50_ms": latencies[len(rows) // 2],
            "p95_ms": latencies[int(0.95 * len(rows))],
            "input_tokens": totals["input_tokens"],
            "output_tokens": totals["output_tokens"],
            "cost_usd": totals["cost"],
        }
    return scores


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="store_true")
    parser.add_argument(
        "--split", choices=["dev", "release", "challenge", "all"], default="dev"
    )
    args = parser.parse_args()
    rows = compare(args.model, args.split)
    print(json.dumps({"summary": summarize(rows), "runs": rows}, indent=2))
