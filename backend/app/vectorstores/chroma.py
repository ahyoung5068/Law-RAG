"""명시적으로 계산한 OpenAI 벡터만 저장하는 영속 Chroma 어댑터."""

import json
from collections.abc import Sequence

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..core.config import Settings
from ..document_processing.loader import digest
from ..domain import Chunk, DocumentKind, Evidence


def chunk_metadata(chunk: Chunk, model: str) -> dict:
    # 고정 키와 원자료 JSON을 나눠 메타데이터 키 삭제도 정확히 반영한다.
    keys = ("source", "source_hash", "heading_1", "heading_2", "heading_3", "heading_path",
            "line_start", "line_end", "chunk_index", "token_count", "token_start", "token_end",
            "case_id", "law_name", "article", "effective_date", "collected_at", "verification_status")
    metadata = {**{key: chunk.metadata.get(key, "") for key in keys},
                "record_metadata_json": json.dumps(chunk.metadata, ensure_ascii=False, sort_keys=True),
                "document_id": chunk.document_id, "kind": chunk.kind,
                "location": chunk.location, "source_url": chunk.source_url,
                "index_version": chunk.index_version, "embedding_model": model,
                "text_hash": digest(chunk.text)}
    return {key: value if isinstance(value, (str, int, float, bool)) else json.dumps(value, ensure_ascii=False)
            for key, value in metadata.items() if value is not None}


class ChromaStore:
    def __init__(self, config: Settings):
        self.config = config
        self.client = chromadb.PersistentClient(
            path=str(config.vector_db_path), settings=ChromaSettings(anonymized_telemetry=False))
        self.name = f"{config.chroma_collection}-{digest(config.embedding_model)[:12]}"
        self.collection = self.client.get_or_create_collection(
            name=self.name, embedding_function=None,
            metadata={"embedding_model": config.embedding_model, "hnsw:space": "cosine"})
        if self.collection.metadata.get("embedding_model") != config.embedding_model:
            raise ValueError("컬렉션 임베딩 모델 불일치")

    def records(self, source: str) -> dict:
        return self.collection.get(where={"source": source}, include=["documents", "metadatas"])

    def search(self, vector: Sequence[float], *, kind: DocumentKind, top_k: int) -> list[Evidence]:
        count = len(self.collection.get(where={"kind": kind}, include=[])["ids"])
        if count == 0:
            return []
        rows = self.collection.query(query_embeddings=[list(vector)], where={"kind": kind},
                                     n_results=min(top_k, count), include=["documents", "metadatas", "distances"])
        return [Evidence(id=record_id, document_id=rows["metadatas"][0][i]["document_id"],
                         kind=kind, excerpt=rows["documents"][0][i],
                         location=rows["metadatas"][0][i]["location"],
                         source_url=rows["metadatas"][0][i]["source_url"],
                         index_version=rows["metadatas"][0][i]["index_version"], rank=i + 1,
                         score=1 - rows["distances"][0][i], metadata=rows["metadatas"][0][i])
                for i, record_id in enumerate(rows["ids"][0])]

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("청크와 벡터 개수 불일치")
        batch_size = min(self.client.get_max_batch_size(), 128)
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            self.collection.upsert(ids=[c.id for c in batch], documents=[c.text for c in batch],
                                   embeddings=list(vectors[start:start + batch_size]),
                                   metadatas=[chunk_metadata(c, self.config.embedding_model) for c in batch])

    def update_metadata(self, chunks: Sequence[Chunk]) -> None:
        for start in range(0, len(chunks), 128):
            batch = chunks[start:start + 128]
            self.collection.update(ids=[c.id for c in batch],
                                   metadatas=[chunk_metadata(c, self.config.embedding_model) for c in batch])

    def delete_ids(self, ids: list[str]) -> None:
        for start in range(0, len(ids), 128):
            self.collection.delete(ids=ids[start:start + 128])

    def samples(self, source: str | None = None, limit: int = 3) -> list[dict]:
        kwargs = {"where": {"source": source}} if source else {}
        data = self.collection.get(limit=limit, include=["documents", "metadatas", "embeddings"], **kwargs)
        return [{"id": record_id, "document_preview": data["documents"][i][:400],
                 "metadata": data["metadatas"][i],
                 "embedding_dimension": len(data["embeddings"][i]),
                 "embedding_preview": data["embeddings"][i][:5].tolist()}
                for i, record_id in enumerate(data["ids"])]
