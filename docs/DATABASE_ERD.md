# DATABASE_ERD

> 최종 갱신: 2026-11-24 (1단계-3 설계 수정 반영)
> 공통 규칙: 모든 업무 테이블은 `workspace_id` FK(NOT NULL) + `created_at`/`updated_at`/`deleted_at`(soft delete) 포함.
> MySQL/TiDB 기준 InnoDB, utf8mb4. 금액은 `DECIMAL(15,2)`, 수량은 `DECIMAL(15,3)`, 날짜 `DATE/DATETIME`, 통화는 KRW 기본.

## 0. 공통 원칙

- **워크스페이스 격리**: 모든 업무 데이터는 `workspace_id`로 격리. 다른 워크스페이스 리소스를 참조하는 FK는 허용하지 않음(애플리케이션 계층에서 검증, 가능하면 복합 FK `(workspace_id, id)` 참조로 DB 수준 방어).
- **역할 체계**: `owner / admin / member / viewer` 4종으로 통일. `owner`는 memberships.role로도 표현 가능(워크스페이스 생성자에게 자동 부여).
- **금액/통화**: MVP는 KRW 단일. 금액 컬럼에 `currency CHAR(3) DEFAULT 'KRW'` 포함(향후 다통화 대비, 선택적).
- **문서→도메인 반영**: AI/문서는 `document_types`의 사전 정의된 `field_mapping`과 승인 서비스(registry)를 통해서만 도메인 테이블에 기록. AI가 임의 테이블/SQL을 지정할 수 없음.
- **재고 무결성**: `inventory.quantity >= 0` 강제(서비스 계층 + DB CHECK 제약, TiDB 호환 확인). 모든 재고 변동은 `inventory_movements`에 기록하고 동일 트랜잭션 내 처리. 출고/차감은 멱등키로 중복 방지.

## 1. 계정/워크스페이스 영역

```
users
  id PK
  email UK, password_hash, display_name
  status(active/invited), created_at, updated_at
  -- 비밀번호 변경/재설정: password_changed_at, reset_token_hash, reset_token_expires_at

workspaces
  id PK
  name, type(PERSONAL / SOLE_PROPRIETOR / COMPANY)
  industry, purpose           -- 업종, 사용 목적
  settings JSON               -- 대시보드 구성, 테마 등
  owner_id FK -> users        -- 생성자(최초 owner)
  created_at

memberships
  id PK
  workspace_id FK -> workspaces
  user_id FK -> users
  role(owner / admin / member / viewer)   -- 4종 통일
  UNIQUE(workspace_id, user_id)

module_settings
  id PK
  workspace_id FK
  module_code, enabled BOOL, config JSON
  UNIQUE(workspace_id, module_code)
```

## 2. AI/문서 영역

