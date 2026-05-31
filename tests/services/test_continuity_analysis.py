"""
Tests for ContinuityAnalysisService.

All external I/O is mocked:
  - google.generativeai  →  mock_genai fixture (conftest.py)
  - VectorizationService →  mock_vec_svc fixture (local, patches the class)
  - AsyncSession         →  AsyncMock configured per test
No network calls, no ChromaDB, no Postgres.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
from app.db.models.document_version import DocumentVersion
from app.services.continuity_analysis_service import (
    MAX_DOC_CHARS,
    MAX_RULE_CHARS,
    MAX_RULES_IN_PROMPT,
    ContinuityAnalysisService,
    LLMParseError,
    VersionNotReadyError,
)
from app.services.vectorization_service import SimilarRuleResult


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# HELPERS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def _make_rule(
    rule_key: str = "test.rule",
    rule_type: str = "WORLD_STATE",
    priority: int = 50,
    rule_text: str = "Some canonical rule text.",
) -> MagicMock:
    rule = MagicMock(spec=ContinuityRule)
    rule.id = uuid.uuid4()
    rule.rule_key = rule_key
    rule.rule_type = rule_type
    rule.priority = priority
    rule.rule_text = rule_text
    rule.is_active = True
    return rule


def _make_report(report_id: uuid.UUID | None = None) -> MagicMock:
    report = MagicMock(spec=AnalysisReport)
    report.id = report_id or uuid.uuid4()
    report.status = "PENDING"
    return report


def _make_version(
    extracted_text: str | None = "This is the document content under analysis.",
    version_id: uuid.UUID | None = None,
) -> MagicMock:
    version = MagicMock(spec=DocumentVersion)
    version.id = version_id or uuid.uuid4()
    version.extracted_text = extracted_text
    return version


def _make_execute_result(rows: list) -> MagicMock:
    """Wraps a row list in a SQLAlchemy-shaped execute result mock."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _make_db(
    mock_report: MagicMock,
    mock_version: MagicMock,
    execute_side_effects: list | None = None,
) -> AsyncMock:
    """Builds a configured AsyncSession mock for run_analysis tests."""
    db = AsyncMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    async def _get(entity, ident):
        if entity is AnalysisReport:
            return mock_report
        if entity is DocumentVersion:
            return mock_version
        return None

    db.get = AsyncMock(side_effect=_get)
    if execute_side_effects is not None:
        db.execute = AsyncMock(side_effect=execute_side_effects)
    return db


VALID_PAYLOAD: dict = {
    "summary": "No conflicts detected.",
    "conflicts": [],
    "warnings": [],
    "suggestions": [],
    "rules_evaluated": 3,
    "analysis_mode": "FULL",
}


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# FIXTURES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.fixture
def mock_vec_svc():
    """Patches VectorizationService so its constructor never touches ChromaDB."""
    with patch(
        "app.services.continuity_analysis_service.VectorizationService"
    ) as MockClass:
        instance = MockClass.return_value
        instance.query_similar_rules.return_value = []
        yield instance


@pytest.fixture
def svc(mock_vec_svc, mock_genai) -> ContinuityAnalysisService:
    """ContinuityAnalysisService with all external I/O mocked."""
    return ContinuityAnalysisService()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _parse_llm_response
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_parse_llm_response_valid_json_returns_dict(svc: ContinuityAnalysisService):
    result = svc._parse_llm_response(json.dumps(VALID_PAYLOAD))
    assert result["summary"] == "No conflicts detected."
    assert result["rules_evaluated"] == 3
    assert result["conflicts"] == []


def test_parse_llm_response_strips_json_markdown_fence(svc: ContinuityAnalysisService):
    wrapped = f"```json\n{json.dumps(VALID_PAYLOAD)}\n```"
    result = svc._parse_llm_response(wrapped)
    assert result["summary"] == "No conflicts detected."


def test_parse_llm_response_strips_plain_markdown_fence(svc: ContinuityAnalysisService):
    wrapped = f"```\n{json.dumps(VALID_PAYLOAD)}\n```"
    result = svc._parse_llm_response(wrapped)
    assert result["rules_evaluated"] == 3


