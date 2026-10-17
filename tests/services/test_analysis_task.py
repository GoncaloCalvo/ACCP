"""
Tests for the run_continuity_analysis Celery task's retry policy.

Runs the real task through Celery's eager `apply()` (no broker, no worker) with
only the async body `_analyze` mocked, so what is under test is the task's
decision: retry, swallow, or re-raise. In eager mode a retry re-executes
synchronously, which lets a test observe the whole attempt sequence.
"""
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from google.genai import errors as genai_errors

from app.services.continuity_analysis_service import LLMParseError, ReportNotFoundError
from app.tasks.celery_app import ANALYSIS_MAX_RETRIES, run_continuity_analysis

_KWARGS = {
    "report_id": str(uuid.uuid4()),
    "project_id": str(uuid.uuid4()),
    "version_id": str(uuid.uuid4()),
    "top_k": 15,
    "analysis_mode": "FULL",
}


def _rate_limited() -> genai_errors.ClientError:
    return genai_errors.ClientError(429, {"error": {"message": "quota"}})


@pytest.fixture
def mock_analyze():
    with patch("app.tasks.celery_app._analyze", new_callable=AsyncMock) as m:
        yield m


def _retry_flags(mock_analyze: AsyncMock) -> list[bool]:
    return [c.kwargs["retry_on_transient"] for c in mock_analyze.await_args_list]


def test_success_runs_once(mock_analyze):
    result = run_continuity_analysis.apply(kwargs=_KWARGS)

    assert result.successful()
    mock_analyze.assert_awaited_once()
    assert mock_analyze.await_args.args[0] == uuid.UUID(_KWARGS["report_id"])


def test_transient_error_retries_then_succeeds(mock_analyze):
    mock_analyze.side_effect = [_rate_limited(), None]

    result = run_continuity_analysis.apply(kwargs=_KWARGS)

    assert result.successful()
    assert mock_analyze.await_count == 2


def test_transient_error_exhausts_retries_then_fails(mock_analyze):
    mock_analyze.side_effect = _rate_limited()

    result = run_continuity_analysis.apply(kwargs=_KWARGS)

    assert result.failed()
    assert mock_analyze.await_count == ANALYSIS_MAX_RETRIES + 1
    # Only the final attempt may write FAILED; earlier ones return to PENDING.
    assert _retry_flags(mock_analyze) == [True] * ANALYSIS_MAX_RETRIES + [False]


def test_deterministic_error_is_not_retried(mock_analyze):
    mock_analyze.side_effect = LLMParseError("schema validation failed")

    result = run_continuity_analysis.apply(kwargs=_KWARGS)

    assert result.failed()
    assert isinstance(result.result, LLMParseError)
    mock_analyze.assert_awaited_once()


def test_missing_report_is_swallowed_not_retried(mock_analyze):
    mock_analyze.side_effect = ReportNotFoundError("gone")

    result = run_continuity_analysis.apply(kwargs=_KWARGS)

    assert result.successful()
    mock_analyze.assert_awaited_once()
