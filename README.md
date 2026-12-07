# Law-RAG

명예훼손 상황이나 질문을 입력하면 등록된 판례·법령을 검색하고, 관련 근거와 내 상황의 공통점·차이점을 보여주는 RAG 웹 앱입니다. DB에서 관련 근거를 찾지 못하면 `gpt-6-luna`의 일반 지식으로 답변하며, **등록 자료 기반 답변과 일반 AI 답변을 화면에서 구분**합니다.

FastAPI·OpenAI·ChromaDB와 HTML/CSS/JavaScript를 사용합니다. 백엔드 한 개가 API와 Frontend를 함께 제공하므로 별도 npm 설치나 프런트엔드 서버 없이 실행할 수 있습니다. [분석 API](docs/analysis-api.md) · [처리 흐름](docs/analysis-workflow.md) · [실제 검증 기록](docs/analysis-verification.md)

## 화면

| 사건 입력 화면 | RAG 분석 결과 화면 |
| --- | --- |
| ![사건 입력 및 등록 자료 상태](docs/images/screen-input.png) | ![답변·유사 판례·출처를 보여주는 RAG 결과](docs/images/screen-rag-result.png) |

> 결과 화면은 개인정보 없는 **가상 시연 입력으로 실제 API를 확인한 화면**입니다. 특정 사건에 대한 법률 자문이나 판결 예측이 아닙니다.

## 포함 기능

- 한국어 사건 설명·질문 입력 및 공백·줄바꿈 제외 **1~1,000자** 검증
- Markdown의 제목 계층을 보존하는 문서 추출과 **800토큰·약 100토큰 중첩** 청킹
- OpenAI 임베딩으로 ChromaDB 등록, 원문 변경 감지와 기본 **30초 주기 갱신**
- **BM25 + 벡터 검색 + RRF**를 결합한 판례·법령 검색
- 관련 근거가 있는 경우 판례 **최대 3건**, 사실·쟁점·비교·원문 링크 표시
- 관련 근거가 없는 경우 **일반 AI 답변 · DB 근거 없음** 표시
- 근거 ID·원문 인용·비교 구절 검증, 요청 취소·오류·부분 결과 안내
- 실제 저장된 Document·Metadata·벡터 샘플과 등록 상태 조회

DB·AI 장애는 일반 지식 답변으로 숨기지 않습니다. 로그인·다중 대화·사용자 이력 저장·파일 업로드·공개 서비스 배포는 포함하지 않습니다. 입력과 답변은 서버에 별도로 저장하지 않지만, 분석을 위해 OpenAI로 전송되며 외부 제공자의 처리·보관 조건은 서버의 비저장 정책과 별개입니다.

## 기술 구성

| 구분 | 사용 기술 |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| Frontend | HTML, CSS, JavaScript ES modules |
| AI 연결 | OpenAI Responses API, `gpt-6-luna` |
| Embedding | OpenAI `text-embedding-3-small` |
| VectorDB | 로컬 영속 ChromaDB |
| 검색·청킹 | 표준 라이브러리 BM25, 코사인 벡터 검색, RRF, tiktoken |
| 설정·검증 | python-dotenv, unittest, Node 기본 테스트, 선택적 Playwright |

LangChain·LangGraph·React는 현재 사용하지 않습니다. 직접 의존성 버전은 [backend/requirements.txt](backend/requirements.txt)에 고정했습니다. 기존 검증 환경은 Python 3.13.5, Node.js 26.13.0입니다. Node.js는 선택적인 Frontend 테스트에만 필요합니다.

## 실행 준비

### 1. 프로젝트 받기

```powershell
git clone https://github.com/ahyoung5068/Law-RAG.git
Set-Location Law-RAG
```

이미 `Team-Project-3` 폴더가 있으면 그 폴더를 프로젝트 루트로 사용해도 됩니다.

### 2. 가상환경·패키지 설치

Windows PowerShell에서 프로젝트 루트를 기준으로 실행합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

