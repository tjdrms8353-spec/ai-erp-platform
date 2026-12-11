# 5단계 AI 업무 비서 준비 문서

작성일: 2026-12-07
성격: 준비 문서 — 5단계 구현 시작 전 범위와 안전 경계 정리

## 1. 목표

5단계의 핵심은 자연어 질의에 대해 읽기 전용 조회를 수행하고, 쓰기 작업은 AI가 직접 실행하지 않고 사용자 승인 후 검증된 업무 서비스로만 실행하는 AI 업무 비서다.

로드맵상 최소 완료 조건:

1. “이번 달 매출은?” 질문에 현재 워크스페이스 데이터를 조회해 답변
2. “발주서 만들어줘” 요청이 `pending_actions` 승인 카드로 생성
3. 사용자 승인 후에만 매입 발주 초안 생성
4. 동일 승인/재시도의 중복 실행 방지

## 2. 현재 재사용 가능한 4단계 자산

- 로컬 LLM Provider 인터페이스: `app/services/llm/base.py`, `app/services/llm/ollama.py`
- 로컬 모델: Ollama `qwen3:4b`, 외부 API 비용 0원
- 구조화 출력 검증 경험: sv1 스키마와 evidence 검증
- 승인·실행 분리 경험: review 승인과 실제 업무 등록 분리
- 멱등성: `Idempotency-Key`와 서버 멱등 저장소
- 권한/워크스페이스 격리: JWT + `X-Workspace-Id` + 모듈 권한
- 감사 로그: AI 관련 상태 전이와 사용자 승인/등록 이력 기록
- 프롬프트 인젝션 방어 원칙: 문서/사용자 입력은 데이터로 취급하고 시스템 지시와 분리

## 3. 안전 경계(변경 불가 원칙)

1. LLM은 DB에 직접 접근하지 않는다.
2. LLM은 SQL, 테이블명, 임의 함수/엔드포인트를 생성하거나 실행하지 않는다.
3. 읽기 도구는 서버에 화이트리스트로 정의된 SELECT 전용 서비스만 사용한다.
4. 쓰기 요청은 즉시 실행하지 않고 `pending_actions`에만 저장한다.
5. 실제 실행은 사용자 승인 후 서버가 권한·워크스페이스·모듈·입력값을 다시 검증한다.
6. 실행은 기존 도메인 서비스만 호출한다. 예: 발주 생성은 문서 AI 전용 경로가 아니라 기존 purchases 서비스 규칙 사용
7. 멱등키가 없는 쓰기 실행은 허용하지 않는다.
8. 외부 LLM API는 사용하지 않는다. 유료/외부 모델 도입은 사용자의 별도 승인이 필요하다.

## 4. 제안 아키텍처

```text
사용자 자연어 입력
  → 의도 분류/도구 선택(로컬 LLM 또는 규칙 기반 fallback)
  → 읽기 전용 도구 실행(SELECT 전용)
  → 답변 생성(근거 데이터와 조회 시점 표시)
  또는
  → 쓰기 작업 초안 생성
  → pending_actions 저장(미실행)
  → 사용자 승인/거부
  → 실행 전 권한·워크스페이스·모듈·스키마 재검증
  → 기존 도메인 서비스 호출
  → 실행 결과/감사 로그 기록
```

## 5. 필요한 서버 모델(예정)

구현 전 확정 필요한 최소 모델:

### `ai_runs`

- 입력 메시지, 의도, 도구 호출 요약, 출력 요약
- Provider, 모델, 토큰/비용, 상태, 오류 코드
- 원시 프롬프트/응답은 민감정보 가능성이 있어 저장 범위를 제한

### `pending_actions`

- 워크스페이스, 생성자, 승인자
- action_type(서버 화이트리스트)
- payload(JSON 스키마 검증 대상)
- 상태: `pending`, `approved`, `rejected`, `executing`, `executed`, `failed`, `cancelled`
- idempotency_key unique
- 실행 결과 record type/id와 오류 정보

## 6. 읽기 전용 도구 MVP 후보

워크스페이스 유형에 따라 사용 가능 도구를 제한한다.

- `get_monthly_sales_summary(from,to)` — COMPANY/SOLE_PROPRIETOR
- `get_receivables_summary()` — COMPANY/SOLE_PROPRIETOR
- `get_monthly_expense_summary(from,to)` — COMPANY/SOLE_PROPRIETOR
- `get_personal_monthly_summary(month)` — PERSONAL
- `get_low_stock_items(limit)` — COMPANY/SOLE_PROPRIETOR
- `get_pending_reviews(limit)` — 공통 AI 문서 모듈

모든 도구는 workspace_id를 서버 컨텍스트에서 강제하고, LLM이 workspace_id를 임의 지정하지 못하게 한다.

