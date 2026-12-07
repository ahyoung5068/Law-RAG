"""제목/조문 경계를 넘지 않고 UTF-8 문자를 보존하는 토큰 기반 청킹."""

from collections.abc import Sequence
from functools import lru_cache

import tiktoken

from ..domain import Chunk, Document
from .loader import PIPELINE_VERSION, digest


@lru_cache
def tokenizer(model: str):
    return tiktoken.encoding_for_model(model)


def chunk_documents(
    documents: Sequence[Document], *, max_tokens: int, overlap_tokens: int,
    model: str = "text-embedding-3-small",
) -> list[Chunk]:
    if not 0 <= overlap_tokens < max_tokens <= 8191:
        raise ValueError("0 <= overlap < chunk size <= 8191 이어야 합니다")
    enc = tokenizer(model)
    version = digest(f"{PIPELINE_VERSION}|{model}|{enc.name}|{max_tokens}|{overlap_tokens}")
    chunks = []
    for doc in documents:
        prefix = str(doc.metadata["heading_path"]) + "\n\n"
        budget = max_tokens - len(enc.encode(prefix, disallowed_special=()))
        if budget <= overlap_tokens:
            raise ValueError("제목이 청크 크기에 비해 너무 깁니다")
        tokens = enc.encode(doc.body, disallowed_special=())
        token_bytes = [enc.decode_single_token_bytes(t) for t in tokens]
        offsets = [0]
        for piece in token_bytes:
            offsets.append(offsets[-1] + len(piece))
        raw = doc.body.encode("utf-8")
        valid = {0, len(raw)}
        cursor = 0
        for char in doc.body:
            cursor += len(char.encode("utf-8"))
            valid.add(cursor)
        start, ordinal = 0, 0
        while start < len(tokens):
            end = min(start + budget, len(tokens))
            while end > start and offsets[end] not in valid:
                end -= 1
            if end <= start:
                raise ValueError("UTF-8 문자보다 청크 예산이 작습니다")
            text = prefix + raw[offsets[start]:offsets[end]].decode("utf-8")
            while len(enc.encode(text, disallowed_special=())) > max_tokens:
                end -= 1
                while end > start and offsets[end] not in valid:
                    end -= 1
                if end <= start:
                    raise ValueError("청크 토큰 예산 부족")
                text = prefix + raw[offsets[start]:offsets[end]].decode("utf-8")
            chunks.append(Chunk(
                id=digest(f"{doc.id}|{ordinal}|{text}"), document_id=doc.id,
                kind=doc.kind, text=text,
                location=f"lines:{doc.metadata['line_start']}-{doc.metadata['line_end']};tokens:{start}-{end}",
                source_url=doc.source_url, index_version=version,
                metadata={**doc.metadata, "chunk_index": ordinal,
                          "token_count": len(enc.encode(text, disallowed_special=())),
                          "token_start": start, "token_end": end},
            ))
            if end == len(tokens):
                break
            next_start = max(start + 1, end - overlap_tokens)
            while next_start < end and offsets[next_start] not in valid:
                next_start += 1
            start, ordinal = next_start, ordinal + 1
    return chunks