```
document_types          -- 문서 유형 마스터(확장 가능)
  id PK, code UK (RECEIPT, STATEMENT, PURCHASE_ORDER, ...)
  name
  extraction_schema JSON        -- LLM 추출 결과 스키마
  target_module_code            -- 반영 대상 모듈
  field_mapping JSON            -- 추출 필드 → 도메인 테이블/서비스 매핑 규칙
                                 -- 예: {"total_amount": "sales.total_amount", "items": "sales_items"}
                                 -- 승인 서비스가 이 매핑만 해석. 임의 SQL/테이블 지정 불가

target_registry (코드 상수/설정) -- field_mapping이 가리킬 수 있는 허용 도메인 서비스 목록
                                 -- 문서 유형별 허용 target은 코드로 관리(화이트리스트)

uploaded_files
  id PK, workspace_id FK
  original_name, storage_path, mime_type, size
  sha256, status
  -- sha256 + (workspace_id, original_name) 조합으로 중복 보조 감지

documents               -- 분석된 문서(검토 대기 포함)
  id PK, workspace_id FK
  file_id FK -> uploaded_files
  doc_type_id FK -> document_types
  extracted_data JSON, validation JSON (필드별 검증 결과)
  confidence FLOAT
  status(draft / analyzing / review / approved / rejected / registered / error)
    -- 전이 규칙: draft→analyzing→review→(approved→registered | rejected)
    -- error는 재시도 가능(draft로 복귀 또는 재분석)
  duplicate_of_id FK -> documents NULL
  approved_by FK -> users, reviewed_at
  rejection_reason TEXT NULL

document_types (구현됨, 4단계-4)
  id PK, workspace_id FK NULL(시스템 기본) / 값 있으면 워크스페이스 커스텀
  code, name, workspace_types JSON, target_candidates JSON
  required_fields/optional_fields/field_mapping/validation_rules JSON
  is_system, is_active, version — UNIQUE(workspace_id, code, version)

mapping_jobs (구현됨, 4단계-4)  -- 매핑 후보 데이터. 실제 업무 테이블에 쓰지 않음
  id PK, workspace_id FK, uploaded_file_id FK, ai_analysis_id FK, requester_id FK
  status(pending/processing/completed/review/failed/validated)  -- validated는 승인 아님
  doc_type_code, target_code NULL, direction NULL(purchase/sale/unknown), doc_type_version
  mapped_data/candidates/validation/duplicates JSON, warnings/errors JSON
  remap_of_id FK NULL(재매핑 이력), mapping_key(재사용 키)

ai_runs                 -- AI 실행 이력/비용 추적
  id PK, workspace_id FK, user_id FK
  run_type(analysis/chat/draft), document_id FK NULL, pending_action_id FK NULL
  input_ref, output JSON
  model, tokens_in, tokens_out, status, error
  created_at
```

## 3. B2B ERP 영역

```
customers               -- 거래처 (매출 고객 + 매입 공급처 겸용)
  id PK, workspace_id FK
  name, type(corp/individual), biz_no, ceo, email, phone
  address, memo, is_active

products                -- 상품
  id PK, workspace_id FK
  sku UK(ws), name, category, unit, price, cost
  safety_stock INT

inventory               -- 재고 (product별 location별 1행)
  id PK, workspace_id FK, product_id FK
  quantity DECIMAL(15,3) CHECK(quantity >= 0), location
  updated_at
  UNIQUE(workspace_id, product_id, location)

inventory_movements     -- 입출고 이력(감사/재고 정합성)
  id PK, workspace_id FK, product_id FK
  movement_type(in/out/adjust), qty, ref_type, ref_id, moved_at, by_user FK
  idempotency_key UK     -- 중복 차감/입고 방지 (동일 키 재처리 시 무시)
  -- 정합성 규칙: movements 합계 == inventory.quantity (주기적 검증 배치/관리자 조회)

sales                   -- 매출/견적 + 수금 관리
  id PK, workspace_id FK, customer_id FK
  doc_no UK(ws), issue_date, due_date
  status(quote / issued / partially_paid / paid / cancelled)
  total_amount DECIMAL(15,2), currency CHAR(3) DEFAULT 'KRW'
  paid_amount DECIMAL(15,2) DEFAULT 0       -- 누적 수금액
  receivable_amount DECIMAL(15,2)           -- 미수금 = total - paid (생성 시 계산/갱신)
  memo, created_by FK

sales_payments          -- 매출 수금 내역(부분 입금 지원)
  id PK, workspace_id FK, sale_id FK
  paid_date, amount DECIMAL(15,2), method, memo
  -- 등록 시 sales.paid_amount 누적 + receivable 재계산 + status 전이(partially_paid/paid)

sales_items             -- 매출/견적 품목
  id PK, sale_id FK, product_id FK NULL
  description, qty DECIMAL(15,3), unit_price DECIMAL(15,2), amount DECIMAL(15,2)

purchases               -- 매입/발주 + 부분 입고
  id PK, workspace_id FK, customer_id FK(공급처)
  doc_no UK(ws), order_date, expected_date(입고 예정일)
  status(draft / ordered / partially_received / received / cancelled)
    -- draft→ordered(발주 확정)→입고 시 partially_received→received
  supply_amount·tax_amount·total_amount DECIMAL(15,2), currency CHAR(3) DEFAULT 'KRW'

purchase_items          -- 매입 품목
  id PK, purchase_id FK, product_id FK NULL
  description, qty DECIMAL(15,3), unit_price DECIMAL(15,2), amount DECIMAL(15,2)
  received_qty DECIMAL(15,3) DEFAULT 0       -- 누적 입고 수량(부분 입고)

purchase_receipts       -- 입고 내역(부분 입고 시마다 기록)
  id PK, workspace_id FK, purchase_id FK
  received_date, items JSON 또는 별도 receipt_items
  -- 입고 확정 시 inventory_movements(in) + inventory.quantity 증가를 동일 트랜잭션으로 처리

expenses                -- 경비/지출
  id PK, workspace_id FK, category_id FK
  expense_date, amount DECIMAL(15,2), currency CHAR(3) DEFAULT 'KRW'
  payee, payment_method, memo
  receipt_document_id FK -> documents NULL

expense_categories      -- 경비 분류
  id PK, workspace_id FK NULL(시스템 기본+사용자 정의)
  name, is_system
```

