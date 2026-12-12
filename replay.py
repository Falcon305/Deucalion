"""Replay frozen, allowlisted evidence. Labels stay in the scorer."""

import json
from pathlib import Path

from investigate import diagnose


def compare(include_model=False, split="dev"):
    bundles = json.loads(Path("cases.json").read_text())
    rows = []
    for case in bundles:
        if split != case["split"]:
            continue
        items = [item for item in case["sources"] if item["at"] <= case["cutoff"]]
        runs = {}
        for strategy in ["latest", "rules"] + (["model"] if include_model else []):
            prediction = diagnose(items, strategy)
            prediction.pop("evidence")
            prediction["correct"] = [
                prediction["service"],
                prediction["cause"],
            ] == case["label"]
            citations = prediction["support"] + prediction["contradiction"]
            prediction["supported"] = sum(i in case["valid"] for i in citations)
            prediction["cited"] = len(citations)
            runs[strategy] = prediction
        rows.append(dict(id=case["id"], label=case["label"], runs=runs, sources=items))
    return rows


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--split", choices=["dev", "release"], default="dev")
    args = parser.parse_args()
    print(json.dumps(compare(args.model, args.split), indent=2))