def test_parse_llm_response_missing_key_raises(svc: ContinuityAnalysisService):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "conflicts"}
    with pytest.raises(LLMParseError, match="missing required keys"):
        svc._parse_llm_response(json.dumps(payload))


def test_parse_llm_response_invalid_json_raises(svc: ContinuityAnalysisService):
    with pytest.raises(LLMParseError, match="JSON parse failed"):
        svc._parse_llm_response("{not: valid json at all}")


def test_parse_llm_response_no_json_object_raises(svc: ContinuityAnalysisService):
    with pytest.raises(LLMParseError, match="No JSON object found"):
        svc._parse_llm_response("plain text with no braces")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _build_analysis_prompt
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_build_analysis_prompt_returns_two_strings(svc: ContinuityAnalysisService):
    system, user = svc._build_analysis_prompt("document text", [], "FULL")
    assert isinstance(system, str) and len(system) > 200
    assert isinstance(user, str) and len(user) > 50


def test_build_analysis_prompt_rule_key_and_text_appear_in_user_prompt(
    svc: ContinuityAnalysisService,
):
    rule = _make_rule(rule_key="dragons.extinct", rule_text="All dragons are dead.")
    _, user = svc._build_analysis_prompt("some document", [rule], "FULL")
    assert "dragons.extinct" in user
    assert "All dragons are dead." in user


def test_build_analysis_prompt_long_doc_triggers_truncation_note(
    svc: ContinuityAnalysisService,
):
    long_doc = "x" * (MAX_DOC_CHARS + 500)
    _, user = svc._build_analysis_prompt(long_doc, [], "FULL")
    assert "truncated to 60,000 characters" in user


def test_build_analysis_prompt_short_doc_has_no_truncation_note(
    svc: ContinuityAnalysisService,
):
    _, user = svc._build_analysis_prompt("short document", [], "FULL")
    assert "truncated" not in user


def test_build_analysis_prompt_rule_text_capped_at_max_rule_chars(
    svc: ContinuityAnalysisService,
):
    rule = _make_rule(rule_text="A" * (MAX_RULE_CHARS + 100))
    _, user = svc._build_analysis_prompt("doc", [rule], "FULL")
    assert "A" * MAX_RULE_CHARS in user
    assert "A" * (MAX_RULE_CHARS + 1) not in user


def test_build_analysis_prompt_shows_correct_rule_count(svc: ContinuityAnalysisService):
    rules = [_make_rule(rule_key=f"rule.{i}") for i in range(4)]
    _, user = svc._build_analysis_prompt("doc", rules, "FULL")
    assert "The following 4 rules" in user


def test_build_analysis_prompt_analysis_mode_present_in_user_prompt(
    svc: ContinuityAnalysisService,
):
    _, user = svc._build_analysis_prompt("doc", [], "SEMANTIC_ONLY")
    assert "analysis_mode: SEMANTIC_ONLY" in user


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _invoke_llm
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_invoke_llm_returns_text_and_token_counts(
    svc: ContinuityAnalysisService, mock_genai
):
    text, prompt_tok, comp_tok, latency = svc._invoke_llm("sys", "usr")
    assert isinstance(text, str)
    assert prompt_tok == 120    # value from conftest mock_genai fixture
    assert comp_tok == 40
    assert isinstance(latency, int) and latency >= 0


def test_invoke_llm_calls_generate_content_with_user_prompt(
    svc: ContinuityAnalysisService, mock_genai
):
    svc._invoke_llm("system text", "user content here")
    call_args = mock_genai["model"].generate_content.call_args
    assert call_args.args[0] == "user content here"


def test_invoke_llm_response_text_matches_mock(
    svc: ContinuityAnalysisService, mock_genai
):
    text, _, _, _ = svc._invoke_llm("sys", "usr")
    assert "No conflicts detected" in text


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# run_analysis — orchestration flow
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


