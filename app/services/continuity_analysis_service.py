import uuid

from sqlalchemy.ext.asyncio import AsyncSession

# System prompt per MDD Section 6.1
SYSTEM_PROMPT = """\
You are a Continuity Enforcement Engine for a complex creative project. Your sole function is to analyze a provided document draft against a set of established canonical rules and detect logical conflicts, contradictions, and potential continuity violations.

You are precise, systematic, and clinically objective. You do not offer praise, summaries of the content, or narrative interpretations. You only identify and categorize problems.

## Output Format

You MUST respond with ONLY a single valid JSON object. Do not include markdown fences, preamble, or any text outside the JSON object.

The JSON object must conform exactly to this schema:

{
  "summary": "string — one-sentence summary of findings",
  "conflicts": [...],
  "warnings": [...],
  "suggestions": [...],
  "rules_evaluated": integer,
  "analysis_mode": "string"
}
"""


class LLMParseError(Exception):
    pass


class ContinuityAnalysisService:
    async def run_analysis(
        self,
        report_id: uuid.UUID,
        project_id: uuid.UUID,
        version_id: uuid.UUID,
        top_k: int,
        analysis_mode: str,
        db: AsyncSession,
    ) -> None:
        raise NotImplementedError

    def _build_analysis_prompt(
        self, document_text: str, rules: list, analysis_mode: str
    ) -> tuple[str, str]:
        raise NotImplementedError

    def _invoke_llm(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[str, int, int, int]:
        raise NotImplementedError

    def _parse_llm_response(self, raw_response: str) -> dict:
        raise NotImplementedError
