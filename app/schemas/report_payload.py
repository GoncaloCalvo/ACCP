"""Shape of `analysis_reports.report_payload` (MDD Section 6.3).

Defined once and used twice per LLM round trip: passed to Gemini as
`response_schema` to constrain generation, then used to validate the reply.
Field declaration order is load-bearing — the SDK emits `property_ordering`
from it, so `offending_passage` is generated before `explanation` and
`suggested_fix` (evidence before reasoning).

`passage_verified` is deliberately absent: it is computed server-side after
validation (`ContinuityAnalysisService._verify_passages`). A field in this
schema is a field the model fills in.
"""
from typing import Literal, Optional

from pydantic import BaseModel


class Conflict(BaseModel):
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    conflict_type: Literal[
        "DIRECT_CONTRADICTION",
        "LOGICAL_INCONSISTENCY",
        "ORPHANED_REFERENCE",
        "AMBIGUITY",
        "RETCON",
    ]
    rule_key: Optional[str] = None
    rule_text: Optional[str] = None
    offending_passage: str
    offending_location: str
    explanation: str
    suggested_fix: str


class AnalysisWarning(BaseModel):
    severity: Literal["WARNING"]
    conflict_type: str
    description: str
    offending_location: Optional[str] = None


class Suggestion(BaseModel):
    type: Literal["ENRICHMENT", "CLARIFICATION", "NEW_RULE"]
    description: str


class AnalysisReportPayload(BaseModel):
    summary: str
    conflicts: list[Conflict]
    warnings: list[AnalysisWarning]
    suggestions: list[Suggestion]
    rules_evaluated: int
    analysis_mode: str
