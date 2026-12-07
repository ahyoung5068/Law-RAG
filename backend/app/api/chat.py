"""RAG 분석 API. 저장소 오류와 근거 부재·일반 AI 답변을 구분한다."""

import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .schemas import AnalysisRequest, AnalysisResponse, ErrorResponse
from ..rag.service import analyze
from ..rag.llm import ProviderError
from ..rag.retriever import RetrievalError
from ..document_processing.embedding import EmbeddingError

router = APIRouter()


@router.post(
    "/analyses",
    response_model=AnalysisResponse,
    responses={code: {"model": ErrorResponse} for code in (502, 503, 504, 500)},
)
async def create_analysis(payload: AnalysisRequest, request: Request):
    service = getattr(request.app.state, "ingestion", None)
    if service is None or service.status["status"] != "ready" or service.store is None:
        return error_response(503, "INDEX_NOT_READY", "등록 자료가 준비되지 않았습니다.", "자료 등록 상태를 확인한 뒤 다시 요청하세요.")
    try:
        return await asyncio.wait_for(analyze(payload.story, store=service.store, config=service.config),
                                      timeout=service.config.analysis_timeout_seconds)
    except (ProviderError, EmbeddingError):
        return error_response(502, "AI_PROVIDER_FAILED", "AI 응답을 생성하거나 근거를 확인하지 못했습니다.", "모델·키·한도를 확인하거나 잠시 후 재시도하세요.")
    except RetrievalError:
        return error_response(503, "RETRIEVAL_FAILED", "등록된 자료를 정상적으로 검색하지 못했습니다.", "자료 등록·인덱스 설정을 확인하세요.")
    except TimeoutError:
        return error_response(504, "ANALYSIS_TIMEOUT", "분석 시간이 초과됐습니다.", "잠시 후 다시 요청하세요.")
    except Exception:
        return error_response(500, "INTERNAL_ERROR", "분석 중 오류가 발생했습니다.", "서버 상태를 확인하세요.")


def error_response(status, code, message, action):
    return JSONResponse(status_code=status, content=ErrorResponse(code=code, message=message, action=action).model_dump())
