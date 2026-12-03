"""
Tests for ContinuityAnalysisService.

All external I/O is mocked:
  - google-genai Client  →  mock_genai fixture (conftest.py)
  - VectorizationService →  mock_vec_svc fixture (local, patches the class)
  - AsyncSession         →  AsyncMock configured per test
No network calls, no ChromaDB, no Postgres.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai import errors as genai_errors
from sqlalchemy.sql.dml import Update

from app.core.config import settings
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
from app.db.models.document_version import DocumentVersion
from app.schemas.report_payload import AnalysisReportPayload
from app.services.continuity_analysis_service import (
    MAX_DOC_CHARS,
    MAX_RULE_CHARS,
    MAX_RULES_IN_PROMPT,
    ContinuityAnalysisService,
    LLMParseError,
    ReportNotFoundError,
    VersionNotReadyError,
    is_transient_llm_error,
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
    mock_report: MagicMock | None,
    mock_version: MagicMock,
    execute_side_effects: list | None = None,
) -> AsyncMock:
    """Builds a configured AsyncSession mock for run_analysis tests."""
    db = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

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


def _failure_update_values(db: AsyncMock) -> dict:
    """Bound values of the Core UPDATE emitted by the failure path.

    The terminal state is deliberately NOT written through the ORM instance
    (it is expired after rollback), so it has to be read off the statement.
    """
    updates = [
        c.args[0] for c in db.execute.call_args_list if isinstance(c.args[0], Update)
    ]
    assert len(updates) == 1, "expected exactly one terminal-state UPDATE"
    return updates[0].compile().params


def _conflict(passage: str, **overrides) -> dict:
    conflict = {
        "severity": "CRITICAL",
        "conflict_type": "DIRECT_CONTRADICTION",
        "rule_key": "magic.source",
        "rule_text": "All magic derives from dead-god blood.",
        "offending_passage": passage,
        "offending_location": "Paragraph 1",
        "explanation": "Solar magic contradicts the sole-source rule.",
        "suggested_fix": "Use a crystallized shard instead.",
    }
    conflict.update(overrides)
    return conflict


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
# _parse_llm_response — schema validation, not key-presence
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# The ~25 lines of schema-generation code are worth exercising once for real:
# patching them would test nothing.


def test_parse_llm_response_valid_json_returns_dict(svc: ContinuityAnalysisService):
    result = svc._parse_llm_response(json.dumps(VALID_PAYLOAD))
    assert result["summary"] == "No conflicts detected."
    assert result["rules_evaluated"] == 3
    assert result["conflicts"] == []


def test_parse_llm_response_missing_key_raises(svc: ContinuityAnalysisService):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "conflicts"}
    with pytest.raises(LLMParseError, match="schema validation"):
        svc._parse_llm_response(json.dumps(payload))


def test_parse_llm_response_wrong_type_raises(svc: ContinuityAnalysisService):
    """The old required-keys check accepted this and persisted it to JSONB."""
    payload = {**VALID_PAYLOAD, "conflicts": "none"}
    with pytest.raises(LLMParseError, match="schema validation"):
        svc._parse_llm_response(json.dumps(payload))


@pytest.mark.parametrize(
    "field, bad_value",
    [("severity", "CATASTROPHIC"), ("conflict_type", "VIBES_OFF")],
)
def test_parse_llm_response_rejects_unknown_enum_values(
    svc: ContinuityAnalysisService, field: str, bad_value: str
):
    payload = {**VALID_PAYLOAD, "conflicts": [_conflict("x", **{field: bad_value})]}
    with pytest.raises(LLMParseError, match=field):
        svc._parse_llm_response(json.dumps(payload))


def test_parse_llm_response_markdown_fence_is_rejected_not_scraped(
    svc: ContinuityAnalysisService,
):
    """Under response_mime_type=application/json a fence cannot occur; if one
    ever does, it is a contract violation and must fail loudly."""
    with pytest.raises(LLMParseError):
        svc._parse_llm_response(f"```json\n{json.dumps(VALID_PAYLOAD)}\n```")


def test_parse_llm_response_truncated_json_raises(svc: ContinuityAnalysisService):
    """MAX_TOKENS truncation is the failure structured output does NOT remove."""
    with pytest.raises(LLMParseError):
        svc._parse_llm_response(json.dumps(VALID_PAYLOAD)[:40])


@pytest.mark.parametrize("empty", ["", None])
def test_parse_llm_response_empty_raises(svc: ContinuityAnalysisService, empty):
    with pytest.raises(LLMParseError, match="empty"):
        svc._parse_llm_response(empty)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _verify_passages — is the "verbatim" quote actually in the draft?
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

DRAFT = (
    "Chapter One.\n\nThe mage drew power from the living sun itself, "
    "and the tower’s stones — ancient, cold — began to glow."
)


def _verified(svc: ContinuityAnalysisService, passage: str, text: str = DRAFT) -> bool:
    payload = {**VALID_PAYLOAD, "conflicts": [_conflict(passage)]}
    return svc._verify_passages(payload, text)["conflicts"][0]["passage_verified"]


def test_verify_passages_exact_quote_is_verified(svc: ContinuityAnalysisService):
    assert _verified(svc, "The mage drew power from the living sun itself")


def test_verify_passages_fabricated_quote_is_flagged(svc: ContinuityAnalysisService):
    assert not _verified(svc, "The mage drew power from the burning moon")


def test_verify_passages_paraphrase_is_flagged(svc: ContinuityAnalysisService):
    """Deliberately not fuzzy: one changed word means it is not verbatim."""
    assert not _verified(svc, "The wizard drew power from the living sun itself")


@pytest.mark.parametrize(
    "passage",
    [
        "the MAGE drew   power\nfrom the living sun",            # case + whitespace
        "the tower's stones - ancient, cold - began to glow",   # straight ' and -
        '"The mage drew power from the living sun itself"',     # wrapping quotes
    ],
)
def test_verify_passages_tolerates_typography_only(
    svc: ContinuityAnalysisService, passage: str
):
    assert _verified(svc, passage)


@pytest.mark.parametrize("ellipsis", ["...", "…"])
def test_verify_passages_ellipsis_elides_in_order(
    svc: ContinuityAnalysisService, ellipsis: str
):
    assert _verified(svc, f"The mage drew power {ellipsis} began to glow")


def test_verify_passages_ellipsis_fragments_out_of_order_flagged(
    svc: ContinuityAnalysisService,
):
    assert not _verified(svc, "began to glow ... The mage drew power")


@pytest.mark.parametrize("passage", ["", "   ", "..."])
def test_verify_passages_empty_quote_is_flagged(
    svc: ContinuityAnalysisService, passage: str
):
    assert not _verified(svc, passage)


def test_verify_passages_flags_each_conflict_independently(
    svc: ContinuityAnalysisService,
):
    payload = {
        **VALID_PAYLOAD,
        "conflicts": [_conflict("the living sun itself"), _conflict("a made-up line")],
    }
    result = svc._verify_passages(payload, DRAFT)
    assert [c["passage_verified"] for c in result["conflicts"]] == [True, False]


def test_passage_verified_is_not_in_the_llm_response_schema():
    """If the model could fill it in, the model would be grading itself."""
    schema = json.dumps(AnalysisReportPayload.model_json_schema())
    assert "passage_verified" not in schema


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _build_analysis_prompt
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_build_analysis_prompt_returns_two_strings(svc: ContinuityAnalysisService):
    system, user = svc._build_analysis_prompt("document text", [], "FULL")
    assert isinstance(system, str) and len(system) > 200
    assert isinstance(user, str) and len(user) > 50


def test_system_prompt_does_not_restate_the_schema(svc: ContinuityAnalysisService):
    system, user = svc._build_analysis_prompt("doc", [], "FULL")
    assert "Output Format" not in system
    assert '"conflicts": [' not in system
    assert "Respond with ONLY the JSON" not in user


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


def test_invoke_llm_sends_prompts_to_configured_model(
    svc: ContinuityAnalysisService, mock_genai
):
    svc._invoke_llm("system text", "user content here")
    kwargs = mock_genai["generate_content"].call_args.kwargs
    assert kwargs["model"] == settings.GEMINI_LLM_MODEL
    assert kwargs["contents"] == "user content here"
    assert kwargs["config"].system_instruction == "system text"


def test_invoke_llm_constrains_output_to_the_report_schema(
    svc: ContinuityAnalysisService, mock_genai
):
    svc._invoke_llm("sys", "usr")
    config = mock_genai["generate_content"].call_args.kwargs["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_schema is AnalysisReportPayload
    assert config.temperature == 0.1
    assert config.automatic_function_calling.disable is True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# is_transient_llm_error — what the Celery task is allowed to retry
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.mark.parametrize(
    "exc, expected",
    [
        (genai_errors.ClientError(429, {"error": {"message": "quota"}}), True),
        (genai_errors.ServerError(503, {"error": {"message": "overloaded"}}), True),
        (genai_errors.ClientError(400, {"error": {"message": "bad request"}}), False),
        (LLMParseError("schema"), False),
        (VersionNotReadyError("no text"), False),
    ],
)
def test_is_transient_llm_error(exc: Exception, expected: bool):
    assert is_transient_llm_error(exc) is expected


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
    assert db.commit.await_count == 2   # RUNNING, then COMPLETE
    db.rollback.assert_not_called()


async def test_run_analysis_success_after_retry_clears_error_message(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """A transient failure writes error_message and sends the row back to PENDING;
    when the retry succeeds, COMPLETE must not keep the stale error."""
    report = _make_report()
    report.error_message = "429 RESOURCE_EXHAUSTED (previous attempt)"
    version = _make_version("Doc.")
    db = _make_db(report, version, execute_side_effects=[_make_execute_result([])])
    mock_vec_svc.query_similar_rules.return_value = []

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    assert report.status == "COMPLETE"
    assert report.error_message is None


async def test_run_analysis_commits_running_before_calling_llm(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """RUNNING must be durable (committed, not flushed) while the LLM is working,
    or the poller on a separate connection never observes it."""
    report = _make_report()
    version = _make_version("Doc.")
    db = _make_db(report, version)
    seen: list[tuple[str, int]] = []
    mock_genai["generate_content"].side_effect = lambda **_: (
        seen.append((report.status, db.commit.await_count)) or mock_genai["response"]
    )

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "SEMANTIC_ONLY", db)

    assert seen == [("RUNNING", 1)]


async def test_run_analysis_stores_passage_verification(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version("The mage drew power from the living sun itself.")
    mock_genai["response"].text = json.dumps(
        {
            **VALID_PAYLOAD,
            "conflicts": [
                _conflict("drew power from the living sun"),
                _conflict("the mage summoned a storm"),
            ],
        }
    )
    db = _make_db(report, version)

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "SEMANTIC_ONLY", db)

    assert report.status == "COMPLETE"
    assert [c["passage_verified"] for c in report.report_payload["conflicts"]] == [
        True,
        False,
    ]


async def test_run_analysis_quote_beyond_truncation_is_unverified(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """Checked against what the model was SHOWN: text past MAX_DOC_CHARS was
    never in the prompt, so a 'quote' from it cannot be genuine."""
    report = _make_report()
    version = _make_version("x " * MAX_DOC_CHARS + "hidden tail sentence")
    mock_genai["response"].text = json.dumps(
        {**VALID_PAYLOAD, "conflicts": [_conflict("hidden tail sentence")]}
    )
    db = _make_db(report, version)

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "SEMANTIC_ONLY", db)

    assert report.report_payload["conflicts"][0]["passage_verified"] is False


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

    user_prompt = mock_genai["generate_content"].call_args.kwargs["contents"]
    assert user_prompt.count("shared.rule") == 1   # deduplicated
    assert "priority.unique" in user_prompt


async def test_run_analysis_semantic_reload_filters_active_and_project(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """Vector hits are candidates, not authorization."""
    report = _make_report()
    version = _make_version("Doc.")
    rule = _make_rule()
    mock_vec_svc.query_similar_rules.return_value = [
        SimilarRuleResult(str(rule.id), "k", "MECHANIC", "t", 0.1)
    ]
    db = _make_db(report, version, execute_side_effects=[_make_execute_result([rule])])

    await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "RULES_ONLY", db)

    sql = str(db.execute.call_args_list[0].args[0])
    assert "continuity_rules.project_id" in sql
    assert "continuity_rules.is_active" in sql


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

    user_prompt = mock_genai["generate_content"].call_args.kwargs["contents"]
    assert f"The following {MAX_RULES_IN_PROMPT} rules" in user_prompt


# ── failure paths ─────────────────────────────────────────────────────────────


async def test_run_analysis_missing_report_raises_not_found(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """The broker separates enqueue from execution; the row can vanish in between."""
    db = _make_db(None, _make_version())

    with pytest.raises(ReportNotFoundError):
        await svc.run_analysis(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), 15, "FULL", db)

    db.commit.assert_not_called()


async def test_run_analysis_missing_extracted_text_marks_failed(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    version = _make_version(extracted_text=None)
    db = _make_db(report, version)

    with pytest.raises(VersionNotReadyError):
        await svc.run_analysis(report.id, uuid.uuid4(), version.id, 15, "FULL", db)

    db.rollback.assert_awaited_once()
    values = _failure_update_values(db)
    assert values["status"] == "FAILED"
    assert "no extracted text" in values["error_message"]


async def test_run_analysis_invalid_llm_output_marks_failed(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    mock_genai["response"].text = json.dumps({**VALID_PAYLOAD, "conflicts": "none"})
    db = _make_db(report, _make_version())

    with pytest.raises(LLMParseError):
        await svc.run_analysis(
            report.id, uuid.uuid4(), uuid.uuid4(), 15, "SEMANTIC_ONLY", db,
            retry_on_transient=True,   # a retry is available, but this isn't transient
        )

    assert _failure_update_values(db)["status"] == "FAILED"


async def test_run_analysis_transient_error_with_retry_returns_to_pending(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    """FAILED is terminal for the poller — it must not be written when a retry
    is about to run."""
    report = _make_report()
    mock_genai["generate_content"].side_effect = genai_errors.ClientError(
        429, {"error": {"message": "quota"}}
    )
    db = _make_db(report, _make_version())

    with pytest.raises(genai_errors.ClientError):
        await svc.run_analysis(
            report.id, uuid.uuid4(), uuid.uuid4(), 15, "SEMANTIC_ONLY", db,
            retry_on_transient=True,
        )

    assert _failure_update_values(db)["status"] == "PENDING"


async def test_run_analysis_transient_error_on_last_attempt_marks_failed(
    svc: ContinuityAnalysisService, mock_genai, mock_vec_svc
):
    report = _make_report()
    mock_genai["generate_content"].side_effect = genai_errors.ServerError(
        503, {"error": {"message": "overloaded"}}
    )
    db = _make_db(report, _make_version())

    with pytest.raises(genai_errors.ServerError):
        await svc.run_analysis(
            report.id, uuid.uuid4(), uuid.uuid4(), 15, "SEMANTIC_ONLY", db,
            retry_on_transient=False,
        )

    assert _failure_update_values(db)["status"] == "FAILED"
