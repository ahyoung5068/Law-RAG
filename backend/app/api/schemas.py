"""Chat API의 입력 검증과 RAG/일반 AI 답변 계약."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..domain import Document, Evidence


class AnalysisRequest(BaseModel):
    story: str = Field(repr=False, strict=True)

    @field_validator("story")
    @classmethod
    def validate_story(cls, value):
        if not 1 <= sum(not char.isspace() for char in value) <= 1000:
            raise ValueError("공백 제외 1~1,000자로 입력하세요")
        return value


class Facts(BaseModel):
    """confirmed는 입력에서 확인한 서술이며 객관적 사실 입증을 뜻하지 않는다."""

    confirmed: list[str]
    unknown: list[str]
    issues: list[str]


class Comparison(BaseModel):
    input_fact: str
    case_fact: str
    relation: Literal["일치", "유사", "차이", "미확인"]
    evidence_ids: list[str]


class Verification(BaseModel):
    evidence_id: str
    status: Literal["확인", "실패", "미확인"]
    reason: str
    checked_at: str | None = None


class AnalysisResponse(BaseModel):
    answer: str = ""
    answer_mode: Literal["rag", "general"] = "rag"
    model: str = ""
    fallback_reason: str | None = None
    facts: Facts
    evidence: list[Evidence]
    comparisons: list[Comparison]
    limitations: list[str]
    status: Literal["성공", "부분", "근거부족"]
    cases: list[Document]
    verification: list[Verification]


class ErrorResponse(BaseModel):
    code: str
    message: str
    action: str
