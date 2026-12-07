"""Chroma 벡터 검색 + 표준 라이브러리 BM25 + RRF. 질의를 저장하지 않는다."""
import asyncio
import math
import re
from collections import Counter

from ..core.config import Settings
from ..domain import DocumentKind, Evidence
from ..document_processing.chunking import tokenizer
from ..document_processing.loader import PIPELINE_VERSION, digest


class RetrievalError(RuntimeError):
    pass


def terms(text: str) -> list[str]:
    result = []
    for term in re.findall(r"[a-z0-9]+|[가-힣]+", text.casefold()):
        result.append(term)
        if re.fullmatch(r"[가-힣]+", term):
            result.extend(term[i:i + 2] for i in range(len(term) - 1))
    return result


def bm25(query: str, texts: list[str]) -> list[float]:
    tokens = [terms(text) for text in texts]
    avg_length = sum(map(len, tokens)) / max(1, len(tokens))
    counts = [Counter(row) for row in tokens]
    scores = [0.0] * len(tokens)
    for term in set(terms(query)):
        frequencies = [row.get(term, 0) for row in counts]
        df = sum(n > 0 for n in frequencies)
        idf = math.log(1 + (len(tokens) - df + 0.5) / (df + 0.5))
        for i, freq in enumerate(frequencies):
            if freq:
                scores[i] += idf * freq * 2.5 / (freq + 1.5 * (0.25 + 0.75 * len(tokens[i]) / max(1, avg_length)))
    return scores


def _retrieve(query, kind, top_k, store, query_vector, config):
    try:
        rows = store.collection.get(where={"kind": kind}, include=["documents", "metadatas"])
        if not rows["ids"]:
            return []
        enc = tokenizer(config.embedding_model)
        expected_version = digest(f"{PIPELINE_VERSION}|{config.embedding_model}|{enc.name}|{config.chunk_max_tokens}|{config.chunk_overlap_tokens}")
        generations = {}
        for meta in rows["metadatas"]:
            if meta.get("embedding_model") != config.embedding_model or meta.get("index_version") != expected_version:
                raise RetrievalError("인덱스 설정이 현재 임베딩/청킹 설정과 다릅니다")
            generations.setdefault(meta["source"], set()).add(meta["source_hash"])
        if any(len(versions) > 1 for versions in generations.values()):
            raise RetrievalError("원자료 인덱스 갱신이 완료되지 않았습니다")
        scores = bm25(query, rows["documents"])
        lexical = sorted((i for i, score in enumerate(scores) if score > 0),
                         key=lambda i: (-scores[i], rows["ids"][i]))[:top_k]
        combined = {}
        for rank, i in enumerate(lexical, 1):
            combined[rows["ids"][i]] = 1 / (config.rrf_k + rank)
        for record in store.search(query_vector, kind=kind, top_k=top_k):
            combined[record.id] = combined.get(record.id, 0) + 1 / (config.rrf_k + record.rank)
        index = {record_id: i for i, record_id in enumerate(rows["ids"])}
        result = []
        for rank, record_id in enumerate(sorted(combined, key=lambda key: (-combined[key], key)), 1):
            if record_id not in index:
                continue
            i = index[record_id]
            meta = rows["metadatas"][i]
            if not meta.get("source_url"):
                continue
            # 기존 섹션 document_id와 달리 판결 단위로 정규화해 여러 청크의 중복 판례를 막는다.
            document_id = f"case:{meta['case_id']}" if kind == "판례" else meta["document_id"]
            result.append(Evidence(id=record_id, document_id=document_id, kind=kind,
                                   excerpt=rows["documents"][i], location=meta["location"],
                                   source_url=meta["source_url"], index_version=meta["index_version"],
                                   rank=rank, score=combined[record_id], metadata={**meta, "chunk_id": record_id}))
        return result
    except RetrievalError:
        raise
    except Exception:
        raise RetrievalError("저장된 자료를 검색하지 못했습니다") from None


async def retrieve(query: str, *, kind: DocumentKind, top_k: int, store, query_vector, config: Settings) -> list[Evidence]:
    return await asyncio.to_thread(_retrieve, query, kind, top_k, store, query_vector, config)
