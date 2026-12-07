# 프로젝트 구조 설계서

> 초기 골격 생성 시점의 기록입니다. 이후 추가한 데이터 등록 구현·파일 목록·검증은 [등록 API 명세](document-registration-api.md)와 [등록 검증 기록](registration-verification.md)을 기준으로 확인합니다.

## 1. 기준과 범위

- 기준: [requirements.md](requirements.md), [기능분해.md](기능분해.md), [mvp-plan.md](mvp-plan.md), 작성일 2026-12-06.
- 요청 범위는 **기본 구조 생성**이다. 기존 Kit·문서·판례·법령·수집 산출물·목업을 유지하고 앱 파일만 추가한다. 기존 파일 이동·삭제·수정은 하지 않는다.
- FastAPI는 구조 스킬의 기본값이다. Frontend는 기존 HTML 목업과 별도 프레임워크 미확정 상태를 고려해 정적 HTML/CSS로 시작한다. UI와 API를 같은 로컬 서버에서 제공하므로 별도 CORS·인증·세션·대화 이력은 추가하지 않는다.
- Loader·청킹·임베딩·Retriever·Context·LLM은 타입이 있는 함수 경계만 생성한다. 현재 호출하면 `NotImplementedError`이며 서비스의 미구현 상태를 API가 501로 알린다. 검색·AI 결과를 모의로 생성하지 않는다.
- 자료는 [판례_RAG.md](판례_RAG.md)와 [법령_RAG_형법_정보통신망법.md](법령_RAG_형법_정보통신망법.md)를 그대로 사용하도록 설정한다. 실제 원문 검증·등록·색인은 이후 단계다.

## 2. 기능과 모듈

| F-ID / R-ID | 모듈·파일 | 책임 | 의존성 | T-ID |
| --- | --- | --- | --- | --- |
| F-01-01, F-05-03 / R-01, R-07, R-08 | `frontend/index.html`, `frontend/src/styles.css`, `frontend/src/api.js` | 한 건 입력·결과·원문 표시 UI와 API 연결 위치. 현재 UI 입력/제출 비활성화 | Chat API 계약 | T-01, T-02, T-13~T-16 |
| F-01-02, F-05-02, F-06-01 / R-01, R-06, R-10 | `backend/app/api/chat.py`, `schemas.py` | 요청·응답/오류 모델과 POST /analyses | RAG Service | T-01, T-02, T-11, T-12, T-19, T-20 |
| F-03-01 / R-03 | `backend/app/document_processing/loader.py` | 두 MD의 문서·조문 파싱, 출처·버전 확인 경계 | 두 원자료·Document 계약 | T-05, T-06 |
| F-03-02 / R-03, R-04 | `backend/app/document_processing/chunking.py`, `embedding.py` | 위치를 보존하는 청킹·임베딩 경계 | Document/Chunk·Config·임베딩 제공자 | T-05~T-08 |
| F-04-01, F-04-02, F-04-03 / R-04, R-10 | `backend/app/rag/retriever.py` | 질의 준비·BM25/벡터 검색·RRF·관련성 확인 위치 | 임베딩·VectorStore·자료 유형 | T-07, T-08, T-19, T-20 |
| F-02-01, F-05-01 / R-02, R-05 | `backend/app/rag/context.py`, `llm.py` | 사실/쟁점 추출, 근거 Context 구성·LLM 호출 경계 | 근거·Prompt·Config | T-03, T-04, T-09, T-10 |
| F-05-02, F-06-01, F-06-02 / R-06, R-09, R-10 | `backend/app/rag/service.py` | 처리 흐름·출처 검증·응답·종료 정리를 연결할 위치 | Retriever·Context·LLM·응답 계약 | T-11, T-12, T-17~T-20 |
| F-03-02, F-04-02 / R-03, R-04 | `backend/app/vectorstores/base.py`, `domain.py` | 청크·벡터 저장/조회 인터페이스와 공통 데이터 | 저장소 어댑터 미선택 | T-05~T-08 |
| F-02-01, F-05-01 / R-02, R-05, R-07 | `prompts/rag/system.txt`, `backend/app/core/config.py` | 프롬프트 관리·환경변수·자료/인덱스 경로 | 로컬 .env 또는 환경변수 | T-03, T-04, T-09~T-14 |
| F-06-03, F-06-04 / R-01~R-10 | `README.md`, 이 문서, `structure-verification.md` | 설치·역할·검증 결과와 미실행 범위 기록 | 실제 골격 확인 결과 | T-01~T-20은 향후 기능 검증 |

