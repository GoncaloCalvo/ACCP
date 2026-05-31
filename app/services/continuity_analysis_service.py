import json
import re
import time
import uuid
from datetime import datetime, timezone

import google.generativeai as genai
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
from app.db.models.document_version import DocumentVersion
from app.services.vectorization_service import VectorizationService

# ── Token / prompt budget constants (MDD Section 6.5) ────────────────────────
MAX_RULE_CHARS = 200       # per rule text, enforced before prompt assembly
MAX_RULES_IN_PROMPT = 20   # absolute cap regardless of top_k param
MAX_DOC_CHARS = 60_000     # ~15K tokens; Gemini 2.0 Flash 1M-token window
MAX_OUTPUT_TOKENS = 4096

# ── System prompt (MDD Section 6.1) ──────────────────────────────────────────
SYSTEM_PROMPT = """\
You are a Continuity Enforcement Engine for a complex creative project. Your sole function is to analyze a provided document draft against a set of established canonical rules and detect logical conflicts, contradictions, and potential continuity violations.

You are precise, systematic, and clinically objective. You do not offer praise, summaries of the content, or narrative interpretations. You only identify and categorize problems.

## Output Format

You MUST respond with ONLY a single valid JSON object. Do not include markdown fences, preamble, or any text outside the JSON object.

The JSON object must conform exactly to this schema:

{
  "summary": "string — one-sentence summary of findings",
  "conflicts": [
    {
      "severity": "CRITICAL | HIGH | MEDIUM | LOW",
      "conflict_type": "DIRECT_CONTRADICTION | LOGICAL_INCONSISTENCY | ORPHANED_REFERENCE | AMBIGUITY | RETCON",
      "rule_key": "string or null",
      "rule_text": "string or null",
      "offending_passage": "string — verbatim excerpt from draft",
      "offending_location": "string — e.g. 'Paragraph 3' or 'Section 2'",
      "explanation": "string — precise technical explanation",
      "suggested_fix": "string — concrete actionable fix"
    }
  ],
  "warnings": [
    {
      "severity": "WARNING",
      "conflict_type": "string",
      "description": "string",
      "offending_location": "string or null"
    }
  ],
  "suggestions": [
    {
      "type": "ENRICHMENT | CLARIFICATION | NEW_RULE",
      "description": "string"
    }
  ],
  "rules_evaluated": integer,
  "analysis_mode": "string"
}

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


class LLMParseError(Exception):
    pass


class VersionNotReadyError(Exception):
    pass


class ContinuityAnalysisService:
    def __init__(self) -> None:
        genai.configure(api_key=settings.GOOGLE_API_KEY)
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
    ) -> None:
        """Orchestrates the full analysis pipeline for one report row.

        State machine: PENDING → RUNNING → COMPLETE | FAILED
        The AnalysisReport row must exist in the DB before this is called.
        """
        report = await db.get(AnalysisReport, report_id)
        report.status = "RUNNING"
        await db.flush()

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
                    semantic_ids = [uuid.UUID(r.rule_id) for r in similar]
                    rows = (
                        await db.execute(
                            select(ContinuityRule).where(
                                ContinuityRule.id.in_(semantic_ids)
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

            report.status = "COMPLETE"
            report.report_payload = report_payload
            report.llm_model = settings.GEMINI_LLM_MODEL
            report.prompt_tokens = prompt_tokens
            report.completion_tokens = completion_tokens
            report.latency_ms = latency_ms
            report.completed_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as exc:
            report.status = "FAILED"
            report.error_message = str(exc)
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
            f"Identify every conflict, warning, and suggestion per your instructions.\n"
            f"Respond with ONLY the JSON object. No other text."
        )

        return SYSTEM_PROMPT, user_prompt

    def _invoke_llm(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[str, int, int, int]:
        """Calls Gemini 2.0 Flash; returns (text, prompt_tokens, completion_tokens, latency_ms)."""
        start = time.monotonic()
        model = genai.GenerativeModel(
            model_name=settings.GEMINI_LLM_MODEL,
            system_instruction=system_prompt,
        )
        response = model.generate_content(
            user_prompt,
            generation_config=genai.GenerationConfig(
                max_output_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.1,
            ),
        )
        latency_ms = int((time.monotonic() - start) * 1000)
        return (
            response.text,
            response.usage_metadata.prompt_token_count,
            response.usage_metadata.candidates_token_count,
            latency_ms,
        )

    def _parse_llm_response(self, raw_response: str) -> dict:
        """Strips markdown fences, extracts JSON, validates required keys."""
        cleaned = re.sub(
            r"^```(?:json)?\s*", "", raw_response.strip(), flags=re.MULTILINE
        )
        cleaned = re.sub(r"\s*```$", "", cleaned.strip(), flags=re.MULTILINE)

        json_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not json_match:
            raise LLMParseError("No JSON object found in LLM response")

        try:
            payload = json.loads(json_match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMParseError(f"JSON parse failed: {exc}") from exc

        required_keys = {"summary", "conflicts", "warnings", "suggestions", "rules_evaluated"}
        missing = required_keys - payload.keys()
        if missing:
            raise LLMParseError(f"LLM response missing required keys: {missing}")

        return payload
