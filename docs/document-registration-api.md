# API 명세서

## 1. API 개요

| 항목 | 내용 |
| --- | --- |
| API 이름 | Markdown 등록 상태·저장 샘플 확인 |
| 기능 설명 | 서버 시작 시 두 MD 등록, 주기 변경 비교·동기화, 읽기 전용 결과 확인 |
| Method | GET |
| Endpoint | /documents/status, /documents/samples |
| 성공 상태 코드 | 200 |
| 실패 상태 코드 | 503 등록 미완료/실패, 422 잘못된 limit, 500 저장소 조회 실패 |

자료 등록은 외부 업로드 API 없이 기존 Config의 두 로컬 파일로 실행한다. 질문 검색·RAG Prompt·LLM 답변·Frontend 연결은 구현하지 않는다. 관련 기능은 F-03-01~02 / R-03이며 T-05~T-06 및 아래 등록 전용 검증에 연결한다.

## 2. Request Body

두 GET에는 Request Body가 없다.

| 필드명 | 타입 | 필수 여부 | 설명 | 예시 |
| --- | --- | --- | --- | --- |
| limit | query integer | 선택 | /samples에서 반환할 저장 샘플 수, 1~10, 기본 3 | 3 |

서버 시작 시 `.env`/환경변수의 `CASE_SOURCE_PATH`, `LAW_SOURCE_PATH`, `EMBEDDING_MODEL`, Chroma·청킹 설정을 사용한다. 키를 HTTP 요청으로 받지 않는다.

## 3. Response Body

| 필드명 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| status | string | pending/syncing/ready/error | ready |
| collection | string 또는 null | 현재 모델 컬렉션 | defamation_documents-31a7134a5bdc |
| collection_count | integer | DB 전체 레코드 수, 정상 등록 시 제공 | 880 |
| files | array | 파일별 등록 결과·제외 사유·실제 DB 샘플 | source, chunks, vectors, embedded, deleted, verified |
| error | string 또는 null | 비밀값 없는 오류 코드 | EMBEDDING_FAILED |
| last_attempt / last_success | string | UTC ISO 시각. 실패 시 files/last_success는 이전 성공 결과일 수 있음 | 실제 실행 시각 |
| samples | array | /samples의 Chroma 실제 재조회 결과 | id, document_preview, metadata, embedding_dimension, embedding_preview |

`files[].sections`는 제목별 본문 단위이고 `chunks/vectors`는 저장 단위다. `embedded`는 이번 점검에서 새로 계산한 벡터 수다. `verified=true`는 본문·메타데이터 전체 재조회 일치 및 벡터 샘플 확인이며 법률적 검증 완료가 아니다. 전체 임베딩은 DB에 저장하고 HTTP에는 차원·앞 5개 값만 반환한다.

Metadata는 `source`, `source_hash`, `document_id`, `heading_1/2/3`, `heading_path`, `line_start/end`, `location`, `chunk_index`, `token_start/end/count`, `text_hash`, `index_version`, `embedding_model`, `source_url`, 사건/법률 정보다. 복합 원자료 메타데이터는 `record_metadata_json` 문자열에 보존한다. 서로 다른 법률의 같은 조문 번호는 다른 ID다.

## 4. 예외 응답

| 상황 | 상태 코드 | 응답 메시지 |
| --- | --- | --- |
| 신규 벡터가 필요하지만 키/권한/한도/네트워크 문제 | status GET 503 | error=EMBEDDING_FAILED, SDK 원문 미노출 |
| 원자료 파일 없음 | status GET 503 | error=SOURCE_UNAVAILABLE, 이전 원본 레코드 보존 |
| 파싱·설정·DB 쓰기/검증·다른 프로세스 잠금 실패 | status GET 503 | error=REGISTRATION_FAILED, 다음 점검에서 재시도 |
| 등록 중/미완료 상태에서 samples 요청 | 503 | code=REGISTRATION_NOT_READY |
| samples 저장소 읽기 실패 | 500 | code=STORAGE_READ_FAILED |
| limit 범위/타입 오류 | 422 | FastAPI 기본 detail 배열 |

