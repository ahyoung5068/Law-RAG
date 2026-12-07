"""RAG 우선, 유효 관련 근거 0개일 때만 일반 AI로 분기하는 요청별 흐름."""
from dataclasses import replace
from datetime import datetime, timezone
import json
import re

from ..api.schemas import AnalysisRequest, AnalysisResponse, Verification
from ..core.config import Settings, get_settings
from ..document_processing.embedding import embed_texts
from ..domain import Document
from .context import build_context, budget_candidates
from .llm import ProviderError, extract_plan, select_evidence, generate_rag, generate_general
from .retriever import retrieve

NOTICE = "학습·시연용 참고 정보이며 법률 자문이나 판결 예측이 아닙니다."
GENERAL_NOTICE = "등록 DB에서 관련 근거를 확인하지 못해 AI의 일반 지식으로 작성했습니다. 판례·법령 원문 검증 결과가 아니며 최신성과 정확성을 별도로 확인해야 합니다."


def _space(text):
    return " ".join(text.split())


def validate_draft(draft, evidence, story):
    by_id = {e.id: e for e in evidence}
    for claim in draft.claims:
        if not claim.evidence_ids or any(key not in by_id for key in claim.evidence_ids):
            raise ProviderError("답변 근거 연결 검증 실패")
    for comparison in draft.comparisons:
        if not comparison.evidence_ids or any(key not in by_id or by_id[key].kind != "판례" for key in comparison.evidence_ids):
            raise ProviderError("비교 근거 연결 검증 실패")
        if _space(comparison.input_fact) not in _space(story) or not comparison.input_fact.strip():
            raise ProviderError("비교 입력 사실 보존 검증 실패")
        if comparison.relation == "미확인" and not comparison.case_fact.strip():
            continue
        if (not comparison.case_fact.strip() or not any(
                _space(comparison.case_fact) in _space(by_id[key].excerpt) for key in comparison.evidence_ids)):
            raise ProviderError("비교 원문 구절 보존 검증 실패")


def build_cases(evidence):
    groups = {}
    for item in evidence:
        if item.kind == "판례":
            groups.setdefault(item.document_id, []).append(item)
    cases = []
    for document_id, rows in groups.items():
        meta = rows[0].metadata
        raw_meta = json.loads(meta.get("record_metadata_json", "{}"))
        cases.append(Document(id=document_id, kind="판례",
                              body="\n\n".join(e.excerpt for e in rows),
                              source_url=rows[0].source_url,
                              version_or_date=str(raw_meta.get("decision_date", "")),
                              metadata={**raw_meta, "document_scope": "검색한 원문 발췌"}))
    return cases


async def analyze(story: str, *, store, config: Settings | None = None) -> AnalysisResponse:
    config = config or get_settings()
    AnalysisRequest(story=story)
    if not 1000 <= config.rag_context_max_tokens <= 24000 or config.rrf_k <= 0 or config.retrieval_top_k <= 0:
        from .retriever import RetrievalError
        raise RetrievalError("검색/Context 설정 오류")
    plan = await extract_plan(story, config)
    candidates = []
    if store.collection.count():
        vector = (await embed_texts([plan.search_query], settings=config))[0]
        for kind in ("판례", "법령"):
            candidates.extend(await retrieve(plan.search_query, kind=kind, top_k=config.retrieval_top_k,
                                             store=store, query_vector=vector, config=config))
    candidates.sort(key=lambda e: (e.rank, e.kind, e.id))
    # 모델에는 읽기 쉬운 근거 ID를 주되 실제 DB ID도 메타데이터에 보존한다.
    candidates = [replace(e, id=f"E{i}") for i, e in enumerate(candidates, 1)]
    candidates = budget_candidates(candidates, max_tokens=config.rag_context_max_tokens,
                                   model=config.embedding_model)
    selected = []
    if candidates:
        selection = await select_evidence(story, build_context(candidates), config)
        by_id = {e.id: e for e in candidates}
        groups = {}
        for item in selection.selected:
            original = by_id.get(item.evidence_id)
            if original is None or not item.quote.strip() or item.quote not in original.excerpt:
                raise ProviderError("선택한 근거가 실제 검색 원문과 일치하지 않습니다")
            if original.id in {e.id for e in selected}:
                continue
            key = original.document_id
            if original.kind == "판례":
                case_groups = {e.document_id for e in selected if e.kind == "판례"}
                if key not in case_groups and len(case_groups) >= min(3, config.max_cases):
                    continue
            elif sum(e.kind == "법령" for e in selected) >= 3:
                continue
            if groups.get(key, 0) >= 3:
                continue
            groups[key] = groups.get(key, 0) + 1
            selected.append(replace(original, excerpt=item.quote,
                                    metadata={**original.metadata, "relevance_reason": item.reason}))
    if not selected:
        general = await generate_general(story, plan.facts, config)
        if re.search(r"https?://|\d{2,4}(?:도|다|고단|노|고합)\d+|\[E\d+\]", general.answer):
            raise ProviderError("일반 답변에 검증되지 않은 출처 식별자가 포함됐습니다")
        return AnalysisResponse(answer=general.answer, answer_mode="general", model=config.chat_model,
                                fallback_reason="등록 자료에서 질문과 관련된 유효 근거를 확인하지 못했습니다.",
                                facts=plan.facts, evidence=[], cases=[], comparisons=[], verification=[],
                                limitations=[GENERAL_NOTICE, *general.limitations, NOTICE], status="근거부족")
    for attempt in range(2):
        draft = await generate_rag(story, plan.facts, build_context(selected), config, repair=attempt > 0)
        try:
            validate_draft(draft, selected, story)
            break
        except ProviderError:
            if attempt == 1:
                raise
    # 실제로 인용·비교에 사용한 자료만 최종 출처와 판례로 표시한다.
    used_ids = {key for claim in draft.claims for key in claim.evidence_ids}
    used_ids.update(key for comparison in draft.comparisons for key in comparison.evidence_ids)
    used = [e for e in selected if e.id in used_ids]
    return AnalysisResponse(
        answer="\n\n".join(f"{claim.text} [{', '.join(claim.evidence_ids)}]" for claim in draft.claims),
        answer_mode="rag", model=config.chat_model, facts=plan.facts, evidence=used,
        cases=build_cases(used), comparisons=draft.comparisons,
        verification=[Verification(evidence_id=e.id, status="확인",
                                   reason="이번 DB 검색 결과의 ID·원문 인용 일치를 확인했습니다. 공식 사이트의 현재 접속·법률적 판단은 검증하지 않았습니다.",
                                   checked_at=datetime.now(timezone.utc).isoformat()) for e in used],
        limitations=[*draft.limitations, NOTICE],
        status="부분" if draft.limitations or plan.facts.unknown else "성공")
