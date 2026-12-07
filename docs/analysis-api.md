# API 명세서

## 1. API 개요

| 항목 | 내용 |
| --- | --- |
| API 이름 | RAG 분석·일반 AI 답변 |
| 기능 설명 | 입력 분석 → BM25/벡터·RRF → 근거 선별 → RAG 답변. 관련 근거가 0개이면 일반 AI 답변 |
| Method | POST |
| Endpoint | /analyses |
| 성공 상태 코드 | 200 |
| 실패 상태 코드 | 422 입력 오류, 503 저장소 미준비/조회 오류, 502 외부 AI/응답 검증 오류, 504 전체 시간 초과, 500 내부 오류 |

이번 사용자 요청으로 기존의 ‘일반 지식 보충 금지’ 정책을 확장한다. DB 근거 없는 답변은 일반 지식 모드로 명시하고 판례·조문 출처가 검증됐다고 표현하지 않는다. DB·AI 장애는 근거 없음과 구분하며 일반 답변으로 숨기지 않는다.

## 2. Request Body

| 필드명 | 타입 | 필수 여부 | 설명 | 예시 |
| --- | --- | --- | --- | --- |
| story | string | 필수 | 공백 제외 Unicode 코드 포인트 1~1,000자 | 개인정보 없는 가상 명예훼손 상황 또는 질문 |

## 3. Response Body

| 필드명 | 타입 | 설명 | 예시 |
| --- | --- | --- | --- |
| answer | string | 실제 AI 답변. RAG 모드는 근거 ID 표시 | 설명 [E1] |
| answer_mode | string | rag 또는 general | rag |
| model | string | 실제 설정된 채팅 모델 | gpt-6-luna |
| fallback_reason | string 또는 null | 일반 답변으로 전환한 이유 | 등록 자료에서 관련 근거를 확인하지 못함 |
| facts, cases, evidence, comparisons, verification, limitations, status | 기존 계약 | 서버가 실제 검색 자료로 구성. 일반 모드는 cases/evidence/comparisons/verification 빈 목록 | 기존 Frontend 계약 유지 |

최대 3개 고유 판결을 반환한다. 같은 판결의 여러 섹션은 case_id로 묶는다. 법령 근거는 별도 표시한다. 근거 선택의 인용문은 실제 청크에 존재해야 하고, 생성된 주장/비교의 근거 ID는 선택한 근거에 있어야 한다. 저장소 모델/인덱스 버전 혼합은 거절한다. source verification은 연결·인용 검증이며 법률적 정답 인증이 아니다.

## 4. 예외 응답

| 상황 | 상태 코드 | 응답 메시지 |
| --- | --- | --- |
| 빈값·공백·초과·비문자열 | 422 | 기본 검증 detail, 입력 본문은 검증 오류 응답에서 제외 |
| 등록 미완료·저장소 조회 실패 | 503 | 안전한 code/message/action |
| AI 키·권한·제공자·구조화 응답·근거 검증 실패 | 502 | 안전한 code/message/action, 원래 SDK 예외 미노출 |
| 150초 전체 제한 | 504 | 재요청 안내 |
| 예상하지 못한 내부 오류 | 500 | 일반 내부 오류 안내 |

입력·질의 임베딩·분석 결과는 요청 메모리에서만 처리하고 DB·파일·로그에 저장하지 않는다. OpenAI 요청은 store=false로 지정한다. 외부 제공자의 별도 처리·보관 조건까지 즉시 삭제된다고 보증하지 않는다.

## 5. 관련 파일

| 역할 | 파일 경로 |
| --- | --- |
| Router | backend/app/api/chat.py |
| Schema | backend/app/api/schemas.py |
| Service | backend/app/rag/service.py, retriever.py, context.py, llm.py |
| Store·Config | backend/app/vectorstores/chroma.py, backend/app/core/config.py |
| Prompt | prompts/rag/system.txt, general.txt |
| Frontend | frontend/index.html, frontend/src/app.js, model.js, api.js |
| 테스트·흐름 | backend/tests/test_analysis.py, docs/analysis-workflow.md, docs/analysis-verification.md |

## 6. Swagger 테스트

| 항목 | 내용 |
| --- | --- |
| Swagger URL | http://127.0.0.1:8000/docs |
| 테스트 입력 | DB와 관련된 가상 단체 채팅방 명예훼손 상황, DB와 무관한 일반 질문 |
| 기대 결과 | 각각 rag+실제 출처, general+DB 미검증 안내. 입력 유형만으로 강제 분류하지 않고 실제 근거 선택 결과로 분기 |

## 업로드 API (파일이 필요한 실습에서만 사용)

해당 없음. 기존 두 MD 등록을 재사용한다.

## 텍스트 API 예제 계약

위 story 계약을 따른다. 일반 AI 답변에서도 개별 사건의 유죄·무죄·승소 확률을 확정하지 않고, 알 수 없는 판례 식별자·URL을 만들어내지 않는다.