## 4. B2C 개인 영역 (workspace.type=PERSONAL일 때만 활성)

```
personal_accounts       -- 개인 계좌/자산
  id PK, workspace_id FK, name, type(cash/bank/card)
  balance DECIMAL(15,2) -- 거래 등록 시 서비스 계층에서 자동 갱신(음수 허용 여부는 정책 결정, 기본 허용하되 표시)

personal_transactions   -- 개인 수입·지출
  id PK, workspace_id FK, account_id FK
  txn_date, type(income/expense), category, amount DECIMAL(15,2)
  memo, document_id FK -> documents NULL
  -- 등록 시 personal_accounts.balance 자동 갱신(동일 트랜잭션)

personal_categories     -- 개인 분류
  id PK, workspace_id FK, name, type(income/expense)

personal_documents      -- 개인 문서 보관
  id PK, workspace_id FK, file_id FK -> uploaded_files
  title, doc_category, tags JSON, expires_at

personal_schedules      -- 일정
  id PK, workspace_id FK, title, start_at, end_at, all_day
  repeat_rule JSON NULL, memo          -- 반복 규칙은 부가 기능(축소 시 단순 일정만)

personal_todos          -- 할 일
  id PK, workspace_id FK, title, due_date, status, priority
```

> 설계 메모: B2B `expenses/sales/purchases`와 B2C `personal_transactions`는 목적·필드가 다르므로 별도 테이블로 두고, **공통 문서/파일/AI 계층을 공유**한다.
> 개인사업자는 B2B 워크스페이스(SOLE_PROPRIETOR)에서 ERP를 사용하고, 개인 생활 관리는 별도 PERSONAL 워크스페이스에서 수행한다(데이터 자동 이관 없음).

## 5. 공통/보조

```
audit_logs              -- 감사 로그
  id PK, workspace_id FK NULL(시스템 행위)
  user_id FK NULL, action, entity_type, entity_id
  summary JSON, ip, created_at

pending_actions         -- AI가 제안한 변경(승인 대기)
  id PK, workspace_id FK, user_id FK
  action_type, payload JSON, status(pending/approved/rejected/executed/failed)
  approved_by FK, executed_at, result JSON, error TEXT
  idempotency_key UK     -- 동일 요청 중복 실행 방지(멱등성)
  -- 실행 시 해당 도메인 서비스의 권한·검증 로직을 그대로 통과해야 함

invitations             -- 직원 초대(만료형 초대 링크)
  id PK, workspace_id FK, email, role
  token UK, expires_at, status(pending/accepted/expired/revoked)
  -- 수락 시 사용자 가입/로그인 후 memberships 생성. 만료·취소 가능.

notifications           -- 알림 센터(재고 부족, 미수금, 문서 검토 대기 등)
  id PK, workspace_id FK, user_id FK NULL(워크스페이스 공통)
  type, title, body, link, is_read BOOL, created_at
```

## 6. 인덱스/무결성 원칙