## 7. 쓰기 action MVP 후보

- `create_purchase_order_draft` — 발주 초안 생성
- (후보) `create_sale_quote_draft` — 매출 견적 초안 생성
- (후보) `create_expense_draft` — 경비 초안 생성

MVP에서는 발주 초안 1종만 완성하고, 나머지는 구조 검증 후 확장한다.

## 8. 프롬프트/스키마 전략

- 시스템 프롬프트와 사용자 데이터를 명확히 분리
- 도구 선택 결과는 JSON schema로 검증
- 허용되지 않은 action_type/tool_name은 실행 전 차단
- 모르는 값은 null로 두고 추측 금지
- 쓰기 payload도 LLM 원문을 신뢰하지 않고 서버 스키마/도메인 검증을 통과해야 함
- 로컬 qwen3:4b의 출력이 불안정하면 의도 분류는 규칙 기반 fallback을 우선 구현하고 LLM은 보조로 사용

## 9. 프론트엔드 MVP

`/app/ai-assistant`의 “준비 중” 메뉴를 실제 화면으로 전환하는 방향:

- 채팅 메시지 목록/입력
- 읽기 응답 카드(근거 조회 시점 포함)
- 쓰기 제안 카드: 영향 미리보기, 승인/거부 버튼
- 승인 후 실행 상태 폴링
- 실패 시 안전한 재시도와 중복 방지 안내
- viewer는 조회성 질의만 가능하고 쓰기 승인 불가

## 10. 테스트 기준

### Backend pytest

- 허용 도구만 호출되고 SQL/테이블 임의 지정 불가
- workspace 격리: 타 워크스페이스 데이터 조회 불가
- viewer 쓰기 승인 차단
- pending_actions 승인 전 실행 없음
- 승인 후 실행 성공 시 도메인 row 생성
- 멱등 재시도 중복 생성 없음
- 장애 시 executing에 갇히지 않고 failed 기록

### Frontend vitest

- 채팅 UI와 승인 카드 렌더링
- 승인 확인 모달 접근성(4단계-7 공통 Modal 재사용)
- 승인 버튼 중복 클릭 방지
- 쓰기 실행 완료 후 관련 캐시 무효화

### 실서버 검증

- “이번 달 매출은?” 응답 확인
- 발주서 생성 요청 → pending → 승인 → purchase draft 생성
- 재시도/새로고침 후에도 중복 생성 없음

## 11. 미결정 사항

- 의도 분류를 LLM 중심으로 할지, 규칙 기반 router + LLM 보조로 할지
- `ai_runs`에 원시 입력/출력을 어느 수준까지 저장할지
- 도구별 최소 역할(member/viewer) 매트릭스
- 발주 초안 생성 시 필요한 최소 품목/거래처 입력 UX
- 보고서 생성 기능을 5단계 MVP에 포함할지, 6단계로 미룰지

## 12. 5단계 착수 전 확인 조건

- 4단계-7 최종 회귀 결과가 문서화되어 있어야 한다.
- 로컬 Ollama의 실제 응답 성능과 불안정성이 측정돼 있어야 한다.
- 외부 LLM API 키와 유료 비용은 사용하지 않는다.
- `pending_actions` 모델/마이그레이션 설계를 먼저 사용자와 확인한다.
## 13. 5단계-1/2 구현 상태(2026-12-08)

### 구현 완료

- 대화/메시지/도구 실행 이력 모델과 마이그레이션 `b1c2d3e4f5a6` 적용
- 대화 관리 API와 사용자 메시지 저장 API, owner+workspace 격리, 보관 대화 메시지 추가 차단
- 서버 고정 read-only tool registry, 입력/출력 스키마, 도구 실행 감사 이력
- B2B/B2C/공통 조회 도구와 envelope 메타데이터(집계 기준·기간·건수·제한 여부·출처)
- LLM 동시 추론 자원 관리 및 Provider 상태 관측값
- `/app/ai-assistant` 화면과 메뉴 활성화

### 설계 원칙 적용 상태

- LLM의 DB 직접 접근 없음: 유지
- SQL/테이블/임의 함수 생성·실행 없음: 유지
- 쓰기 작업 즉시 실행 없음: 유지
- `assistant_pending_actions` 테이블은 생성됐지만 생성/승인/실행 API는 아직 없음: 의도된 제한
- 외부/유료 LLM API 사용 없음: 유지

### 다음 미착수 범위

- 자연어 의도 분류와 최종 자연어 답변 생성
- 장기 대화 요약 문맥 생성/사용
- pending action 생성·승인·거부·실행과 멱등 실행
- 쓰기 작업의 기존 업무 서비스 연결 및 승인 UX

상세 구현/검증 결과는 `STAGE5_STEP1_2_COMPLETION_REPORT.md`를 따른다.
