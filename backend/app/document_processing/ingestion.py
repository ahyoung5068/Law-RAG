"""서버 시작·주기 점검 등록 처리. Chroma의 실제 레코드를 변경 판정에 사용한다."""

import asyncio
import hashlib
import logging
import math
from contextlib import contextmanager
from datetime import datetime, timezone

from ..core.config import Settings
from ..vectorstores.chroma import ChromaStore, chunk_metadata
from .chunking import chunk_documents
from .embedding import EmbeddingError, embed_texts
from .loader import load_source

logger = logging.getLogger(__name__)


@contextmanager
def registration_lock(path):
    """자동 해제되는 OS 파일 잠금으로 여러 프로세스의 동시 갱신을 막는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if __import__("os").name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


class IngestionService:
    def __init__(self, config: Settings, *, store=None, embedder=None):
        self.config = config
        self.store = store
        self.embedder = embedder
        self._lock = asyncio.Lock()
        self.status = {"status": "pending", "collection": None, "files": [], "error": None}

    async def sync(self) -> dict:
        async with self._lock:
            self.status = {**self.status, "status": "syncing", "error": None,
                           "last_attempt": datetime.now(timezone.utc).isoformat()}
            try:
                if self.config.vector_db_provider != "chroma":
                    raise ValueError("VECTOR_DB_PROVIDER는 chroma여야 합니다")
                if self.config.document_sync_interval_seconds < 1:
                    raise ValueError("동기화 간격은 1초 이상이어야 합니다")
                with registration_lock(self.config.vector_db_path / ".registration.lock"):
                    if self.store is None:
                        self.store = ChromaStore(self.config)
                    paths = [(self.config.case_source_path, "판례"), (self.config.law_source_path, "법령")]
                    if paths[0][0].name == paths[1][0].name:
                        raise ValueError("두 원자료 파일명은 달라야 합니다")
                    files = []
                    for path, kind in paths:
                        files.append(await self._sync_source(path, kind))
                    self.status = {**self.status, "status": "ready", "error": None,
                                   "collection": self.store.name, "files": files,
                                   "collection_count": self.store.collection.count(),
                                   "last_success": datetime.now(timezone.utc).isoformat()}
                    logger.info("Document registration ready: collection=%s files=%s",
                                self.store.name, [{k: row[k] for k in ("source", "chunks", "vectors", "embedded", "deleted")} for row in files])
            except Exception as error:
                # SDK 오류 본문/키/전체 스택을 HTTP나 로그에 전달하지 않는다.
                code = ("EMBEDDING_FAILED" if isinstance(error, EmbeddingError)
                        else "SOURCE_UNAVAILABLE" if isinstance(error, FileNotFoundError)
                        else "REGISTRATION_FAILED")
                self.status = {**self.status, "status": "error", "error": code}
                logger.warning("Document registration failed: %s (%s)", code, type(error).__name__)
            return self.status

    async def _sync_source(self, path, kind) -> dict:
        documents, info = load_source(path, kind)
        if not documents and path.stat().st_size and not info["skipped_records"]:
            raise ValueError("등록 가능한 본문이 없습니다. 기존 데이터는 보존합니다")
        chunks = chunk_documents(documents, max_tokens=self.config.chunk_max_tokens,
                                 overlap_tokens=self.config.chunk_overlap_tokens,
                                 model=self.config.embedding_model)
        current = self.store.records(path.name)
        existing = {record_id: (current["documents"][i], current["metadatas"][i])
                    for i, record_id in enumerate(current["ids"])}
        new, metadata_only = [], []
        for chunk in chunks:
            previous = existing.get(chunk.id)
            metadata = chunk_metadata(chunk, self.config.embedding_model)
            if (previous is None or previous[0] != chunk.text
                    or previous[1].get("index_version") != chunk.index_version
                    or previous[1].get("embedding_model") != self.config.embedding_model):
                new.append(chunk)
            elif previous[1] != metadata:
                metadata_only.append(chunk)
        # 필요한 모든 벡터가 준비되기 전에는 기존 레코드를 수정/삭제하지 않는다.
        vectors = []
        if new:
            vectors = (await self.embedder([c.text for c in new]) if self.embedder is not None
                       else await embed_texts([c.text for c in new], settings=self.config))
        if new and (len(vectors) != len(new) or not vectors or not vectors[0]
                    or any(len(v) != len(vectors[0]) or not all(math.isfinite(x) for x in v) for v in vectors)):
            raise EmbeddingError("임베딩 벡터 개수/차원/값 오류")
        if hashlib.sha256(path.read_bytes()).hexdigest() != info["source_hash"]:
            raise ValueError("등록 중 원자료가 변경됐습니다. 다음 점검 때 재시도합니다")
        if new:
            self.store.upsert(new, vectors)
        if metadata_only:
            self.store.update_metadata(metadata_only)
        desired = {c.id: c for c in chunks}
        stale = [record_id for record_id in existing if record_id not in desired]
        self.store.delete_ids(stale)
        readback = self.store.records(path.name)
        if set(readback["ids"]) != set(desired):
            raise RuntimeError("저장 레코드 개수/ID 검증 실패")
        for i, record_id in enumerate(readback["ids"]):
            expected = desired[record_id]
            if (readback["documents"][i] != expected.text
                    or readback["metadatas"][i] != chunk_metadata(expected, self.config.embedding_model)):
                raise RuntimeError("저장 본문/메타데이터 검증 실패")
        samples = self.store.samples(path.name)
        if any(sample["embedding_dimension"] < 1 for sample in samples):
            raise RuntimeError("저장 벡터 검증 실패")
        return {**info, "chunks": len(chunks), "vectors": len(readback["ids"]),
                "embedded": len(new), "metadata_updated": len(metadata_only), "deleted": len(stale),
                "action": "updated" if new or metadata_only or stale else "unchanged",
                "verified": True, "samples": samples}

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(max(1, self.config.document_sync_interval_seconds))
            await self.sync()
