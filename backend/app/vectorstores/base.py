"""VectorDB 저장·검색 어댑터 계약. FAISS/Chroma 등 구체 제품은 미선택."""

from collections.abc import Sequence
from typing import Protocol

from ..domain import Chunk, DocumentKind, Evidence


class VectorStore(Protocol):
    """사용자 입력을 저장하지 않고 공개 원자료 청크·벡터만 관리한다."""

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """청크·벡터·출처/버전을 저장할 계약. 실제 저장 구현은 없다."""
        ...

    def search(
        self, vector: Sequence[float], *, kind: DocumentKind, top_k: int
    ) -> list[Evidence]:
        """동일 모델·버전의 벡터 검색 계약. 실제 검색 구현은 없다."""
        ...
