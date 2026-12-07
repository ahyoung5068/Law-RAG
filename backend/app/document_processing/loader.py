"""두 Markdown의 제목 계층·원문 위치·출처를 보존하는 Loader."""

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from ..domain import Document, DocumentKind

PIPELINE_VERSION = "markdown-headings-v1"
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_LABELS = {"시행일": "effective_date", "공포번호": "promulgation_number",
           "원문 URL": "source_url", "수집일": "collected_at"}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_source(path: Path, kind: DocumentKind) -> tuple[list[Document], dict]:
    """기본 제외·출처 대기 판례는 제외한다. URL 점검은 법률적 검증이 아니다."""
    raw = path.read_bytes()
    source_hash = hashlib.sha256(raw).hexdigest()
    lines = raw.decode("utf-8-sig").splitlines()
    documents: list[Document] = []
    skipped: dict[str, str] = {}
    headings: dict[int, str] = {}
    case: dict = {}
    law: dict = {}
    body: list[str] = []
    section_start = 1
    fence: str | None = None
    skip_fence = False
    occurrences: dict[str, int] = {}

    def flush(end: int) -> None:
        text = "\n".join(body).strip()
        body.clear()
        if not text:
            return
        h1, h2, h3 = (headings.get(n, "") for n in (1, 2, 3))
        if kind == "판례":
            if not case:
                return
            case_id = str(case.get("case_id", h2))
            url = str(case.get("source_url") or "")
            host = urlparse(url).hostname or ""
            official = any(host == domain or host.endswith("." + domain)
                           for domain in ("law.go.kr", "scourt.go.kr"))
            reason = ("rag_include=false" if not case.get("rag_include", False)
                      else "원문 URL 없음" if not url
                      else "공식 원문 대조 대기" if not official else "")
            if reason:
                skipped[case_id] = reason
                return
            if h3 in {"검색 초점", "참조조문", "참조판례"}:
                return
            source_url = url
            version = str(case.get("decision_date", ""))
            extra = dict(case)
            extra["verification_status"] = "official_url_present_not_rechecked"
        else:
            if not law or not h3:
                return
            source_url = str(law.get("source_url", ""))
            if not source_url:
                raise ValueError("법령 원문 URL 누락")
            version = str(law.get("effective_date", ""))
            extra = {**law, "law_name": h1, "article": h3,
                     "verification_status": "user_supplied_verified"}
        heading_path = " > ".join(headings[n] for n in sorted(headings))
        occurrence = occurrences.get(heading_path, 0)
        occurrences[heading_path] = occurrence + 1
        section_id = digest(f"{path.name}|{heading_path}|{occurrence}")
        documents.append(Document(
            id=section_id, kind=kind, body=text, source_url=source_url,
            version_or_date=version,
            metadata={**extra, "source": path.name, "source_hash": source_hash,
                      "heading_1": h1, "heading_2": h2, "heading_3": h3,
                      "heading_path": heading_path, "line_start": section_start,
                      "line_end": end, "section_occurrence": occurrence},
        ))

    for i, line in enumerate(lines):
        stripped = line.strip()
        marker = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if marker:
            if fence is None:
                fence = marker.group(1)[0]
                skip_fence = marker.group(2).strip().lower() == "json"
            elif marker.group(1)[0] == fence:
                fence = None
                skip_fence = False
            continue
        if fence:
            if not skip_fence:
                body.append(line)
            continue
        match = _HEADING.match(line)
        if match:
            flush(i)
            level, title = len(match.group(1)), match.group(2)
            headings = {n: value for n, value in headings.items() if n < level}
            headings[level] = title
            section_start = i + 2
            if kind == "판례" and level == 2:
                rest = "\n".join(lines[i + 1:])
                block = re.split(r"(?m)^##\s+", rest, maxsplit=1)[0]
                meta = re.search(r"(?ms)^```json\s*\n(.*?)^```", block)
                if meta is None:
                    raise ValueError("판례 메타데이터 JSON 누락")
                case = json.loads(meta.group(1))
                if not isinstance(case, dict) or not case.get("case_id"):
                    raise ValueError("판례 메타데이터 형식 오류")
            if kind == "법령" and level == 1:
                law = {}
            continue
        metadata = re.match(r"^>\s*(시행일|공포번호|원문 URL|수집일):\s*(.+)$", line)
        if kind == "법령" and metadata:
            law[_LABELS[metadata.group(1)]] = metadata.group(2).strip()
            continue
        if stripped and not re.fullmatch(r"[-*_]{3,}", stripped):
            body.append(line)
    if fence is not None:
        raise ValueError("닫히지 않은 Markdown 코드 블록")
    flush(len(lines))
    return documents, {"source": path.name, "source_hash": source_hash,
                       "sections": len(documents), "skipped_records": len(skipped),
                       "skipped": skipped}


def load_documents(case_path: Path, law_path: Path) -> list[Document]:
    return load_source(case_path, "판례")[0] + load_source(law_path, "법령")[0]
