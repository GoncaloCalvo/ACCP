"""Score analysis reports against evals/dataset.json. Pure functions, stdlib only.

A conflict is a HIT when it cites the expected rule_key and quotes one of the
expected passages. Each other conflict is classified so the false positives
can be read, not just counted:

  duplicate   a second conflict for a violation already hit (not counted
              either way: splitting one violation into two notes is noise,
              not a wrong answer)
  wrong_rule  quotes a planted passage but cites another rule
  trap        quotes a passage that touches a rule without breaking it
  unexpected  anything else; listed in the results for a human to judge

Passage overlap is deliberately looser than the product's grounding check:
the question here is "did the model find the right sentence", not "did it
quote it exactly" (that is what passage_verified measures, reported apart).
"""
from __future__ import annotations

import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json

EVALS_DIR = Path(__file__).resolve().parent
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_FOLD = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                       "–": "-", "—": "-"})
_MIN_CONTAINED_CHARS = 15
_MIN_WORD_SHARE = 0.6


def load_dataset(path: Path | None = None) -> dict[str, Any]:
    path = path or EVALS_DIR / "dataset.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for case in data["cases"]:
        case["text"] = (EVALS_DIR / "cases" / f"{case['id']}.txt").read_text(encoding="utf-8")
    return data


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_FOLD).casefold()
    return re.sub(r"\s+", " ", text).strip(" \"'.,")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(_norm(text)))


def passages_overlap(expected: str, cited: str) -> bool:
    """True when `cited` points at the same sentence as `expected`."""
    e, c = _norm(expected), _norm(cited)
    if not e or not c:
        return False
    if e in c or (len(c) >= _MIN_CONTAINED_CHARS and c in e):
        return True
    ew = _words(expected)
    return bool(ew) and len(ew & _words(cited)) / len(ew) >= _MIN_WORD_SHARE


def _key(rule_key: str | None) -> str:
    return (rule_key or "").strip().upper()


@dataclass
class CaseScore:
    case_id: str
    expected: int
    hits: list[str] = field(default_factory=list)          # rule keys hit
    misses: list[str] = field(default_factory=list)        # rule keys missed
    rule_level_hits: int = 0      # expected rule cited anywhere in the case
    conflicts: int = 0
    verified: int = 0
    labelled: list[dict[str, Any]] = field(default_factory=list)

    def count(self, label: str) -> int:
        return sum(1 for c in self.labelled if c["label"] == label)


def score_case(case: dict[str, Any], conflicts: list[dict[str, Any]]) -> CaseScore:
    expected = case["expected"]
    matched = [False] * len(expected)
    score = CaseScore(case_id=case["id"], expected=len(expected), conflicts=len(conflicts))

    for conflict in conflicts:
        key = _key(conflict.get("rule_key"))
        passage = conflict.get("offending_passage", "")
        score.verified += bool(conflict.get("passage_verified"))
        label = "unexpected"
        for i, exp in enumerate(expected):
            if not any(passages_overlap(p, passage) for p in exp["passages"]):
                continue
            if _key(exp["rule_key"]) != key:
                label = "wrong_rule"
                continue
            label = "duplicate" if matched[i] else "hit"
            matched[i] = True
            break
        if label == "unexpected" and any(
            passages_overlap(t["passage"], passage) for t in case["traps"]
        ):
            label = "trap"
        score.labelled.append({
            "label": label,
            "rule_key": conflict.get("rule_key"),
            "severity": conflict.get("severity"),
            "offending_passage": passage,
            "passage_verified": conflict.get("passage_verified"),
        })

    cited = {_key(c.get("rule_key")) for c in conflicts}
    for exp, hit in zip(expected, matched):
        (score.hits if hit else score.misses).append(exp["rule_key"])
        score.rule_level_hits += _key(exp["rule_key"]) in cited
    return score


def summarize_run(scores: list[CaseScore], dataset: dict[str, Any]) -> dict[str, Any]:
    """Headline metrics over any list of scored analyses (one run, or all runs pooled).

    Only analyses that completed belong in `scores`: a FAILED analysis found
    nothing because it never answered, and scoring it as "no conflicts" would
    count every planted contradiction in it as a miss.
    """
    cases = {c["id"]: c for c in dataset["cases"]}
    expected = sum(s.expected for s in scores)
    hits = sum(len(s.hits) for s in scores)
    conflicts = sum(s.conflicts for s in scores)
    false_pos = sum(s.count(l) for s in scores for l in ("wrong_rule", "trap", "unexpected"))
    return {
        "analyses": len(scores),
        "recall": hits / expected if expected else None,
        "rule_level_recall": sum(s.rule_level_hits for s in scores) / expected if expected else None,
        "precision": hits / (hits + false_pos) if hits + false_pos else None,
        "hits": hits,
        "expected": expected,
        "false_positives": false_pos,
        "fp_wrong_rule": sum(s.count("wrong_rule") for s in scores),
        "fp_trap": sum(s.count("trap") for s in scores),
        "fp_unexpected": sum(s.count("unexpected") for s in scores),
        "duplicates": sum(s.count("duplicate") for s in scores),
        "traps_total": sum(len(cases[s.case_id]["traps"]) for s in scores),
        "clean_draft_conflicts": sum(
            s.conflicts for s in scores if cases[s.case_id]["kind"] == "clean"),
        "clean_drafts_scored": sum(1 for s in scores if cases[s.case_id]["kind"] == "clean"),
        "grounded": sum(s.verified for s in scores) / conflicts if conflicts else None,
        "conflicts": conflicts,
    }


def spread(values: list[float | None]) -> dict[str, float | None]:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"mean": None, "min": None, "max": None}
    return {"mean": statistics.fmean(vals), "min": min(vals), "max": max(vals)}
