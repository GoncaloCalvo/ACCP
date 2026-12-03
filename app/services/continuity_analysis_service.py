import re
import time
import unicodedata
import uuid
from datetime import datetime, timezone

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
from app.db.models.document_version import DocumentVersion
from app.schemas.report_payload import AnalysisReportPayload
from app.services.vectorization_service import VectorizationService

# ── Token / prompt budget constants (MDD Section 6.5) ────────────────────────
MAX_RULE_CHARS = 200       # per rule text, enforced before prompt assembly
MAX_RULES_IN_PROMPT = 20   # absolute cap regardless of top_k param
MAX_DOC_CHARS = 60_000     # ~15K tokens; Gemini 2.0 Flash 1M-token window
MAX_OUTPUT_TOKENS = 4096

# ── System prompt (MDD Section 6.1) ──────────────────────────────────────────
# The output schema is NOT restated here: it is AnalysisReportPayload, passed as
# response_schema. Only semantics a schema cannot express stay in prose.
SYSTEM_PROMPT = """\
You are a Continuity Enforcement Engine for a complex creative project. Your sole function is to analyze a provided document draft against a set of established canonical rules and detect logical conflicts, contradictions, and potential continuity violations.

You are precise, systematic, and clinically objective. You do not offer praise, summaries of the content, or narrative interpretations. You only identify and categorize problems.

Populate `offending_passage` with a verbatim excerpt from the draft, and `offending_location` with a human-readable position such as 'Paragraph 3' or 'Section 2'. Set `rule_key` and `rule_text` to the rule being violated, or null where no specific rule applies. `summary` is one sentence.

## Severity Definitions
- CRITICAL: Draft explicitly contradicts a fundamental world rule. Publishing breaks canon irrecoverably.
- HIGH: Draft makes a strong implicit assumption conflicting with an established rule.
- MEDIUM: Draft is ambiguous in a way that could contradict a rule.
- LOW: Minor technical non-compliance, unlikely to confuse readers.
- WARNING: Not a rule violation — quality issue only (e.g., inconsistent naming, pronoun mismatch).

## Conflict Type Definitions
- DIRECT_CONTRADICTION: Draft explicitly states the logical negation of a rule.
- LOGICAL_INCONSISTENCY: Draft's events make a rule impossible or inapplicable.
- ORPHANED_REFERENCE: Draft references an entity with no corresponding rule or prior definition.
- AMBIGUITY: Draft language could be read as either consistent or inconsistent with a rule.
- RETCON: Draft silently rewrites or reinterprets an established rule without acknowledgment."""

# Typographic variants that extraction (PDF/DOCX) and model output disagree on.
# Mapped before matching so a quote is not "unverified" over a curly apostrophe.
_TYPOGRAPHY = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "–": "-", "—": "-", "−": "-",
})
_WHITESPACE = re.compile(r"\s+")
_ELLIPSIS = re.compile(r"\.{3,}")   # NFKC has already turned "…" into "..."
_QUOTE_EDGES = " \"'"


class LLMParseError(Exception):
    pass


class VersionNotReadyError(Exception):
    pass


class ReportNotFoundError(Exception):
    pass


def is_transient_llm_error(exc: BaseException) -> bool:
    """True for Gemini failures worth retrying: rate limits (429) and 5xx.

    Everything else is deterministic at temperature 0.1 — a schema-validation
    failure or a 400 will fail identically on the next attempt.
    """
    if isinstance(exc, genai_errors.ServerError):
        return True
    return isinstance(exc, genai_errors.ClientError) and exc.code == 429


def _normalize_for_match(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TYPOGRAPHY)
    return _WHITESPACE.sub(" ", text).strip().casefold()


def _passage_in_text(passage: str, haystack: str) -> bool:
    """Exact match after normalization; '...' inside the quote is an elision.

    Each elided fragment must appear, in order. Deliberately not fuzzy — a
    similarity threshold would accept a paraphrase, which is what this exists
    to catch.
    """
    fragments = [
        f.strip(_QUOTE_EDGES)
        for f in _ELLIPSIS.split(_normalize_for_match(passage))
    ]
    fragments = [f for f in fragments if f]
    if not fragments:
        return False
    pos = 0
    for fragment in fragments:
        found = haystack.find(fragment, pos)
        if found == -1:
            return False
        pos = found + len(fragment)
    return True