macOS/Linux는 같은 루트에서 다음 명령을 사용합니다. macOS/Linux 실행은 별도 검증하지 않았습니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
```

### 3. OpenAI 설정

기존 `.env`가 있으면 보존합니다.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

`.env` 파일에서 본인 계정의 API 키를 설정합니다.

```env
OPENAI_API_KEY=your_api_key_here
CHAT_MODEL=gpt-6-luna
EMBEDDING_MODEL=text-embedding-3-small
VECTOR_DB_PROVIDER=chroma
```

실제 키는 `.env`에만 넣고 `.env.example`·Frontend·커밋에는 넣지 않습니다. 해당 모델의 API 접근 권한과 사용 한도는 본인 계정에서 확인해야 합니다. 설정을 변경하면 백엔드를 재시작하세요.

[.env.example](.env.example)에 원자료 경로, 청크 크기·중첩, 검색 후보 수, Context 예산, 분석 기한이 정리되어 있습니다. 기본 분석 전체 제한은 150초입니다. 신규 문서 등록과 질문 분석에는 OpenAI API 사용량이 발생합니다.

## 로컬 실행

백엔드와 Frontend는 **아래 서버 한 개로 함께 실행**됩니다. 가상환경과 의존성이 준비되어 있으면 프로젝트 루트에서 다음 명령만 실행하면 됩니다.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

macOS/Linux:

```bash
.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

