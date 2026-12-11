# 5단계-1/2 AI 업무 비서 대화·읽기 전용 조회 기반 완료 보고서

작성일: 2026-12-08
상태: 로컬 개발 환경 기준 구현 및 검증 완료

## 1. 완료 범위

이번 단계는 5단계 AI 업무 비서의 첫 안전 기반이다.

### 포함

- 5단계-1: 대화·메시지·도구 실행 이력 저장 모델, 대화 관리 API, 권한/워크스페이스 격리
- 5단계-1: AI 비서용 Provider 상태와 LLM 동시 추론 자원 관리 기반
- 5단계-2: 서버 고정 read-only tool registry와 B2B/B2C/공통 조회 도구
- 프론트엔드 `/app/ai-assistant` 화면, 메뉴 활성화, 도구 실행 결과 표시
- 실제 서버 E2E와 전체 회귀/보안 검사

### 명시적으로 제외

- 자연어 질의 의도 분류와 최종 자연어 답변 생성(5단계-3 이후)
- 업무 데이터 생성/수정/삭제 실행
- SQL 생성 또는 LLM의 DB 직접 접근
- pending action 생성/승인/실행 API
- 외부/유료 LLM API 사용

`assistant_pending_actions` 테이블은 향후 승인 흐름의 기반으로만 생성했으며, 현재 단계에서는 생성·실행 API가 없다.

## 2. Backend 구현

### DB/마이그레이션

Alembic revision `b1c2d3e4f5a6`으로 다음 테이블을 추가했다.

| 테이블 | 목적 |
|---|---|
| `assistant_conversations` | 사용자 소유 대화, 상태(active/archived), 최근 메시지 시각, 향후 요약 문맥 |
| `assistant_messages` | user/assistant/system/tool 메시지, Provider/모델/토큰/처리 시간/오류 코드 |
| `assistant_tool_runs` | read-only 도구 실행 입력·결과·상태·소요 시간의 감사 이력 |
| `assistant_pending_actions` | 향후 승인 기반 쓰기 작업의 상태와 멱등키 저장 기반(현재 미사용) |

`assistant_pending_actions`에는 `(workspace_id, idempotency_key)` unique 제약을 뒀다. dev.db는 `alembic upgrade head`로 `b1c2d3e4f5a6`까지 적용했고, 기존 데이터는 삭제하지 않았다.

### API

모든 assistant API는 JWT와 `X-Workspace-Id`가 필요하고 `ai_assistant` 모듈 활성화가 필요하다. 최소 역할은 viewer 읽기 기준이지만 쓰기 도구 자체는 존재하지 않는다.

| Method | Path | 설명 |
|---|---|---|
| GET | `/assistant/provider/status` | 로컬 Provider/모델/프롬프트 버전/문맥 제한/동시 추론 상태 |
| GET | `/assistant/tools` | 현재 워크스페이스 유형과 활성 모듈에 맞는 도구 목록 |
| POST | `/assistant/tools/execute` | 서버 고정 read-only 도구 실행 |
| GET | `/assistant/tool-runs` | 현재 사용자의 도구 실행 감사 이력 |
| POST | `/assistant/conversations` | 대화 생성 |
| GET | `/assistant/conversations` | 현재 사용자의 대화 목록 |
| GET | `/assistant/conversations/{id}` | 대화 상세 |
| PATCH | `/assistant/conversations/{id}` | 제목/상태 수정 |
| POST | `/assistant/conversations/{id}/archive` | 대화 보관 |
| POST | `/assistant/conversations/{id}/messages` | 사용자 메시지 저장 |
| GET | `/assistant/conversations/{id}/messages` | 메시지 목록 |

### 안전 정책

- LLM은 DB에 직접 접근하지 않는다.
- SQL, 테이블명, 임의 함수, 외부 URL, `workspace_id`를 사용자 입력으로 지정할 수 없다.
- 도구는 서버 코드의 registry에 등록된 read-only 함수만 실행한다.
- workspace는 서버 membership 컨텍스트에서 강제한다.
- 대화는 생성 사용자 소유이며 같은 기업 워크스페이스라도 자동 공유하지 않는다.
- 사용자 API는 role을 `system`/`tool`로 지정해도 서버가 `user`로 강제한다.
- 보관된 대화에는 메시지를 추가할 수 없다.
- 문서 조회 도구는 파일 원문/OCR 전체 텍스트가 아니라 메타데이터만 반환한다.

### 조회 도구

워크스페이스 유형과 활성 모듈에 따라 목록이 필터링된다. 비활성 모듈의 도구는 목록에서 제외되고 직접 실행도 차단된다.

- B2B: 매출 현황, 미수금, 매입 현황, 입고 현황, 상품·재고, 재고 변동 이력, 경비 현황, 거래처 활동
- B2C: 계좌·자산, 계좌별 거래, 수입·지출 요약, 소비 분석, 최근 거래, 일정·할 일, 문서 메타데이터 검색
- 공통: 워크스페이스 문맥, AI 문서 처리 현황, 검토 필요 문서, 등록 완료 문서, 처리 실패 문서

모든 결과는 envelope 형태로 `period`, `queried_at`, `filters`, `currency`, `aggregation_basis`, `total_count`, `returned_count`, `limited`, `empty`, `source_links`를 포함한다. 조회 조건과 제한을 숨기지 않는다.