- `(workspace_id, ...)` 복합 인덱스를 모든 조회 패턴에 맞게 구성
- `doc_no`는 워크스페이스 내 유일: `UNIQUE(workspace_id, doc_no)`
- 금액은 `DECIMAL(15,2)`, 수량 `DECIMAL(15,3)`, 날짜 `DATE/DATETIME`, 통화 KRW 기본
- 외래키 `ON DELETE RESTRICT`(업무 데이터) / soft delete 권장
- **음수 재고**: `inventory.quantity CHECK(quantity >= 0)` + 서비스 계층 사전 검증 이중 방어 (TiDB CHECK 제약 지원 여부 2단계에서 검증, 미지원 시 서비스 계층만 + 정기 정합성 검사)
- **재고 정합성**: `inventory_movements`와 `inventory.quantity`의 일치 여부를 주기적/온디맨드 검증하는 관리자 조회 또는 배치 검토
- **트랜잭션 경계**: 매출 수금 등록, 발주 입고 확정, 문서 승인→도메인 반영, 개인 거래 등록 등 다중 테이블 변경은 단일 DB 트랜잭션으로 처리

## 7. 마이그레이션 전략 (Alembic 관리 규칙)

- Alembic으로 모든 스키마 변경 버전 관리
- 모듈별 마이그레이션 파일 분리(`versions/core/`, `versions/b2b/`, `versions/b2c/`, `versions/ai/`)
- **담당자 관리**: Alembic 마이그레이션 파일은 개발자 A만 작성(단독 소유). 개발자 B는 API 스펙 문서로 작업하고 스키마 변경 요청 시 A에게 요청
- 마이그레이션 파일명에 영역 prefix 부여(예: `b2b_001_add_sales_payments.py`)하여 충돌·추적 용이
- 초기 시드: 기본 expense_categories, document_types(+field_mapping), 시스템 역할 정의


## 3단계-5C 스키마 보완 (마이그레이션 b2b_5c01a8e2f3d4)
- customers.relation VARCHAR NULL — customer/supplier/both (미지정 NULL=호환)
- products.is_active BOOL, products.description TEXT, products.track_inventory BOOL
- expenses.customer_id INT NULL FK→customers + 인덱스
- inventory_movements.idempotency_key 전역 UNIQUE(기존)


---

## 구현 상태 갱신(4단계-1)

`uploaded_files` 테이블 **구현 완료**(Alembic `c4f1a2b3d4e5`):

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | 자동 증가 |
| workspace_id | FK→workspaces | 워크스페이스 격리(인덱스) |
| uploader_id | FK→users | 업로드 수행자 추적 |
| original_name | String(255) | 표시용 원본 파일명 — 저장 경로에 사용 금지 |
| storage_key | String(64) UNIQUE | 서버 생성 UUID — 저장소 내 실제 식별자 |
| storage_backend | String(20) | 저장소 유형(local, 향후 외부 저장소 확장) |
| mime_type | String(100) | 시그니처 검증된 실제 MIME |
| extension | String(10) | 소문자 확장자(pdf/jpg/jpeg/png) |
| size | BigInteger | 실제 저장 바이트 수 |
| sha256 | String(64) | SHA-256 해시(인덱스) |
| status | String(20) | ready(기본) — OCR 처리 상태는 4단계-2에서 확장 |
| created_at / updated_at / deleted_at | TimestampMixin | 소프트 삭제 포함 |

복합 인덱스: `(workspace_id, sha256)` 중복 검사용, `(workspace_id, created_at)` 목록용.
`personal_documents.file_id`에 FK→uploaded_files 추가 완료(SQLite batch mode). 기존 데이터 보존 — 기존 row는 file_id NULL.
파일 메타데이터(uploaded_files)와 AI 분석 결과(4단계-2 이후 documents/document_types (구현됨, 4단계-4)
  id PK, workspace_id FK NULL(시스템 기본) / 값 있으면 워크스페이스 커스텀
  code, name, workspace_types JSON, target_candidates JSON
  required_fields/optional_fields/field_mapping/validation_rules JSON
  is_system, is_active, version — UNIQUE(workspace_id, code, version)

mapping_jobs (구현됨, 4단계-4)  -- 매핑 후보 데이터. 실제 업무 테이블에 쓰지 않음
  id PK, workspace_id FK, uploaded_file_id FK, ai_analysis_id FK, requester_id FK
  status(pending/processing/completed/review/failed/validated)  -- validated는 승인 아님
  doc_type_code, target_code NULL, direction NULL(purchase/sale/unknown), doc_type_version
  mapped_data/candidates/validation/duplicates JSON, warnings/errors JSON
  remap_of_id FK NULL(재매핑 이력), mapping_key(재사용 키)

ai_runs 계열)는 분리 — 이번 작업에서 AI 모델 미생성.


