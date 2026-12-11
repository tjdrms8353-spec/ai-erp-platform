# AI 업무 비서 조회 도구 레지스트리 가이드

작성일: 2026-12-08
상태: 5단계-3 기준 실제 구현 반영

## 1. 개요

`backend/app/services/assistant/tools.py`의 서버 고정 read-only tool registry. AI 비서가 업무 데이터를 조회하는 유일한 경로다. LLM은 SQL·테이블·함수를 생성하지 못하고 이 목록의 도구 코드만 선택할 수 있다.

## 2. 도구 목록(20종)

### B2B(COMPANY/SOLE_PROPRIETOR) 8종

| 코드 | 설명 | 주요 입력 |
|---|---|---|
| b2b_sales_overview | 매출 집계·내역(견적/확정 구분) | period |
| b2b_receivables_overview | 수금·미수금 집계 | period |
| b2b_purchase_overview | 매입·발주 집계 | period |
| b2b_receiving_status | 입고 현황(미입고 포함) | period |
| b2b_product_inventory_search | 재고 상품 검색·현재고 | query, low_stock |
| b2b_inventory_movements | 재고 변동 이력 | period |
| b2b_expense_overview | 경비 지출 집계 | period |
| b2b_customer_directory | 거래처 목록·검색 | query |

### B2C(PERSONAL) 7종

| 코드 | 설명 |
|---|---|
| b2c_account_overview | 계좌 목록·은행/현금 자산·카드 부채 분리 |
| b2c_account_transactions | 계좌별 또는 전체 거래 내역 |
| b2c_finance_summary | 기간 수입/지출/순수입·월별 추이·전월 대비 |
| b2c_spending_analysis | 카테고리별 소비 집계·최대 지출 카테고리 |
| b2c_recent_transactions | 최근 수입·지출 거래 내역 |
| b2c_schedule_todo_overview | 일정·할 일(미완료/기한 초과 포함) |
| b2c_document_search | 문서 제목/유형/태그 메타데이터 검색 |

### 공통 5종

| 코드 | 설명 |
|---|---|
| common_workspace_context | 현재 워크스페이스·사용자 역할·활성 모듈 |
| common_ai_document_status | 최근 AI 문서 처리 현황·상태별 집계 |
| common_review_needed_documents | 검토 대기/검증/수정 필요 문서 목록 |
| common_registered_documents | 업무 등록 완료된 문서 이력 |
| common_failed_documents | 반려/등록 실패/취소 문서 목록 |

## 3. 안전 규칙

- 모든 도구는 SELECT 전용이며 실행 후 세션 rollback으로 read-only 위반을 차단한다.
- 입력에 `sql`/`table`/`function`/`url`/`workspace_id` 키가 있으면 TOOL_INPUT_FORBIDDEN으로 거부한다.
- workspace는 인증 membership 컨텍스트에서만 결정한다.
- 워크스페이스 유형 불일치·비활성 모듈·권한 부족 시 TOOL_FORBIDDEN.
- 결과 envelope는 집계 기준(`aggregation_basis`), 기간, 건수, 제한 여부(`limited`), 출처 링크(`source_links`, 서버 생성 `/app` 내부 경로만)를 포함한다.
- 모든 실행은 `assistant_tool_runs`에 감사 이력으로 남는다.

## 4. 자연어 자동 선택(5단계-3)

- `intent.py`가 현재 사용자에게 허용된 도구 목록만 프롬프트에 제공하고 LLM이 코드를 선택한다.
- 서버 `_sanitize`가 허용 목록 외 코드를 제거하고, 실행 시 `execute_tool`이 권한·모듈·스키마를 다시 검증한다.
- 요청당 최대 4개, 중복 코드 1회, 순차 실행(동일 스레드 전용 세션 — SQLAlchemy 세션 병렬 공유 금지).

## 5. 신규 도구 추가 절차

1. `tools.py`에 `ToolSpec`(코드/설명/입력 스키마/워크스페이스 유형/필요 모듈/핸들러)을 등록한다.
2. 핸들러는 기존 조회 쿼리를 재사용하고 envelope 형식으로 반환한다.
3. 권한·격리·금지 키 테스트를 `tests/test_assistant*.py`에 추가한다.
4. 이 문서와 `eval/assistant_questions.py` 평가 범위를 갱신한다.

쓰기 도구는 이 registry에 추가하지 않는다 — 5단계-4에서 별도 허용 목록으로 분리한다.

## 5단계-4 쓰기 도구 허용 목록(조회 registry와 완전 분리)

조회 도구(read-only)와 달리 업무 실행 '제안'용 쓰기 도구는 별도 registry(`write_tools.py`)에 등록한다.
registry 자체는 제안 데이터 생성·검증·미리보기만 정의하며, 실제 실행은 5단계-5의 `execution.py`에 있는 서버 고정 어댑터가 담당한다. LLM이나 클라이언트가 실행 함수·SQL·테이블을 지정할 수는 없다.

| 코드 | 대상 워크스페이스 | 모듈 | 위험 | 설명 |
|---|---|---|---|---|
| b2b_create_customer | COMPANY/SOLE_PROPRIETOR | customers | low | 거래처 등록 제안 |
| b2b_create_product | COMPANY/SOLE_PROPRIETOR | products | low | 상품 등록 제안 |
| b2b_create_expense | COMPANY/SOLE_PROPRIETOR | expenses | medium | 기업 경비 등록 제안 |
| b2b_create_purchase_draft | COMPANY/SOLE_PROPRIETOR | purchases | medium | 매입 발주 초안 제안(입고·재고 변동 없음) |
| b2b_create_sale_quote | COMPANY/SOLE_PROPRIETOR | sales | medium | 매출 견적 초안 제안(출고·수금 없음) |
| b2c_create_income | PERSONAL | transactions | medium | 개인 수입 등록 제안 |
| b2c_create_expense | PERSONAL | transactions | medium | 개인 지출 등록 제안 |
| b2c_create_schedule | PERSONAL | schedules | low | 일정 등록 제안 |
| b2c_create_todo | PERSONAL | todos | low | 할 일 등록 제안 |

공통 규칙:
- 입력은 Pydantic 스키마(extra=forbid) — 형식·범위 검증. 비즈니스 필수값 누락은 오류가 아니라 확인 요청(needs_info)이다.
- 금지 키: sql/table/function/url/workspace_id/user_id/db — 포함 시 422 거부.
- 금액·수량 계산은 서버만 수행(Decimal, 부가세 10% — 기존 매출·매입 서비스와 동일 정책).
- 엔티티(거래처·상품·계좌·카테고리)는 이름으로 전달하고 서버가 워크스페이스 범위에서 해석한다 — 정확 일치 1건만 확정, 복수·부분 일치는 임의 선택하지 않는다.
- 고위험 업무(입출고·재고 조정·수금·삭제·권한·송금·결제·잔액 직접 변경·대량 작업)는 등록하지 않는다.
