"""Loader·검색·API가 공유하는 최소 데이터 계약. 저장·검색 로직은 없다."""

from dataclasses import dataclass, field
from typing import Literal

DocumentKind = Literal["판례", "법령"]


@dataclass(frozen=True)
class Document:
    id: str
    kind: DocumentKind
    body: str = field(repr=False)
    source_url: str
    version_or_date: str
    # 사건번호/법원/선고일 또는 법률명/조문/시행일 등의 원자료 정보를 보존한다.
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    id: str
    document_id: str
    kind: DocumentKind
    text: str = field(repr=False)
    location: str
    source_url: str
    index_version: str
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Evidence:
    id: str
    document_id: str
    kind: DocumentKind
    excerpt: str = field(repr=False)
    location: str
    source_url: str
    index_version: str
    rank: int
    score: float | None = None
    # API에서도 사건 식별 정보 또는 법률명·조문·시행일을 추적할 수 있게 한다.
    metadata: dict[str, object] = field(default_factory=dict)
