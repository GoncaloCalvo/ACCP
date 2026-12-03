"""The eval's ground truth and scorer, checked without calling the model.

If an annotated passage drifts out of its draft, or the scorer mislabels a
conflict, every eval number is wrong without anything failing loudly.
"""
import pytest

from evals.scoring import load_dataset, passages_overlap, score_case, summarize_run

DATASET = load_dataset()
RULE_KEYS = {r["rule_key"] for r in DATASET["rules"]}


@pytest.mark.parametrize("case", DATASET["cases"], ids=[c["id"] for c in DATASET["cases"]])
def test_annotations_quote_their_draft_verbatim(case: dict) -> None:
    for exp in case["expected"]:
        assert exp["rule_key"] in RULE_KEYS
        for passage in exp["passages"]:
            assert passage in case["text"], passage
    for trap in case["traps"]:
        assert trap["rule_key"] in RULE_KEYS
        assert trap["passage"] in case["text"], trap["passage"]


def test_clean_drafts_plant_nothing() -> None:
    for case in DATASET["cases"]:
        assert (case["kind"] == "clean") == (not case["expected"]), case["id"]


def test_overlap_accepts_the_same_sentence_quoted_differently() -> None:
    expected = "She drew the knife with her left hand"
    assert passages_overlap(expected, "she drew the knife with her left hand, cut the cord")
    assert passages_overlap(expected, "drew the knife with her left hand")
    assert passages_overlap(expected, "Maren drew the knife with her left hand")
    assert not passages_overlap(expected, "caught the falling pack with her right")
    assert not passages_overlap(expected, "hand")  # too short to mean anything


def _case(**overrides):
    base = {
        "id": "t",
        "kind": "multiple",
        "text": "",
        "expected": [
            {"rule_key": "CT-003", "passages": ["She drew the knife with her left hand"]},
            {"rule_key": "MC-007", "passages": ["the glass burned bright at noon"]},
        ],
        "traps": [{"rule_key": "MC-012", "passage": "The mule stepped onto the salt"}],
    }
    return {**base, **overrides}


def _conflict(rule_key, passage, verified=True):
    return {"rule_key": rule_key, "offending_passage": passage,
            "passage_verified": verified, "severity": "HIGH"}


def test_scorer_labels_each_kind_of_answer() -> None:
    score = score_case(_case(), [
        _conflict("CT-003", "She drew the knife with her left hand"),          # hit
        _conflict("ct-003 ", "drew the knife with her left hand", False),      # duplicate
        _conflict("FB-008", "the glass burned bright at noon"),               # wrong rule
        _conflict("MC-012", "The mule stepped onto the salt"),                # trap
        _conflict("WS-014", "a sentence nobody planted anything in"),         # unexpected
    ])
    assert [c["label"] for c in score.labelled] == [
        "hit", "duplicate", "wrong_rule", "trap", "unexpected"]
    assert score.hits == ["CT-003"]
    assert score.misses == ["MC-007"]
    assert score.rule_level_hits == 1
    assert score.verified == 4


def test_right_rule_wrong_passage_counts_only_at_rule_level() -> None:
    score = score_case(_case(), [_conflict("MC-007", "a different sentence entirely")])
    assert score.hits == []
    assert score.rule_level_hits == 1
    assert score.labelled[0]["label"] == "unexpected"


def test_run_summary_excludes_duplicates_from_precision() -> None:
    dataset = {"cases": [_case()], "rules": []}
    score = score_case(dataset["cases"][0], [
        _conflict("CT-003", "She drew the knife with her left hand"),
        _conflict("CT-003", "She drew the knife with her left hand"),
        _conflict("MC-012", "The mule stepped onto the salt"),
    ])
    summary = summarize_run([score], dataset)
    assert summary["recall"] == 0.5
    assert summary["precision"] == 0.5     # 1 hit, 1 trap; the duplicate is ignored
    assert summary["duplicates"] == 1
    assert summary["fp_trap"] == 1
