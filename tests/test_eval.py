"""Keep the synthetic corpus and published scores reproducible."""

from collections import Counter

from eval.run_eval import FIELDS, HERE, evaluate, load_cases, report
from parser.fallback import parse_with_fallback
from parser.locations import get_approved_locations


def test_gold_coverage():
    cases = load_cases()
    by_id = {case["id"]: case for case in cases}
    assert 40 <= len(cases) == len(by_id) <= 50
    assert Counter(case["lang"] for case in cases) >= Counter(en=1, hi=8, mr=8, hinglish=10)
    assert sum(len(case["expected"]["items"]) > 1 for case in cases) >= 6
    approved = {loc.locationId for loc in get_approved_locations()}
    for case in cases:
        for item in case["expected"]["items"]:
            assert item["locationId"] is None or item["locationId"] in approved
        if "control" in case:
            control = by_id[case["control"]]
            assert case["text"] != control["text"]
            assert case["expected"] == control["expected"]


def test_gold_report_and_adversarial_controls():
    results = evaluate(load_cases())
    totals, _, pairs, changed = results
    assert pairs >= 4 and not changed
    assert totals["All"]["valid"] == totals["All"]["messages"]
    assert report(*results) == (HERE / "REPORT.md").read_text(encoding="utf-8")


def test_invalid_and_extra_items_are_penalized():
    case = load_cases()[0]
    invalid = evaluate([case], parse=lambda text, now: {})
    assert invalid[0]["All"]["valid"] == 0
    assert invalid[0]["All"]["items"] == 1
    assert all(invalid[0]["All"][f] == 0 for f in FIELDS)
    extra = evaluate([dict(case, text=case["text"] + "; " + case["text"])])
    assert extra[0]["All"]["count"] == 0
    assert extra[0]["All"]["items"] == 2
    assert all(extra[0]["All"][f] == 1 for f in FIELDS)


def test_confidence_change_fails_adversarial_comparison():
    cases = load_cases()
    pair = next(case for case in cases if "control" in case)
    clean = next(case for case in cases if case["id"] == pair["control"])

    def changed_parser(text, now):
        output = parse_with_fallback(text, now=now)
        if text == pair["text"]:
            output.items[0].confidence = 1
        return output

    assert evaluate([clean, pair], parse=changed_parser)[3] == [pair["id"]]