단일 동기화 작업은 프로세스별 asyncio 잠금과 DB 경로의 OS 파일 잠금을 사용한다. 변경될 파일의 임베딩을 모두 준비한 뒤 upsert → 메타데이터 갱신 → 이전 ID 삭제 → 재조회한다. DB의 실제 ID·본문·설정과 비교하므로 중간 쓰기 실패도 재시도 시 복구한다. 두 원본 전체에 대한 원자적 트랜잭션을 보장하지 않으며 오류 상태에서는 완료로 표시하지 않는다.

## 5. 관련 파일

| 역할 | 파일 경로 |
| --- | --- |
| Router | backend/app/api/documents.py |
| Schema | 고정된 상태/샘플 딕셔너리 계약은 본 문서. 기존 Chat 모델 변경 없음 |
| Service | backend/app/document_processing/ingestion.py |
| Loader·Chunking·Embedding | backend/app/document_processing/loader.py, chunking.py, embedding.py |
| 저장소 | backend/app/vectorstores/chroma.py — 질의 검색 메서드는 이번 범위 밖 |
| 진입점·설정 | backend/app/main.py, backend/app/core/config.py, .env.example |
| 의존성 | backend/requirements.txt — OpenAI·ChromaDB·토큰 청킹용 tiktoken 추가 |
| 회귀 테스트 | backend/tests/test_ingestion.py |
| 실행 안내·검증 | README.md, docs/registration-verification.md, docs/registration-results.json |
| 초기 구조 기록 | docs/project-structure.md — 현재 구현 문서 링크 추가 |
| 로컬 산출물 | .env는 Git 제외 비밀값, .venv는 전용 환경, data/indexes는 영속 Chroma. 커밋/공유 대상 아님 |

기준 요구사항·기능분해·MVP·두 원자료·Frontend·Prompt·질문 RAG Service는 변경하지 않았다. VectorStore의 기존 검색 인터페이스는 미구현 상태다.

## 6. Swagger 테스트

| 항목 | 내용 |
| --- | --- |
| Swagger URL | http://127.0.0.1:8000/docs |
| 테스트 입력 | GET /documents/status; GET /documents/samples?limit=2 |
| 기대 결과 | ready, 파일별 청크=벡터 수, 실제 본문/Metadata와 1536차원 벡터 일부 |
| 자동 갱신 | 원본 변경 후 기본 30초 점검을 기다리고 source_hash/action/embedded/deleted 확인 |
| 변경 없는 재시작 | action=unchanged, embedded=0. 원본 파일을 바꾸지 않았다면 키가 없어도 기존 데이터 확인 가능 |

읽기 전용 `get`은 원본 확인이며 사용자 질문에 대한 유사도 검색이 아니다. 기본 로컬 주소에서 사용한다.

## 업로드 API (파일이 필요한 실습에서만 사용)

해당 없음. 이번 요청은 서버의 두 지정 Markdown을 읽는 기능이며 업로드·새 경로 입력 API는 추가하지 않았다.

## 텍스트 API 예제 계약

해당 없음. 기존 POST /analyses는 미구현 501을 유지한다. 사용자 입력 분석은 이번 데이터 등록 단계의 대상이 아니다.

## 확인 필요 사항과 단계 판정

- 판정: **통과(데이터 등록 범위)**. 실제 OpenAI 임베딩·Chroma 저장/재조회 및 등록 회귀·서버 시작 경로를 확인했다.
- 근거: [실제 결과](registration-results.json), [검증 기록](registration-verification.md). 기본 청킹 800/100, 모델 text-embedding-3-small, 실제 총 880개 벡터.
- 외부 참고: [OpenAI 임베딩](https://developers.openai.com/api/docs/guides/embeddings), [Chroma 명시적 벡터 저장](https://docs.trychroma.com/docs/collections/add-data), [Chroma upsert](https://docs.trychroma.com/docs/collections/update-data), [OpenAI tiktoken](https://github.com/openai/tiktoken).
- 남은 확인: 출처 내용·이용 조건·법령 적용 시점의 법률 검토는 저장 검증과 별개이며 자동 인증하지 않는다. 노출된 기존 키는 교체하고 로컬 .env에서만 관리한다.
- 다음 작업: 사용자가 요청한 이후 단계에서만 질문 검색·RAG 답변을 구현한다.