### ocr_jobs(4단계-2 구현 완료, Alembic d5e2b3c4a6f7)

workspace_id·uploaded_file_id·requester_id FK 격리. status/엔진/버전/언어/settings_key/페이지별 결과 JSON/신뢰도/재시도/소요시간. 파일 원본과 추출 결과 분리, LLM 재사용 설계. 인덱스: (uploaded_file_id, settings_key), (workspace_id, created_at), status.


### ai_analyses(4단계-3 구현 완료, Alembic e6f3a4b5c7d8)

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | 자동 증가 |
| workspace_id / uploaded_file_id / ocr_job_id / requester_id | FK | 워크스페이스 격리, 원본 파일·OCR 결과·요청자 참조 |
| status | String(20) | pending/processing/completed/review/failed |
| provider/model/model_version | String | 실행 Provider와 모델 식별 |
| prompt_version/schema_version | String | 재사용 키 구성 요소(pv1/sv1) |
| is_real_llm | Boolean | rules/mock은 항상 false, 실제 LLM과 구분 |
| analysis_key | String(200) | OCR 작업+Provider+모델+프롬프트+스키마 기반 재사용 키 |
| doc_type/doc_type_candidates | String/JSON | 문서 유형 9종 및 후보 |
| extracted/evidence/warnings | JSON | sv1 구조화 결과·원문 근거·경고 |
| needs_review/review_reason | Boolean/String | 사용자 검토 필요 여부와 사유 |
| input_tokens/output_tokens/cost_krw/cost_estimated | Integer/Float/Boolean | 토큰·비용. 실제 비용과 추정 비용 구분 |
| error_code/error_detail/retry_count/elapsed_ms/finished_at | 혼합 | 실패·재시도·성능 추적 |
| created_at/updated_at/deleted_at | TimestampMixin | 소프트 삭제 포함 |

인덱스: `(uploaded_file_id, analysis_key)`, `(workspace_id, created_at)`, `status`, `workspace_id`.
OCR 원문은 중복 저장하지 않고 `ocr_job_id`로 참조한다. 업무 테이블 FK는 의도적으로 없으며 4단계-4 승인/매핑 전 자동 등록하지 않는다.


---

## review_jobs (4단계-5)

검토·수정·승인·등록 레코드. 원본 ai_analyses/mapping_jobs는 수정하지 않고 사용자 검토 데이터를 별도 버전으로 관리.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | INTEGER PK | |
| workspace_id | INTEGER FK→workspaces | 격리 범위 |
| uploaded_file_id | INTEGER FK→uploaded_files | 원본 증빙 |
| ai_analysis_id | INTEGER FK→ai_analyses | 분석 근거 |
| mapping_job_id | INTEGER FK→mapping_jobs UNIQUE | 매핑당 검토 1건 |
| requester_id | INTEGER FK→users | 검토 요청자 |
| status | VARCHAR(20) | pending/validated/needs_edit/approved/rejected/registering/registered/register_failed/cancelled |
| doc_type_code / target_code / direction | VARCHAR | 문서 유형·등록 대상·방향 |
| edited_data | JSON | 사용자 수정 최종 데이터(원본과 분리) |
| edit_history | JSON | 수정 이력(field/before/after/user/at/reason) |
| version | INTEGER | 낙관적 잠금 |
| validation / warnings | JSON | 최신 재검증 결과 |
| reviewer_id / approver_id | INTEGER FK→users | 검토·승인자 |
| approved_at / approved_version / approved_hash | - | 승인 시점·버전·데이터 해시(변경 감지) |
| reject_reason | VARCHAR(500) | 반려 사유 |
| registered_record_type / registered_record_id | - | 실제 업무 레코드 연결(공통 참조 구조 — 업무 테이블에 AI 컬럼 추가 없음) |
| registered_at / registered_payload | - | 등록 시각·실제 등록 데이터 |
| idempotency_key | VARCHAR(80) | 등록 멱등키 |
| register_error_code / detail / register_attempts | - | 실패 진단·재시도 |
| created_at / updated_at / deleted_at | DATETIME | TimestampMixin |