| 접속 주소 | 용도 |
| --- | --- |
| [http://127.0.0.1:8000/ui/](http://127.0.0.1:8000/ui/) | Frontend: 사건 입력·분석 결과·판례 상세 |
| [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) | 백엔드 Swagger API 문서 |
| [http://127.0.0.1:8000/documents/status](http://127.0.0.1:8000/documents/status) | 원본 파일·청크·벡터·Collection·등록 상태 |
| [http://127.0.0.1:8000/documents/samples?limit=3](http://127.0.0.1:8000/documents/samples?limit=3) | 실제 저장한 원문·Metadata·벡터 일부 재조회 |

**위 주소는 서버를 실행한 PC의 로컬 주소입니다. GitHub 저장소 자체가 공개 웹 서버를 제공하는 것은 아닙니다.** `frontend/index.html`을 파일로 직접 여는 대신 `/ui/`로 접속하세요. 별도 `npm run dev`는 필요하지 않습니다.

최초 실행은 두 원자료를 읽고 OpenAI 임베딩·ChromaDB 등록을 진행하므로 시간이 걸릴 수 있습니다. 생성 DB는 Git에 포함하지 않으며, 복제한 환경에서 다시 생성합니다. 등록 상태가 `ready`인지 확인한 뒤 분석을 요청하세요. 원본이 바뀌지 않은 재시작은 기존 벡터를 재사용하지만, 새 분석에는 AI 호출이 필요합니다.

이전 서버가 실행 중이면 해당 터미널에서 `Ctrl+C`로 종료한 뒤 다시 실행하고, 브라우저에서 `Ctrl+F5`로 새로고침합니다. 종료도 같은 터미널의 `Ctrl+C`를 사용합니다.

## 사용 방법

1. 개인정보를 제외한 사건 설명이나 질문을 입력합니다. **가상 예시 입력** 버튼은 문장만 채우며 자동 전송하지 않습니다.
2. **판례로 분석하기**를 누릅니다.
3. 답변의 `RAG` 또는 `일반 AI` 표시를 확인합니다.
4. RAG 답변은 `[E번호]`에 대응하는 근거·판례 상세·원문 링크를 대조합니다. 일반 답변은 등록 DB로 검증되지 않은 모델 지식입니다.

등록 상태의 수치는 **청크 수**이며 판례 건수나 정확도를 뜻하지 않습니다. 입력·결과는 메모리에만 두고 새 사건 입력·취소·새로고침·페이지 이탈 때 지웁니다. 결과와 상세를 왕복할 때는 같은 분석을 유지합니다.

## 데이터와 처리 흐름

| 원자료 | 역할 |
| --- | --- |
| [판례_RAG.md](docs/판례_RAG.md) | 판결별 Metadata와 본문에서 유사 판례 근거 추출 |
| [법령_RAG_형법_정보통신망법.md](docs/법령_RAG_형법_정보통신망법.md) | 형법·정보통신망법 조문, 시행일·공포번호·원문 링크 보존 |

2026-12-06 검증 시점에는 판례 17건의 본문에서 264개, 법령에서 616개, 총 **880개 벡터(1,536차원)**가 등록됐습니다. 판례 파일 전체 65건 중 기본 제외 14건·URL 없는 31건·비공식 URL 3건은 제외 또는 대기로 기록합니다. 파일에 URL이 있다는 사실을 원문 내용의 법률적 검증 완료로 간주하지 않습니다. 데이터와 설정이 변경되면 건수도 달라질 수 있습니다.

```text
서버 시작 → Markdown Loader → 제목별 Chunking → OpenAI Embedding → ChromaDB 저장
사용자 입력 → 사실·검색 질의 → BM25 + 벡터 검색 → RRF → 관련 원문 선별
  ├─ 유효 근거 있음 → RAG 답변·비교·출처 확인
  └─ 유효 근거 없음 → 일반 AI 답변·DB 미검증 안내
```

서버는 질의 임베딩을 원자료 DB에 저장하지 않습니다. 모델이 바뀌면 별도 Collection으로 구분하고, 변경된 원문은 새 청크 등록·Metadata 갱신·이전 청크 정리를 수행합니다.

## API 요약

| Method | Endpoint | 설명 |
| --- | --- | --- |
| `POST` | `/analyses` | `{"story":"개인정보 없는 가상 사건이나 질문"}`을 받아 분석·답변 반환 |
| `GET` | `/documents/status` | 문서 등록 상태·청크 수·Collection 정보 |
| `GET` | `/documents/samples?limit=3` | 실제 저장 데이터 일부 확인 |

분석 응답은 `answer`, `answer_mode`, `model`과 `facts/cases/evidence/comparisons/verification/limitations`으로 구성합니다. 무효 입력 422, AI 또는 근거 검증 실패 502, DB 미준비·검색 실패 503, 분석 시간 초과 504를 구분합니다. [분석 API](docs/analysis-api.md) · [등록 API](docs/document-registration-api.md)

## 검증

유료 API를 호출하지 않는 자동 테스트:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s backend/tests -v
node --test frontend/tests/model-api.test.mjs
```

| 확인 항목 | 기록 |
| --- | --- |
| 백엔드 자동 테스트 | 등록·RAG/일반 분기·근거 검증·오류·시간 제한 |
| Frontend 단위 테스트 | 글자 수·응답 계약·원문 URL·API 오류/취소 |
| 기존 실연동 검증 | 실제 `gpt-6-luna`로 RAG/일반 답변 2개 경로의 HTTP 200·화면 표시 확인 |
| 별도 품질 평가 | 기대 판례 고정 세트와 법률적 정확도 평가는 미완료 |

실행 시점·범위는 [분석 검증 기록](docs/analysis-verification.md), [등록 검증 기록](docs/registration-verification.md), [Frontend 검증 기록](docs/frontend-verification.md)에 있습니다. `frontend/tests/live-analysis.cjs`는 선택적 실연동 테스트로 **OpenAI 사용량이 발생**합니다. 일반 회귀 테스트와 구분하세요.

### 현재 확인된 한계

2026-12-06 동일 문장 재현에서 AI가 선택한 인용문이 지정된 원문 청크와 일치하지 않아 **502가 발생하는 문제**를 확인했습니다. 현재는 인용문 한 건이 불일치해도 전체 분석을 중단하며, 선별 단계에는 재시도가 없습니다. **원인 분석까지 수행했고 아직 수정하지 않은 상태**입니다. 화면의 키·한도 안내만으로 실제 원인을 단정할 수 없습니다.

검색 성공·인용문 존재 확인은 법률적 해석의 정확성이나 최신성 보증이 아닙니다. 법령 적용 시점과 구체적 사건 판단은 별도로 검토해야 합니다.

## 주요 폴더

| 경로 | 역할 |
| --- | --- |
| `backend/app/api` | FastAPI 분석·문서 상태 API와 응답 모델 |
| `backend/app/document_processing` | Loader·청킹·임베딩·등록·자동 갱신 |
| `backend/app/rag` | Retriever·Context·OpenAI 호출·RAG/일반 분기·검증 |
| `backend/app/vectorstores` | ChromaDB 영속 저장·조회·검색 |
| `backend/app/core` | 환경변수와 경로 설정 |
| `frontend` | 입력·결과·상세·도움말·모바일 화면 |
| `prompts/rag` | RAG·일반 AI 시스템 프롬프트 |
| `backend/tests` · `frontend/tests` | 자동·브라우저·실연동 테스트 |
| `docs` | 요구사항·기능분해·MVP·API·검증·판례/법령 자료 |
| `deliverables` | 판례 수집·검토 산출물 |
| `templates` · `agents` · `.agents` | 프로젝트 작업 템플릿과 개발 지침 |

실제 키·`.env`·가상환경·생성 ChromaDB·캐시·로컬 백업·개인 대화 내보내기는 업로드에서 제외합니다. 초기 설치와 공개 전 점검은 [GitHub 공개 점검 기록](docs/github-publication-check.md)을 참조하세요.

본 프로젝트는 학습·시연용 참고 정보를 제공합니다. 법률 자문이나 유죄·무죄·승소 여부의 판정 서비스가 아닙니다.
