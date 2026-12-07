"""등록 상태와 저장 샘플의 읽기 전용 확인. 사용자 질문 검색 API가 아니다."""

import asyncio

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/documents", tags=["document-registration"])


@router.get("/status")
async def registration_status(request: Request):
    service = request.app.state.ingestion
    status = service.status
    return JSONResponse(status_code=200 if status["status"] == "ready" else 503, content=status)


@router.get("/samples")
async def stored_samples(request: Request, limit: int = Query(3, ge=1, le=10)):
    service = request.app.state.ingestion
    if service.status["status"] != "ready" or service.store is None:
        return JSONResponse(status_code=503, content={"code": "REGISTRATION_NOT_READY"})
    try:
        samples = await asyncio.to_thread(service.store.samples, None, limit)
        return {"collection": service.store.name, "samples": samples}
    except Exception:
        return JSONResponse(status_code=500, content={"code": "STORAGE_READ_FAILED"})
