"""Config: 루트 .env/환경변수와 자료·프롬프트·인덱스 경로를 읽는다."""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = field(repr=False)
    chat_model: str
    embedding_model: str
    case_source_path: Path
    law_source_path: Path
    rag_prompt_path: Path
    vector_db_path: Path
    vector_db_provider: str
    max_story_chars: int
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    retrieval_top_k: int
    rrf_k: int
    max_cases: int
    chroma_collection: str = "defamation_documents"
    embedding_batch_size: int = 64
    document_sync_interval_seconds: float = 30.0
    rag_context_max_tokens: int = 12000
    analysis_timeout_seconds: float = 150.0


def _project_path(name: str, default: str) -> Path:
    return (PROJECT_ROOT / os.getenv(name, default)).resolve()


@lru_cache
def get_settings() -> Settings:
    """설정값을 출력하지 않고 읽는다. 외부 API는 호출하지 않는다."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        chat_model=os.getenv("CHAT_MODEL", "gpt-6-luna"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        case_source_path=_project_path("CASE_SOURCE_PATH", "docs/판례_RAG.md"),
        law_source_path=_project_path("LAW_SOURCE_PATH", "docs/법령_RAG_형법_정보통신망법.md"),
        rag_prompt_path=_project_path("RAG_PROMPT_PATH", "prompts/rag/system.txt"),
        vector_db_path=_project_path("VECTOR_DB_PATH", "data/indexes"),
        vector_db_provider=os.getenv("VECTOR_DB_PROVIDER", "chroma"),
        max_story_chars=int(os.getenv("MAX_STORY_CHARS", "1000")),
        chunk_max_tokens=int(os.getenv("CHUNK_MAX_TOKENS", "800")),
        chunk_overlap_tokens=int(os.getenv("CHUNK_OVERLAP_TOKENS", "100")),
        retrieval_top_k=int(os.getenv("RETRIEVAL_TOP_K", "10")),
        rrf_k=int(os.getenv("RRF_K", "60")),
        max_cases=int(os.getenv("MAX_CASES", "3")),
        chroma_collection=os.getenv("CHROMA_COLLECTION", "defamation_documents"),
        embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "64")),
        document_sync_interval_seconds=float(os.getenv("DOCUMENT_SYNC_INTERVAL_SECONDS", "30")),
        rag_context_max_tokens=int(os.getenv("RAG_CONTEXT_MAX_TOKENS", "12000")),
        analysis_timeout_seconds=float(os.getenv("ANALYSIS_TIMEOUT_SECONDS", "150")),
    )
