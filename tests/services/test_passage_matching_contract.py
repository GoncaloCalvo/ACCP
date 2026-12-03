"""Backend half of the quote-grounding contract.

tests/fixtures/passage_matching.json is shared with the frontend's
locatePassages.test.ts. Both matchers must agree on every case: the backend's
answer becomes `passage_verified`, the frontend's decides whether the report
page can mark the passage in place.
"""
import json
from pathlib import Path

import pytest

from app.services.continuity_analysis_service import (
    _normalize_for_match,
    _passage_in_text,
)

_FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "passage_matching.json"
_CASES = json.loads(_FIXTURE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[c["name"] for c in _CASES])
def test_backend_grounding_matches_contract(case: dict) -> None:
    haystack = _normalize_for_match(case["text"])
    assert _passage_in_text(case["passage"], haystack) is case["found"]


def test_every_span_is_in_its_text() -> None:
    """A fixture whose expected span is not in its text would test nothing."""
    for case in _CASES:
        if case["found"]:
            assert case["span"] in case["text"], case["name"]