async def test_run_analysis_full_mode_marks_report_complete(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version("Document text for analysis.")
    rule_a = _make_rule(rule_key="rule.semantic")
    rule_b = _make_rule(rule_key="rule.priority", priority=90)

    mock_vec_svc.query_similar_rules.return_value = [
        SimilarRuleResult(
            rule_id=str(rule_a.id),
            rule_key="rule.semantic",
            rule_type="WORLD_STATE",
            rule_text="semantic rule text",
            distance=0.1,
        )
    ]

    db = _make_db(
        report,
        version,
        execute_side_effects=[
            _make_execute_result([rule_a]),   # semantic IDs → ContinuityRule rows
            _make_execute_result([rule_b]),   # priority rows
        ],
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    assert report.status == "COMPLETE"
    assert report.llm_model == settings.GEMINI_LLM_MODEL
    assert report.prompt_tokens == 120
    assert report.completion_tokens == 40
    assert report.report_payload is not None
    db.commit.assert_called_once()


async def test_run_analysis_full_mode_deduplicates_shared_rules(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """A rule returned by both semantic search and priority query appears only once in the prompt."""
    report = _make_report()
    version = _make_version("Doc text.")
    shared_rule = _make_rule(rule_key="shared.rule")
    unique_rule = _make_rule(rule_key="priority.unique", priority=95)

    mock_vec_svc.query_similar_rules.return_value = [
        SimilarRuleResult(
            rule_id=str(shared_rule.id),
            rule_key="shared.rule",
            rule_type="WORLD_STATE",
            rule_text="shared text",
            distance=0.05,
        )
    ]

    db = _make_db(
        report,
        version,
        execute_side_effects=[
            _make_execute_result([shared_rule]),
            _make_execute_result([shared_rule, unique_rule]),  # shared appears in both
        ],
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    user_prompt = mock_genai["model"].generate_content.call_args.args[0]
    assert user_prompt.count("shared.rule") == 1   # deduplicated
    assert "priority.unique" in user_prompt


async def test_run_analysis_semantic_only_skips_rule_retrieval(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version("Doc content.")
    db = _make_db(report, version)

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "SEMANTIC_ONLY", db)

    mock_vec_svc.query_similar_rules.assert_not_called()
    db.execute.assert_not_called()
    assert report.status == "COMPLETE"


async def test_run_analysis_rules_only_skips_priority_augmentation(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version("Doc content.")
    rule = _make_rule(rule_key="semantic.rule")

    mock_vec_svc.query_similar_rules.return_value = [
        SimilarRuleResult(
            rule_id=str(rule.id),
            rule_key="semantic.rule",
            rule_type="MECHANIC",
            rule_text="rule text",
            distance=0.2,
        )
    ]

    # RULES_ONLY: only one db.execute call (semantic IDs), no priority query
    db = _make_db(
        report,
        version,
        execute_side_effects=[_make_execute_result([rule])],
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "RULES_ONLY", db)

    assert db.execute.call_count == 1
    assert report.status == "COMPLETE"


async def test_run_analysis_missing_extracted_text_marks_failed(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version(extracted_text=None)
    db = _make_db(report, version)

    with pytest.raises(VersionNotReadyError):
        await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    assert report.status == "FAILED"
    assert report.error_message is not None
    db.commit.assert_called_once()


async def test_run_analysis_chromadb_error_degrades_gracefully(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """If ChromaDB raises (collection absent), analysis continues with empty rule set."""
    report = _make_report()
    version = _make_version("Doc content.")
    mock_vec_svc.query_similar_rules.side_effect = Exception("Collection does not exist")

    # FULL mode: semantic fails → empty; still runs priority query
    db = _make_db(
        report,
        version,
        execute_side_effects=[_make_execute_result([])],  # priority returns nothing
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    assert report.status == "COMPLETE"


async def test_run_analysis_caps_rules_at_max_rules_in_prompt(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """Merged rule set exceeding MAX_RULES_IN_PROMPT is silently capped before prompt build."""
    report = _make_report()
    version = _make_version("Doc.")
    overflow_rules = [_make_rule(rule_key=f"rule.{i}") for i in range(MAX_RULES_IN_PROMPT + 5)]

    mock_vec_svc.query_similar_rules.return_value = []

    db = _make_db(
        report,
        version,
        execute_side_effects=[
            _make_execute_result(overflow_rules),  # priority returns too many
        ],
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    user_prompt = mock_genai["model"].generate_content.call_args.args[0]
    assert f"The following {MAX_RULES_IN_PROMPT} rules" in user_prompt