### LLM 자원 관리

기존 설정 `llm_max_concurrent_jobs`를 실제 thread-safe 자원 관리자로 구현했다. 문서 분석의 실제 Provider 추론 구간은 이 slot 안에서 실행되며, DB 조회/OCR 검증 등 비추론 구간은 불필요하게 차단하지 않는다. Provider 상태 응답에는 최대 동시 추론 수, 실행 중 수, 대기 수가 포함된다.

## 3. Frontend 구현

`/app/ai-assistant` 화면을 추가하고 메뉴의 “준비 중” 상태를 실제 라우트로 전환했다.

화면 구성:

- 로컬 Provider/모델/연결 상태/프롬프트 버전/문맥 제한/동시 추론 상태 카드
- 자연어 최종 답변은 다음 단계라는 안내
- 대화 생성·선택·보관·복원·메모 저장 UI
- 활성 모듈 기준 조회 도구 선택
- 도구 입력 스키마 기반 입력 필드
- 실행 결과의 집계 기준·기간·건수·제한 여부·출처 링크·데이터 표 표시
- SQL/임의 함수/외부 URL 입력 불가 안내

`ai_assistant` 모듈이 비활성화되면 기존 모듈 가드가 접근을 차단한다.

## 4. 검증 결과

### Backend/DB

| 검증 | 결과 |
|---|---|
| `pytest tests/test_assistant.py` | 12 passed |
| `pytest tests/test_migrations.py tests/test_db.py` | 15 passed |
| backend 전체 회귀 `pytest` | **295 passed / 9 skipped / 2 deselected / 0 failed** |
| 실제 LLM `pytest -m real_llm` | **2 passed / 304 deselected / 0 failed** |

전체 회귀의 skip 9건은 기존 TiDB 실접속 테스트이며 로컬 TiDB 미설정으로 유지됐다. deselected 2건은 real_llm 마커 테스트이고 별도 실행에서 통과했다.

### 실제 서버 E2E

`backend/e2e_51_assistant.py`를 실제 uvicorn 서버와 dev.db에 대해 실행했다.

- 결과: **33/33 PASS**
- B2B 8종, B2C 7종, 공통 5종 조회 도구 실행 확인
- 도구 envelope 메타데이터 확인
- 대화 생성/메시지 저장/보관 차단/도구 실행 이력 연결 확인
- SQL 입력 차단, 임의 함수 차단, PERSONAL 워크스페이스의 B2B 도구 차단 확인
- 다른 워크스페이스 데이터 미노출 확인

E2E는 고유 suffix의 테스트 사용자·워크스페이스·조회용 업무 데이터를 추가했다. 기존 데이터 삭제나 dev.db 초기화는 수행하지 않았다.

### Frontend

| 검증 | 결과 |
|---|---|
| AI 비서/메뉴/레이아웃 대상 테스트 | 3 files / 26 tests passed |
| frontend 전체 Vitest | **12 files / 96 tests passed** |
| `npm run build` | PASS |
| `npm run lint` | 오류 0건 |

빌드에는 기존 단일 번들 크기 경고(500kB 초과)가 남아 있다. lint에는 기존 파일의 React 경고가 남아 있지만 신규 `AiAssistantPage.tsx`의 effect 경고는 선택값 파생 방식으로 제거했다.

### 실제 브라우저 확인

`localhost:5173`에서 기업 워크스페이스로 확인했다.

- 사이드 메뉴에 `AI 업무 비서`가 실제 `/app/ai-assistant` 링크로 표시됨
- 페이지에서 ollama/qwen3:4b Provider 상태와 조회 도구 UI가 렌더링됨
- 매출 현황 조회 실행 시 집계 기준, 조회 시각, 통화, 건수, 금액, 원본 매출 링크가 표시됨

참고: `127.0.0.1:5173`으로 접속하면 기존 CORS 설정(`http://localhost:5173`)과 달라 로그인 preflight가 거부된다. 이는 이번 구현 오류가 아니며 개발 환경에서는 `localhost` 주소를 사용해야 한다.

### 보안/의존성

| 검사 | 결과 |
|---|---|
| `pip check` | No broken requirements found |
| `pip-audit` | 알려진 취약점 0건 |
| `npm audit --omit=dev` | 취약점 0건 |
| `npm audit` | 취약점 0건 |

## 5. 남은 제한과 다음 단계

### 현재 제한

- 자연어 질의를 해석해 자동으로 도구를 선택하지 않는다.
- 조회 결과를 바탕으로 최종 자연어 답변을 생성하지 않는다.
- 쓰기 작업 제안, pending action 생성, 승인/거부/실행은 없다.
- 대화 요약 문맥은 모델에 필드만 있고 아직 생성/사용하지 않는다.
- 실제 모바일 기기, TiDB 실접속, 운영 HTTPS/도메인/백업/모니터링은 기존과 동일하게 미검증이다.

### 권장 다음 순서

1. 5단계-3 자연어 의도 분류와 도구 선택 정책 구현
2. 조회 결과 envelope를 근거로 한 최종 답변 생성 및 근거 링크 표시
3. 대화 문맥 길이 제한과 장기 요약 정책 구현
4. pending action 생성/승인/거부/실행 API와 멱등 실행 설계 확정
5. 쓰기 실행은 기존 업무 서비스만 호출하도록 연결하고 권한/모듈/스키마 재검증 추가
