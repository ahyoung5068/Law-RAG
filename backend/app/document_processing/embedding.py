"""OpenAI 임베딩 어댑터. 모델 호출/응답 오류에 비밀값을 포함하지 않는다."""

import math
from collections.abc import Sequence

from openai import APIError, AsyncOpenAI

from ..core.config import Settings, get_settings


class EmbeddingError(RuntimeError):
    pass


async def embed_texts(texts: Sequence[str], *, settings: Settings | None = None) -> list[list[float]]:
    if not texts:
        return []
    config = settings or get_settings()
    if not config.openai_api_key.strip():
        raise EmbeddingError("OPENAI_API_KEY가 설정되지 않았습니다")
    if not 1 <= config.embedding_batch_size <= 128 or any(not text.strip() for text in texts):
        raise ValueError("임베딩 배치/입력 설정 오류")
    vectors: list[list[float]] = []
    try:
        async with AsyncOpenAI(api_key=config.openai_api_key, timeout=60, max_retries=2) as client:
            for start in range(0, len(texts), config.embedding_batch_size):
                batch = list(texts[start:start + config.embedding_batch_size])
                response = await client.embeddings.create(model=config.embedding_model, input=batch)
                items = sorted(response.data, key=lambda item: item.index)
                if [item.index for item in items] != list(range(len(batch))):
                    raise EmbeddingError("임베딩 응답 개수/순서 오류")
                vectors.extend(item.embedding for item in items)
    except APIError:
        raise EmbeddingError("OpenAI 임베딩 요청 실패: 키·권한·한도·네트워크를 확인하세요") from None
    if (len(vectors) != len(texts) or not vectors or not vectors[0]
            or any(len(v) != len(vectors[0]) or not all(math.isfinite(x) for x in v) for v in vectors)):
        raise EmbeddingError("임베딩 응답 차원/값 오류")
    return vectors