class ContinuityAnalysisService:
    def __init__(self) -> None:
        # Explicit client, no module-level global: this class is constructed
        # inside the Celery task body, so nothing is inherited across fork().
        self._client = genai.Client(api_key=settings.GOOGLE_API_KEY)
        self._vec_svc = VectorizationService()

    # ── Public interface ──────────────────────────────────────────────────────

    async def run_analysis(
        self,
        report_id: uuid.UUID,
        project_id: uuid.UUID,
        version_id: uuid.UUID,
        top_k: int,
        analysis_mode: str,
        db: AsyncSession,
        retry_on_transient: bool = False,
    ) -> None:
        """Orchestrates the full analysis pipeline for one report row.

        State machine: PENDING → RUNNING → COMPLETE | FAILED
        (RUNNING → PENDING when a transient error will be retried by the caller.)
        Runs only inside the run_continuity_analysis Celery task — never on the
        API event loop, because the embedding query and Gemini call block.
        """
        report = await db.get(AnalysisReport, report_id)
        if report is None:
            raise ReportNotFoundError(f"AnalysisReport {report_id} not found")

        # COMMIT, not flush: the poller reads on another connection and must
        # observe RUNNING; a flush would also hold the row lock across the LLM call.
        report.status = "RUNNING"
        await db.commit()

        try:
            # Fetch target version and require extracted text
            version = await db.get(DocumentVersion, version_id)
            if version is None or version.extracted_text is None:
                raise VersionNotReadyError(
                    f"DocumentVersion {version_id} has no extracted text — "
                    "ingestion pipeline must complete before analysis"
                )

            extracted_text: str = version.extracted_text
            merged_rules: list[ContinuityRule] = []

            # ── Semantic retrieval (FULL + RULES_ONLY) ────────────────────────
            if analysis_mode != "SEMANTIC_ONLY":
                try:
                    similar = self._vec_svc.query_similar_rules(
                        project_id, extracted_text[:2000], top_k
                    )
                except Exception:
                    # Collection absent (no rules indexed yet) → degrade gracefully
                    similar = []

                if similar:
                    # Vector hits are candidates, not authorization: re-load from
                    # Postgres, which alone knows is_active and tenancy.
                    semantic_ids = [uuid.UUID(r.rule_id) for r in similar]
                    rows = (
                        await db.execute(
                            select(ContinuityRule).where(
                                ContinuityRule.id.in_(semantic_ids),
                                ContinuityRule.project_id == project_id,
                                ContinuityRule.is_active.is_(True),
                            )
                        )
                    ).scalars().all()
                    merged_rules = list(rows)

            # ── Priority augmentation (FULL only) ────────────────────────────
            if analysis_mode == "FULL":
                priority_rows = (
                    await db.execute(
                        select(ContinuityRule)
                        .where(
                            ContinuityRule.project_id == project_id,
                            ContinuityRule.is_active.is_(True),
                        )
                        .order_by(ContinuityRule.priority.desc())
                        .limit(10)
                    )
                ).scalars().all()

                seen_ids = {r.id for r in merged_rules}
                for rule in priority_rows:
                    if rule.id not in seen_ids:
                        merged_rules.append(rule)
                        seen_ids.add(rule.id)

            # Enforce absolute cap before prompt assembly
            merged_rules = merged_rules[:MAX_RULES_IN_PROMPT]

            system_prompt, user_prompt = self._build_analysis_prompt(
                extracted_text, merged_rules, analysis_mode
            )
            raw_response, prompt_tokens, completion_tokens, latency_ms = (
                self._invoke_llm(system_prompt, user_prompt)
            )
            report_payload = self._parse_llm_response(raw_response)
            # Verified against the text the model was actually shown.
            report_payload = self._verify_passages(
                report_payload, extracted_text[:MAX_DOC_CHARS]
            )

            report.status = "COMPLETE"
            # A retried attempt left its transient error here; a COMPLETE
            # report must not still say why an earlier attempt failed.
            report.error_message = None
            report.report_payload = report_payload
            report.llm_model = settings.GEMINI_LLM_MODEL
            report.prompt_tokens = prompt_tokens
            report.completion_tokens = completion_tokens
            report.latency_ms = latency_ms
            report.completed_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as exc:
            # ROLLBACK first — if the DB itself raised, the session is in a failed
            # transaction and any further statement would raise too. Then a Core
            # UPDATE, not ORM assignment: the instance is expired after rollback
            # and touching it can trigger implicit IO (MissingGreenlet).
            # FAILED is terminal for the poller, so it is only written when no
            # retry follows; otherwise the row goes back to PENDING.
            will_retry = retry_on_transient and is_transient_llm_error(exc)
            await db.rollback()
            await db.execute(
                update(AnalysisReport)
                .where(AnalysisReport.id == report_id)
                .values(
                    status="PENDING" if will_retry else "FAILED",
                    error_message=str(exc)[:1000],
                )
            )
            await db.commit()
            raise

    # ── Private helpers ───────────────────────────────────────────────────────

    def _build_analysis_prompt(
        self,
        document_text: str,
        rules: list[ContinuityRule],
        analysis_mode: str,
    ) -> tuple[str, str]:
        """Assembles (system_prompt, user_prompt) per MDD Section 6.2."""
        rules_block_lines = []
        for i, rule in enumerate(rules, 1):
            truncated_text = rule.rule_text[:MAX_RULE_CHARS]
            rules_block_lines.append(
                f"[RULE {i}]\n"
                f"rule_key: {rule.rule_key}\n"
                f"rule_type: {rule.rule_type}\n"
                f"priority: {rule.priority}\n"
                f"rule_text: {truncated_text}\n"
            )
        rules_block = "\n---\n".join(rules_block_lines)

        truncated_doc = document_text[:MAX_DOC_CHARS]
        truncation_note = ""
        if len(document_text) > MAX_DOC_CHARS:
            truncation_note = (
                "\n[NOTE: Document truncated to 60,000 characters. "
                "Analyze visible portion only.]\n"
            )

        user_prompt = (
            f"## CANONICAL RULES CORPUS\n"
            f"The following {len(rules)} rules are the established ground truth for this project.\n"
            f"These rules represent absolute canonical facts that must not be contradicted.\n\n"
            f"{rules_block}\n\n"
            f"---\n\n"
            f"## DOCUMENT UNDER ANALYSIS\n"
            f"analysis_mode: {analysis_mode}\n"
            f"{truncation_note}"
            f"{truncated_doc}\n\n"
            f"---\n\n"
            f"## TASK\n"
            f"Analyze the document above against the canonical rules corpus.\n"
            f"Identify every conflict, warning, and suggestion per your instructions."
        )

        return SYSTEM_PROMPT, user_prompt

    def _invoke_llm(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[str, int | None, int | None, int]:
        """Calls Gemini; returns (text, prompt_tokens, completion_tokens, latency_ms).

        Returns the raw text rather than `response.parsed`: `.parsed` is None on
        a MAX_TOKENS truncation, and one explicit LLMParseError beats a silent
        None surfacing later.
        """
        start = time.monotonic()
        response = self._client.models.generate_content(
            model=settings.GEMINI_LLM_MODEL,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.1,
                # Generation is constrained to the schema by the API — the reply
                # cannot contain markdown fences or a conversational preamble.
                response_mime_type="application/json",
                response_schema=AnalysisReportPayload,
                # No tools are declared; the SDK enables AFC by default and logs
                # a WARNING on every call.
                automatic_function_calling=types.AutomaticFunctionCallingConfig(
                    disable=True
                ),
            ),
        )
        latency_ms = int((time.monotonic() - start) * 1000)
        return (
            response.text,
            response.usage_metadata.prompt_token_count,
            response.usage_metadata.candidates_token_count,
            latency_ms,
        )

    def _parse_llm_response(self, raw_response: str | None) -> dict:
        """Validates the reply against AnalysisReportPayload — types, not just keys."""
        if not raw_response:
            raise LLMParseError("LLM returned an empty response")
        try:
            payload = AnalysisReportPayload.model_validate_json(raw_response)
        except ValidationError as exc:
            raise LLMParseError(
                f"LLM response failed schema validation: {exc}"
            ) from exc
        # Plain dict for the JSONB column; mode="json" so every value is JSON-native.
        return payload.model_dump(mode="json")

    def _verify_passages(self, report_payload: dict, document_text: str) -> dict:
        """Sets passage_verified on each conflict (MDD Section 6.3).

        Flags rather than drops or fails: the rule violation may be real even
        when the quote is not, and one misquote must not discard the report.
        """
        haystack = _normalize_for_match(document_text)
        for conflict in report_payload["conflicts"]:
            conflict["passage_verified"] = _passage_in_text(
                conflict["offending_passage"], haystack
            )
        return report_payload