인덱스: (workspace_id, created_at), (workspace_id, status), idempotency_key
## 5단계-1/2 AI 업무 비서 테이블(2026-12-08, revision b1c2d3e4f5a6)

공통 규칙은 기존과 같이 `workspace_id` FK를 사용한다. 다만 대화와 실행 이력은 생성 사용자 소유이며 같은 기업 워크스페이스라도 자동 공유되지 않는다.

### `assistant_conversations`

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | bigint/int PK | 대화 ID |
| workspace_id | FK workspaces.id NOT NULL | 소속 워크스페이스 |
| user_id | FK users.id NOT NULL | 대화 소유 사용자 |
| title | varchar(200) | 대화 제목 |
| status | varchar(20) | active/archived |
| last_message_at | datetime NULL | 마지막 메시지 시각 |
| context_summary | varchar(2000) NULL | 향후 장기 요약 문맥(5단계-3 이후) |
| created_at/updated_at | datetime | 공통 감사 시각 |

Index: `(workspace_id, user_id, last_message_at)`

### `assistant_messages`

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | 메시지 ID |
| conversation_id | FK assistant_conversations.id NOT NULL | 소속 대화 |
| workspace_id | FK workspaces.id NOT NULL | 워크스페이스 격리 |
| user_id | FK users.id NULL | 사용자 메시지 작성자(assistant/system/tool은 NULL 가능) |
| role | varchar(20) | user/assistant/system/tool |
| content | varchar(4000) | 메시지 본문 |
| status | varchar(20) | pending/processing/querying/answering/completed/needs_clarification/failed/interrupted/cancelled |
| provider/model/prompt_version | varchar NULL | 생성 Provider 정보 |
| input_tokens/output_tokens/processing_ms | int NULL | 추론 관측값 |
| error_code | varchar(40) NULL | 실패 코드 |
| meta_json | JSON NULL | 5단계-3 추가 — 의도 유형, 실제 LLM 추론 여부, 실행 도구·tool_run id·기간·출처 링크, answer_fallback 여부 |

Index: `(conversation_id, created_at)`, `(workspace_id, created_at)`

### `assistant_tool_runs`

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | 실행 이력 ID |
| conversation_id/message_id | FK NULL | 연결된 대화/메시지 |
| workspace_id/user_id | FK NOT NULL | 실행 컨텍스트 |
| tool_code | varchar(80) | 서버 registry 도구 코드 |
| input_json | JSON | 검증된 입력 |
| result_json | JSON NULL | envelope 결과 |
| status | varchar(20) | completed/failed 등 |
| duration_ms | int NULL | 실행 시간 |
| error_code | varchar(40) NULL | 실패 코드 |
| executed_at | datetime | 실행 시각 |

Index: `(workspace_id, executed_at)`, `(conversation_id, executed_at)`

### `assistant_pending_actions`

