# 목업 기반 Frontend

`defamation-rag-mockup.html`의 파란색/네이비 카드, 타이포그래피, 입력 → 결과 → 판례 상세 흐름을 기존 MVP에 맞춰 구현했습니다. HTML 목업은 디자인 참고 자료로 사용했고, 목업 안의 가상 판례·점수·법적 판단 문구·로그인 버튼·2,000자 제한은 실제 요구사항이나 구현 지시로 취급하지 않았습니다.

## 실행

프로젝트 루트에서 백엔드를 실행하면 Frontend도 같은 서버에서 제공됩니다. 별도 npm 설치·빌드·Frontend 서버가 필요하지 않습니다.

```powershell
# 처음 설치하거나 의존성이 없을 때
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt

# 백엔드 + Frontend 실행
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

- Frontend: [http://127.0.0.1:8000/ui/](http://127.0.0.1:8000/ui/)
- 백엔드 API 문서: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 자료 등록 상태: [http://127.0.0.1:8000/documents/status](http://127.0.0.1:8000/documents/status)
- 종료: 서버를 실행한 터미널에서 `Ctrl+C`.

`index.html`을 파일로 직접 열거나 별도 정적 서버에서 열면 API의 동일 출처 경로가 맞지 않습니다. `/ui/`로 접속하세요. Python만 있으면 앱을 실행할 수 있고 Node는 선택적인 단위 테스트에만 사용합니다. 외부 폰트/CDN·Frontend API Key·추가 프레임워크를 사용하지 않습니다.

## 현재 동작과 경계

- 사건 설명 한 건을 입력하고 공백·줄바꿈 제외 Unicode 코드 포인트 1~1,000자를 검증합니다. 입력을 조용히 잘라내지 않습니다. 가상 예시는 버튼을 눌렀을 때만 입력되며 자동 전송하지 않습니다.
- 제출은 기존 `POST /analyses`에 `{story: string}`을 전송합니다. 대기·중복 제출 방지·취소·시간 초과·연결 오류·서버 오류를 처리합니다.
- **현재 분석 API는 실제 답변을 반환합니다.** `RAG 답변 · 등록 자료 기반` 또는 `일반 AI 답변 · DB 근거 없음`을 표시합니다. 오래 실행 중인 501 서버는 재시작해야 합니다.
- 기존 `GET /documents/status`에서 실제 등록 상태와 원본별 청크 수를 읽습니다. 청크를 판례 건수로 표현하지 않으며 기존 등록 DB를 재사용합니다.
- 결과/상세는 `answer`, `answer_mode`, `model`과 기존 `AnalysisResponse`의 사실·근거·비교·한계 필드에 연결합니다. 일반 모드는 DB 출처 패널을 숨기고 검증되지 않은 모델 지식임을 안내합니다. 기술 오류를 일반 답변으로 숨기지 않습니다.
- 판례는 최대 3건, 비교는 해당 판례에 속한 근거 ID로 분리하고 법령 근거는 별도로 표시합니다. 숫자 유사도·유죄 확률·임의의 결론은 만들지 않습니다.
- 사용자 입력과 서버 원문을 `textContent`로 표시하고 원문 URL은 HTTP(S)만 허용합니다. 외부 원문은 `noopener noreferrer`로 열며 원문 내용이나 사용자의 진술을 법률적 사실로 인증하지 않습니다.
- 입력/결과는 메모리에만 둡니다. 결과↔상세 왕복은 유지하지만 새 사건 입력·취소·새로고침·페이지 이탈은 지웁니다. URL·localStorage·sessionStorage·쿠키에 입력을 저장하지 않으며 입력 로그도 남기지 않습니다.

## 파일별 역할

| 파일 | 역할 |
| --- | --- |
| index.html | 입력·결과·판례 상세·도움말의 의미 구조와 접근성 표식 |
| src/styles.css | 목업 기반 색상·카드·타이포그래피·데스크톱/모바일 배치 |
| src/app.js | 화면 상태·입력 검증·요청/취소·결과/상세 표시·자료 상태 조회·초기화 |
| src/api.js | 기존 동일 출처 API 호출과 안전한 오류/시간 초과 처리 |
| src/model.js | 글자 수·응답 계약·판례별 근거 연결·안전한 링크 변환 |
| tests/model-api.test.mjs | Node 표준 도구로 입력 경계·계약·API 오류/취소 검증 |
| tests/browser.cjs | 실제 로컬 백엔드 및 테스트 전용 성공 응답으로 화면/보안/상태 전환 검증 |
| tests/artifacts/ | 로컬 브라우저 검증 스크린샷과 결과 JSON, Git 제외 |

## 검증

단위 테스트는 별도 npm 패키지 없이 Node 기본 테스트 러너를 사용합니다. 이 프로젝트에서는 Node 26.13.0으로 확인했습니다.

```powershell
node --test frontend/tests/model-api.test.mjs
```

브라우저 테스트는 테스트 환경의 Playwright와 Edge를 사용합니다. 앱의 런타임 의존성에는 Playwright를 추가하지 않았습니다. 해당 패키지가 별도 테스트 환경에 있으면 서버 실행 후 아래와 같이 실행할 수 있습니다.

```powershell
# 선택: Playwright가 이미 설치된 테스트 환경에서
node frontend/tests/browser.cjs
# 패키지가 별도 경로에 있다면 PLAYWRIGHT_MODULE_PATH에 해당 모듈 폴더를 지정
```

`browser.cjs`는 유료 호출 없이 가로챈 테스트 응답과 실제 자료 상태 API로 7개 흐름을 점검합니다. `live-analysis.cjs`는 개인정보 없는 고정 입력으로 실제 OpenAI를 호출하므로 사용량이 발생합니다. 실연동 결과는 [분석 검증 기록](../docs/analysis-verification.md), 초기 화면 검증은 [Frontend 검증 기록](../docs/frontend-verification.md)에 구분했습니다.