테스트 ID의 연결은 구현 완료나 실행 증거가 아니다. 이번 골격 점검은 별도 S-ID로 구분한다.

## 3. 폴더와 파일 구조

전체 트리는 [루트 README](../README.md)에 있다. 아래가 이번에 생성한 **전체 파일 목록과 역할**이다. 모두 신규 파일이며 기존 파일 변경은 없다.

| 생성 파일 | 역할 |
| --- | --- |
| `README.md` | 프로젝트 소개, 현재 구현 범위, 기술 선택, 구조·환경·설치·실행·API 확인 안내 |
| `.env.example` | 실제 키 없는 환경변수 예시와 두 원자료·Prompt·인덱스 경로 |
| `.gitignore` | 로컬 .env·Python 환경/캐시·생성 인덱스 제외 |
| `backend/requirements.txt` | 현재 골격에 쓰는 FastAPI·Uvicorn·Pydantic·dotenv 의존성 |
| `backend/app/__init__.py` | Python 앱 패키지 선언 |
| `backend/app/main.py` | API 라우터와 /ui 정적 UI를 연결하는 진입점 |
| `backend/app/domain.py` | Document·Chunk·Evidence 공통 계약, 판례·법령 유형 구분 |
| `backend/app/api/chat.py` | POST /analyses 요청과 미구현 501 응답 |
| `backend/app/api/schemas.py` | 사건 입력·사실/비교/검증·결과·오류 모델 |
| `backend/app/core/config.py` | 루트 기준 경로·환경변수 로딩, 키를 repr에 포함하지 않는 Settings |
| `backend/app/document_processing/loader.py` | 판례 레코드·법령 조문 Loader 경계 |
| `backend/app/document_processing/chunking.py` | 청크 크기·중첩과 원문 위치 보존 경계 |
| `backend/app/document_processing/embedding.py` | 문서/질의 임베딩 호출 경계 |
| `backend/app/rag/retriever.py` | 키워드·벡터 혼합 검색 경계 |
| `backend/app/rag/context.py` | 근거를 LLM Context로 구성할 경계 |
| `backend/app/rag/llm.py` | 사실 추출·근거 비교 LLM 호출 경계 |
| `backend/app/rag/service.py` | API에서 호출하는 RAG 처리 진입점 |
| `backend/app/vectorstores/base.py` | 공개 자료 청크·벡터 upsert/search 인터페이스. 실제 DB 없음 |
| `frontend/index.html` | 사건 한 건 입력·결과 영역을 갖춘 정적 Chat UI 골격 |
| `frontend/src/styles.css` | 최소 반응형 폭과 기본 배치 |
| `frontend/src/api.js` | 향후 POST /analyses 클라이언트 경계. 현재 전송 없음 |
| `prompts/rag/system.txt` | 사실 보존·검색 근거·법적 단정 제한 Prompt 골격 |
| `docs/project-structure.md` | 기능·역할·의존성·계약·파일 목록·미정 사항 |
| `docs/structure-verification.md` | 구조·문법·정적 UI/API 경계의 실제 점검 기록 |

기존 `config/`와 `prompts/`의 Kit 설정·개발 프롬프트를 앱 설정으로 덮어쓰지 않는다. VectorDB 데이터는 향후 `data/indexes/`에 생성하며 현재 빈 인덱스·DB·자료 복사본을 만들지 않는다.

## 4. 데이터와 API 계약

| 호출자 → 수신자 | 입력 필드·타입 | 출력 필드·타입 | 실패 코드·응답 | 계약 문서 |
| --- | --- | --- | --- | --- |
| Chat UI → Chat API | POST /analyses, `story: string` | 향후 AnalysisResponse | 현재 유효 형식 요청은 501, `code/message/action`; 스키마 불일치는 기본 422 | `api/chat.py`, `api/schemas.py` |
| Chat API → RAG Service | `story: str` | 향후 Facts·Evidence·Comparison·Verification·status·cases | 현재 NotImplementedError를 501로 변환 | `rag/service.py`, MVP 계획 |
| 자료 준비 → Loader → Chunking | 판례/법령 Path → Document 목록, 최대·중첩 토큰 수 | Chunk 목록, ID·자료 유형·원문 위치/URL·버전 | 미구현 예외. 향후 잘못된 자료는 대기/제외 사유로 기록 | `domain.py`, `document_processing/` |
| Embedding → VectorStore | 텍스트 목록 → 벡터 목록, Chunk 목록 | 저장/검색 인터페이스, Evidence 목록 | 제품 어댑터·차원/버전 검증 미구현 | `embedding.py`, `vectorstores/base.py` |
| Retriever → Context → LLM | 질의·자료 유형·top_k → Evidence 목록 → 근거 Context | 향후 사실·비교·응답 계약 | 현재 미구현 예외. 향후 0건/오류 구분 | `rag/retriever.py`, `context.py`, `llm.py` |

