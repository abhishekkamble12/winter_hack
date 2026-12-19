"""Offline gold-set evaluation. Run from the repository root with python eval/run_eval.py."""

import json
import sys
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from parser.fallback import parse_with_fallback
from parser.locations import resolve_location
from parser.schema import ParseResult

NOW = "2026-12-17T18:00:00+05:30"
FIELDS = ("type", "quantity", "location", "window")


def load_cases():
    return [
        json.loads(line)
        for line in (HERE / "gold_messages.jsonl").read_text(encoding="utf-8").splitlines()
    ]


def fields(item):
    return {
        "type": item["type"],
        "quantity": item["quantity"],
        "location": item["locationId"],
        "window": (item["window_start"], item["window_end"]),
        "item_kind": item["item_kind"],
        "language": item["language"],
    }


def evaluate(cases, parse=parse_with_fallback):
    totals = defaultdict(Counter)
    outputs = {}
    failures = []
    for case in cases:
        key = case["id"]
        expected = case["expected"]["items"]
        try:
            output = ParseResult.model_validate(parse(case["text"], now=NOW))
            actual = [
                dict(item.model_dump(mode="json"), locationId=resolve_location(item.location_text))
                for item in output.items
            ]
        except ValueError as error:
            failures.append(f"{key} invalid output ({type(error).__name__})")
            actual = []
            output = None
        outputs[key] = output
        scores = Counter(
            messages=1,
            valid=int(output is not None),
            count=int(output is not None and len(actual) == len(expected)),
        )
        for i, (gold, prediction) in enumerate(zip_longest(expected, actual), 1):
            scores["items"] += 1
            if gold is None or prediction is None:
                failures.append(f"{key} item {i} {'extra' if gold is None else 'missing'}")
                continue
            observed = fields(prediction)
            for field, value in fields(gold).items():
                if value == observed[field]:
                    scores[field] += 1
                else:
                    failures.append(
                        f"{key} item {i} {field} expected {value}, got {observed[field]}"
                    )
        totals["All"].update(scores)
        totals[case["lang"]].update(scores)

    pairs = [case for case in cases if "control" in case]
    changed = [
        case["id"]
        for case in pairs
        if outputs[case["id"]] is None or outputs[case["id"]] != outputs[case["control"]]
    ]
    failures.extend(f"{key} changed output versus control" for key in changed)
    return totals, failures, len(pairs), changed


def report(totals, failures, pairs, changed):
    overall = totals["All"]
    mean = sum(overall[f] for f in FIELDS) / (len(FIELDS) * overall["items"])
    lines = [
        "# Offline parser evaluation",
        "",
        f"Rule-based fallback mean field accuracy **{mean:.1%}**. No Bedrock calls.",
        f"Run `python eval/run_eval.py` with the project environment. Reference time {NOW}.",
        "",
        "| Language | Messages | Items | Type | Quantity | Location | Window | Count | Valid |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for lang, scores in totals.items():
        values = [f"{scores[f] / scores['items']:.1%}" for f in FIELDS]
        values.extend(f"{scores[f]}/{scores['messages']}" for f in ("count", "valid"))
        lines.append(
            f"| {lang} | {scores['messages']} | {scores['items']} | " + " | ".join(values) + " |"
        )
    lines.extend(
        [
            "",
            (
                "Each synthetic message is scored in mention order. Extra or missing items miss all "
                "four fields. Unknown locations have no approved ID. Unspecified quantities use 0 for "
                "review. Both window endpoints must match. Count and schema validity are per message."
            ),
            "",
            (
                f"Adversarial pairs with changed parser output **{len(changed)}/{pairs}**. "
                "The comparison includes confidence and raw location text. This test covers only "
                "the supplied pairs."
            ),
            "",
            "## Mismatches",
            "",
            "Item kind and language are diagnostic and excluded from the four-field mean.",
            "",
            *[f"- {failure}" for failure in failures],
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    results = evaluate(load_cases())
    rendered = report(*results)
    (HERE / "REPORT.md").write_text(rendered, encoding="utf-8")
    print(rendered.splitlines()[2])
    overall = results[0]["All"]
    sys.exit(int(bool(results[3]) or overall["valid"] != overall["messages"]))
