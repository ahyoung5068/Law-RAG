"""LLM에 넘길 근거를 JSON 데이터로 구성하고 토큰 예산을 제한한다."""
import json
from collections.abc import Sequence
from ..domain import Evidence
from ..document_processing.chunking import tokenizer


def build_context(evidence: Sequence[Evidence]) -> str:
    return json.dumps([{"evidence_id": e.id, "kind": e.kind, "document_id": e.document_id,
                        "text": e.excerpt, "source_url": e.source_url, "location": e.location,
                        "heading": e.metadata.get("heading_path", ""),
                        "effective_date": e.metadata.get("effective_date", "")}
                       for e in evidence], ensure_ascii=False)


def budget_candidates(evidence, *, max_tokens, model):
    enc = tokenizer(model)
    selected = []
    for item in evidence:
        if len(enc.encode(build_context([*selected, item]), disallowed_special=())) <= max_tokens:
            selected.append(item)
    return selected