`AnalysisResponse`는 MVP의 facts/evidence/comparisons/limitations/status/cases/verification 의미를 따른다. `cases`는 판례 최대 3건이며 법령은 별도 근거로 다룬다. 최대 건수·공백 제외 글자 수·출처 연결·법령 시점 검증은 타입 선언만으로 구현됐다고 간주하지 않는다.

## 5. 상태와 오류 흐름

- 현재 UI는 대기 안내와 비활성 입력·제출만 제공한다. API 클라이언트도 미연결이므로 사건을 전송·보관하지 않는다.
- 현재 API는 요청 모델을 통과하면 Service를 호출하고, 미구현을 501 오류로 표시한다. 가짜 판례·빈 성공 응답으로 바꾸지 않는다. 원문 로그·저장 코드, 외부 호출·자동 재시도는 없다.
- 구현 후에는 MVP의 대기 → 처리 → 성공/부분/근거부족 또는 오류를 연결한다. 기술 오류를 0건으로 숨기지 않고 한계·수정/재시도 안내를 제공해야 한다.
- 요청별 입력과 파생 데이터의 종료 정리, 결과↔상세 화면 수명, 새 분석·초기화·새로고침 시 제거는 **아직 구현하지 않은 계약**이다. 성공·오류·중단 모두 후속 T-17~T-20으로 확인한다.
- 외부 작업·다중 제출은 현재 비활성이다. 실기능 연결 시 처리 중 재제출 방지와 중복 외부 호출 방지를 적용한다.

## 6. 실행과 검증

- 최소 의존성은 `backend/requirements.txt`의 4개이며 AI·DB SDK는 없다. 설치/실행 명령과 모든 환경변수 이름은 [README](../README.md)에 있다. Python 3.11+를 기준으로 하며 이번 확인 환경과 패키지 버전은 검증 기록에 남긴다.
- `.env.example`에는 실제 키가 없고 `.env`는 생성하지 않았다. Settings는 키를 repr에서 제외한다. 실제 .env 값·환경 키 값은 출력하지 않는다.
- 앱 시작, /ui 정적 페이지·자산, /openapi.json의 분석 API 계약, 미구현 501, 잘못된 형식 422, Python/JS 문법, 두 자료·Prompt 경로와 원본 해시를 점검한다. 모의 HTTP 점검은 외부 네트워크를 쓰지 않는다.
- 전체 RAG·검색·AI 품질·공백 제외 1,000자 제한·삭제 정책은 이번에 구현하지 않으므로 T-01~T-20의 완료로 보고하지 않는다. 실제 결과는 [검증 기록](structure-verification.md)에 구분해 기록한다.

## 확인 필요 사항과 단계 판정

| 미정 사항 | 담당·확인 방법·시점 | 영향·진행 가능 범위 |
| --- | --- | --- |
| AI 모델 식별자·접근·보관 조건 | AI/API 담당; 실제 연동 전 확인 | 설정·함수 경계는 생성 가능. 현재 외부 호출 없음 |
| VectorDB·BM25 분석기·토큰 계산 구현 | 검색 담당; 자료/검색 구현 전에 선정 | VectorStore 인터페이스와 초기 설정만 생성. 제품·패키지 임의 추가 없음 |
| 원자료의 등록 가능 범위·법령 적용 시점 | 자료 담당; 원문/버전 확인 후 등록 | 기존 두 MD 경로 보존. 이번 골격은 등록/원문 검증을 실행하지 않음 |

- 판정: **확인 필요**. 요청된 구조·모듈/API 경계는 생성했으며 실제 외부 연동·저장소 선택은 남아 있다.
- 근거: 기존 F-ID·R-ID·T-ID와 역할을 연결하고 원본 자료 위치를 유지했다. 요청 범위 밖의 인증·다중 대화·저장·관리자 파일은 생성하지 않았다.
- 실행 검증: 요청 범위의 골격 점검 S-01~S-10은 모두 통과했다. 앱/정적 UI/API 경계·예시 설정·문법·원본 해시·문서 정합성을 확인했으며 상세 결과는 별도 기록에 있다. RAG 서비스 실행·AI 품질 검증은 미실행이다.
- 다음 권장 작업: 사용자가 요청하면 MVP 순서에 맞춰 자료 준비와 인터페이스별 세부 기능을 구현한다.