5단계-4/5 업무 실행 제안·승인·실행 상태 테이블. 승인만으로는 실제 업무가 변경되지 않으며, 별도 실행 요청이 성공하면 실행 결과 레코드가 같은 트랜잭션으로 연결된다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | pending action ID |
| workspace_id/requester_id | FK NOT NULL | 요청 컨텍스트 |
| conversation_id/message_id/approver_id | FK NULL | 관련 대화/메시지/승인자 |
| action_type | varchar(80) | 쓰기 도구 허용 목록 코드(b2b_create_*·b2c_create_* 9종) |
| payload_json | JSON | 서버 검증을 통과한 현재 제안 데이터(사용자 수정 반영) |
| ai_extracted_json | JSON NULL | LLM 원본 추출 스냅샷(불변 — 수정으로 덮어쓰지 않음) |
| user_edited_json | JSON NULL | 최근 사용자 수정 스냅샷 |
| validation_json | JSON NULL | 최근 서버 검증 결과(status/errors/confirmations) |
| preview_json | JSON NULL | 업무 영향 미리보기(summary/effects/cautions/amounts/not_executed) |
| risk_level | varchar(10) NULL | 실행 위험 수준(low/medium) |
| status | varchar(20) | needs_info/validation_failed/pending_approval/approved/rejected/cancelled/expired + 실행 예약 상태 |
| version | int NOT NULL default 1 | 낙관적 잠금 버전 — 수정·승인 시 expected_version 검증 |
| approval_hash | varchar(64) NULL | 승인 시점 데이터 해시 — 승인 후 수정 감지·무효화용 |
| approved_at/rejected_at/cancelled_at/expires_at | datetime NULL | 상태 전이·만료 시각 |
| reject_reason | varchar(500) NULL | 반려 사유 |
| last_editor_id/last_edit_reason | FK/varchar NULL | 최근 수정 사용자·사유 |
| idempotency_key | varchar(128) | 멱등키 |
| result_record_type/result_record_id | varchar/int NULL | 실행 결과 레코드(5단계-5) |
| error_code/error_detail | varchar NULL | 실패 정보 |

Unique: `(workspace_id, idempotency_key)`; Index: `(workspace_id, status)`

### `assistant_action_executions`

5단계-5 실제 업무 실행 이력 테이블. 승인된 제안의 명시적 실행 요청마다 생성·재사용되며, 성공 시 제안 상태 전이와 업무 레코드 생성, 결과 연결, 감사 로그가 하나의 DB 커밋으로 완료된다.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | PK | 실행 이력 ID |
| pending_action_id | FK NOT NULL | 대상 제안 — 제안당 실행 이력 1건 |
| workspace_id/executor_id | FK NOT NULL | 실행 컨텍스트·실행 사용자 |
| conversation_id/message_id | FK NULL | 관련 대화/메시지 |
| action_type | varchar(80) | 실행된 서버 고정 어댑터 코드 |
| approved_version | int NOT NULL | 실행에 사용된 승인 버전 |
| approval_hash | varchar(64) NOT NULL | 실행에 사용된 승인 해시 |
| status | varchar(20) | executing/completed/failed |
| idempotency_key | varchar(128) | 실행 멱등키 — 재시도·네트워크 유실 복구용 |
| started_at/completed_at | datetime | 실행 시작·완료 시각 |
| result_record_type/result_record_id | varchar/int NULL | 생성된 업무 레코드 타입·ID |
| result_json | JSON NULL | 금액·잔액·문서번호 등 결과 요약 |
| link_path | varchar(200) NULL | 기존 업무 화면 결과 링크 |
| error_code/error_detail | varchar NULL | 실패 코드·상세 |
| retry_count | int NOT NULL default 0 | 같은 멱등키 안전 재시도 횟수 |

Unique: `(pending_action_id)`, `(workspace_id, idempotency_key)`; Index: `(workspace_id, status)`

### `assistant_conversations` 추가 컬럼(5단계-4)

| 컬럼 | 타입 | 설명 |
|---|---|---|
| context_summary | varchar(2000) NULL | 장기 대화 요약 — 원본 메시지는 삭제하지 않고 보존 |
| context_summary_meta | JSON NULL | 요약 버전 관리 {version, covered_message_count, generated_at, is_real_llm} |


## 스키마 정합 마이그레이션 j9k0l1m2n3o4(2026-12-11)
- assistant_pending_actions.last_editor_id → users.id FK 추가, assistant_tool_runs conversation_id/message_id·document_types workspace_id 단일 인덱스 추가, ai_analyses.cost_krw·ocr_jobs.confidence DOUBLE, personal_documents.file_id FK(모델 정합). 운영 ai_erp head = j9k0l1m2n3o4.
