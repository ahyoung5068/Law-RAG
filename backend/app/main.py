"""앱 시작 시 Markdown을 등록하고 파일 변경을 주기적으로 동기화한다."""

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api.chat import router
from .api.documents import router as documents_router
from .core.config import get_settings
from .document_processing.ingestion import IngestionService


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = IngestionService(get_settings())
    app.state.ingestion = service
    await service.sync()
    watcher = asyncio.create_task(service.watch())
    try:
        yield
    finally:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher


app = FastAPI(title="명예훼손 판례 RAG", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(documents_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path != "/analyses":
        return await request_validation_exception_handler(request, error)
    return JSONResponse(status_code=422, content={"detail": [
        {key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()]})

frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
app.mount("/ui", StaticFiles(directory=frontend_dir, html=True), name="chat-ui")
