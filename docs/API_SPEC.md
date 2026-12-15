# API_SPEC

> 최종 갱신: 2026-11-24 (1단계-3 설계 수정 반영)
> Base: `/api/v1` / 인증: `Authorization: Bearer <JWT>`
> 모든 워크스페이스 종속 엔드포인트는 `X-Workspace-Id` 헤더로 활성 워크스페이스 지정(또는 `/workspaces/{id}/...` 경로).
> 공통 응답: 성공 시 리소스/목록, 오류 시 `{ "detail": "...", "code": "..." }`.

## 0. 공통 규칙

- **권한**: 라우터 단위 `require_role(...)`. 역할은 `owner / admin / member / viewer` 4종.
  - `viewer`: 조회(GET)만 허용, 생성/수정/삭제/승인 403
  - `member`: 본인 담당 범위 내 CRUD + 문서 승인 가능(세부는 권한 매트릭스로 정의)
  - `admin`: 워크스페이스 설정·멤버 관리 제외 전체 관리
  - `owner`: 워크스페이스 삭제·소유권 이전 등 최상위 권한
- **워크스페이스 격리**: 모든 쿼리는 `workspace_id` 컨텍스트로 강제. 다른 워크스페이스 리소스 참조 요청은 403/404.
- **멱등성**: POST 생성 시 `Idempotency-Key` 헤더 지원. AI 실행(pending_actions 승인 실행)에도 동일 적용하여 중복 실행 방지.
- **페이지네이션**: `?page=&size=` → `{items, total, page, size}`.
- **필터**: 기간(`from`,`to`), 상태, 거래처 등 쿼리 파라미터.
- **에러 코드**: `VALIDATION_ERROR`, `FORBIDDEN`, `NOT_FOUND`, `DUPLICATE`, `AI_RUN_FAILED`, `INSUFFICIENT_STOCK`, `RECEIVABLE_EXCEEDED` 등.
- **파일**: 업로드는 multipart + 유형·크기·경로·해시 검증. 다운로드/미리보기는 별도 엔드포인트.

## 1. 인증/계정

| Method | Path | 설명 |
|---|---|---|
| POST | `/auth/register` | 회원가입(유형 선택 포함) |
| POST | `/auth/login` | 로그인 → JWT |
| POST | `/auth/refresh` | 토큰 갱신 |
| POST | `/auth/logout` | 토큰 폐기(로그아웃) |
| POST | `/auth/password/change` | 비밀번호 변경(현재 비밀번호 확인, 성공 시 기존 토큰 폐기) |
| POST | `/auth/password/reset/request` | 비밀번호 재설정 요청(이메일) |
| POST | `/auth/password/reset/confirm` | 재설정 토큰으로 새 비밀번호 설정 |
| GET  | `/me` | 내 정보 + 소속 워크스페이스 목록 |


## 1-B. 데모 로그인 (2026-12-15 추가)

| Method | Path | 설명 |
|---|---|---|
| POST | `/demo/login` | 원클릭 데모 로그인. body: `{"type": "personal"|"business"|"company"}`. 인증 불필요 |

- 응답: JWT + 사용자 정보 — 데모 계정은 `is_demo=true`로 응답에 표시
- 제한(서버 강제): IP당 생성 레이트 제한(초과 429), 데모 세션 24시간 만료, 구성원 초대 생성/수락 403, 데모 워크스페이스 간 상호 접근 404, 실제 운영 데이터 접근 불가(워크스페이스 격리)
- 데이터: 시드 샘플 — 사업 유형은 거래처 3/상품 2/매입 1(입고 완료)/매출 2(완납 1+부분입금 1)/재고, 개인 유형은 계좌 2/수입지출/일정/할 일. 모든 명칭에 (샘플) 표시
- 파일 업로드 5개·AI 질문 30회 제한 — 초과 시 한국어 안내 메시지
- 데모 사용자는 실제 Gemini 호출 여부와 무관하게 체험 응답이 허위 표시되지 않음(응답 출처 구분)

## 2. 워크스페이스/멤버/모듈

| Method | Path | 설명 |
|---|---|---|
| POST | `/workspaces` | 워크스페이스 생성(개인 전환/온보딩 포함) |
| GET  | `/workspaces` | 내 워크스페이스 목록 |
| GET  | `/workspaces/{id}` | 워크스페이스 상세 |
| PATCH| `/workspaces/{id}` | 설정/업종/목적 수정 |
| GET  | `/workspaces/{id}/members` | 멤버 목록 |
| PATCH| `/workspaces/{id}/members/{uid}` | 역할 변경/제거 |
| POST | `/workspaces/{id}/invites` | 직원 초대 발송(만료형 초대 링크) |
| POST | `/invites/{token}/accept` | 초대 수락 |
| DELETE| `/invites/{id}` | 초대 취소/만료 처리 |
| GET  | `/workspaces/{id}/modules` | 활성 모듈 목록 |
| PUT  | `/workspaces/{id}/modules/{code}` | 모듈 활성/비활성·설정 |

## 3. 대시보드/리포트/알림

| Method | Path | 설명 |
|---|---|---|
| GET | `/dashboard/summary` | 유형별 대시보드 요약 데이터 |
| GET | `/reports/sales` `/reports/expenses` 등 | 기간별 집계 |
| GET | `/notifications` | 알림 목록(현재 구현: 기한 지난/임박 미완료 할 일 자동 생성 — 중복 생성 방지) |
| POST| `/notifications/{id}/read` | 알림 읽음 처리 |
| POST| `/notifications/read-all` | 전체 읽음 |

## 4. B2B ERP 리소스 (CRUD 공통 패턴)

각 리소스: `GET /{resource}`(목록, 필터·페이지네이션), `GET /{resource}/{id}`, `POST`, `PATCH`, `DELETE`.

| Resource | 비고 |
|---|---|
| `/customers` | 거래처 |
| `/products` | 상품 |
| `/inventory` | 재고 조회/조정 |
| `/inventory/adjustments` | 수동 재고 조정(adjust) — 사유 필수, movements 기록 |
| `/inventory/movements` | 입출고 이력 조회 |
| `/sales` + `/sales/{id}/items` | 매출/견적(상태 전이: quote→issued→partially_paid→paid) |
| `/sales/{id}/payments` | 매출 수금 내역(부분 입금) — 등록 시 receivable/상태 자동 갱신 |
| `/purchases` + `/purchases/{id}/items` | 매입/발주(draft→ordered→partially_received→received) |
| `/purchases/{id}/receipts` | 입고 처리(부분 입고) — 확정 시 재고 증가 트랜잭션 |
| `/expenses` + `/expense-categories` | 경비 |

상태 전이 전용 엔드포인트 예:
`POST /sales/{id}/issue`, `POST /sales/{id}/cancel`, `POST /sales/{id}/payments`(수금 등록),
`POST /purchases/{id}/receipts`(입고 확정), `POST /inventory/adjustments`(수동 조정).

**재고 무결성**: 출고·조정은 음수 재고 불가(409 `INSUFFICIENT_STOCK`), 멱등키로 중복 차감 방지.
**수금 무결성**: 수금액 합계는 `total_amount` 초과 불가(400 `RECEIVABLE_EXCEEDED`).

## 5. B2C 리소스

`/accounts`, `/transactions`(수입·지출), `/categories`, `/documents`, `/schedules`, `/todos`
— 동일 CRUD 패턴, `workspace.type=PERSONAL`에서만 활성(권한 검증).

- `/transactions` 등록/수정 시 `personal_accounts.balance` 자동 갱신(동일 트랜잭션)
- `/documents`(개인 문서): 업로드·분류·검색(tags/doc_category/expires_at 필터)

## 6. 문서/AI 파이프라인

| Method | Path | 설명 |
|---|---|---|
| POST | `/files` | 파일 업로드(multipart, 유형·크기·경로·해시 검증) |
| GET  | `/files` | 업로드 이력 |
| GET  | `/files/{id}/download` | 파일 다운로드(권한·워크스페이스 검증) |
| GET  | `/files/{id}/preview` | 미리보기(이미지/PDF 인라인, 안전한 Content-Type) |
| GET  | `/document-types` | 문서 유형 마스터 조회(분석 UI용) |
| POST | `/documents/analyze` | {file_id} → 분석 작업 시작(202 + run_id) |
| GET  | `/documents/{id}` | 추출 결과·검증 상태 조회 |
| GET  | `/documents/{id}/history` | 문서 처리 이력(상태 전이·승인·오류 타임라인) |
| PATCH| `/documents/{id}` | 추출 필드 사용자 수정 |
| POST | `/documents/{id}/approve` | 승인 → **document_types.field_mapping에 따라 사전 정의된 도메인 서비스로 반영** |
| POST | `/documents/{id}/reject` | 거부(사유) |
| GET  | `/documents` | 문서 목록/필터(유형·상태) |
| GET  | `/documents/{id}/duplicates` | 중복 후보 조회 |

**승인→등록 규칙**: `approve`는 `document_types.field_mapping`과 허용된 도메인 서비스(`target_registry`)만 해석한다. 요청 본문이나 AI 출력이 임의 테이블/SQL/엔드포인트를 지정할 수 없다. 반영은 단일 트랜잭션으로 수행.

## 7. AI 비서

| Method | Path | 설명 |
|---|---|---|
| POST | `/ai/chat` | {message} → 응답(조회 결과 포함). 읽기 전용 도구만 사용 |
| GET  | `/ai/runs` | AI 실행 이력 |
| GET  | `/ai/pending-actions` | 승인 대기 작업 목록 |
| POST | `/ai/pending-actions/{id}/approve` | 승인 → 실행(**멱등키 적용, 중복 실행 방지, 실행 전 권한 재검사**) |
| POST | `/ai/pending-actions/{id}/reject` | 거부 |
| GET  | `/ai/pending-actions/{id}` | 실행 결과/상태 조회 |
| POST | `/ai/reports/generate` | 보고서 생성 요청 |

**AI 쓰기 안전**: AI가 생성하는 변경은 `pending_actions`에만 저장. 실행은 반드시 해당 도메인 서비스의 권한·검증 로직을 통과하며, 동일 `idempotency_key`의 중복 실행은 무시된다.

## 8. 감사 로그

`GET /audit-logs` (admin 이상) — 필터: entity_type, user, 기간.

## 9. 단계별 구현 우선순위

1. 인증/워크스페이스/멤버/모듈 (2단계)
2. ERP CRUD + 수금/부분입고/재고정합성 (3단계-B2B), 개인 CRUD (3단계-B2C)
3. 문서 파이프라인 (4단계), AI 비서 (5단계)
4. 대시보드/알림/맞춤형 (6단계)


## 3단계-5C/5D 반영 (2026-12-02)
- customers: relation(customer/supplier/both/null) 필드·필터, 역할 검증(매출=고객사·매입=공급업체)
- products: is_active·description·track_inventory, 비활성 신규 거래 차단, 이력 있는 상품 track_inventory 변경 409
- expenses: customer_id 연결·필터, /expenses/summary(기간 합계), q 검색
- sales: POST /{id}/issue·/{id}/ship·/{id}/payments(멱등키), receivables·by-customer
- purchases: POST /{id}/confirm·/{id}/receipts(부분 입고·멱등키)
- inventory: GET /·/movements, POST /adjustments(사유 필수·멱등키), 미관리 상품 변동 없음
- 멱등키 DB 전역 UNIQUE — 타 워크스페이스 동일 키 409 IDEMPOTENCY_CONFLICT
- B2C: accounts CRUD+balance-summary(card 부채 분리·지출 시 음수 잔액), transactions CRUD(삭제=취소·잔액 복구), categories(시스템 보호), analytics summary/monthly/by-category


## 3단계-5E 화면 연동 확인 (2026-12-03)
- GET/POST /api/v1/schedules, GET/PATCH/DELETE /api/v1/schedules/{id} — from/to 기간 겹침 조회, 종료<시작 422 차단 확인
- GET/POST /api/v1/todos, PATCH/DELETE /{id}, POST /{id}/complete|/reopen — complete 시 completed_at 설정, reopen 시 초기화 확인
- GET/POST /api/v1/documents, PATCH/DELETE /{id} — tag 한글 검색 정상(이스케이프 이중 매칭), file_id는 4단계 파일 연결 예약
- X-Workspace-Id 헤더로 워크스페이스 지정, PERSONAL 전용 — COMPANY 접근 시 403


---

## 파일 API(4단계-1 구현)

모든 경로는 `/api/v1` 하위. 인증 JWT + X-Workspace-Id 필수. `files` 모듈 활성 필요, 쓰기(업로드·삭제)는 MEMBER 이상.

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/files` | 업로드(multipart, 1개/요청, 최대 20MB·환경변수 조정). 응답 `duplicate=true`면 워크스페이스 내 동일 해시 기존 파일 재사용 |
| GET | `/files` | 목록 — `page`/`size`/`q`(파일명)/`ext`/`from`/`to` 필터, 페이지네이션 |
| GET | `/files/{id}` | 상세 |
| GET | `/files/{id}/download` | 다운로드 — nosniff·private no-store·RFC 5987 파일명 |
| GET | `/files/{id}/preview` | JPEG/PNG 인라인 미리보기(CSP 격리). **PDF는 422 — 다운로드만**(브라우저 뷰어 JS 실행 차단 불가 사유) |
| DELETE | `/files/{id}` | 논리 삭제 — 참조 중(개인 문서 등)이면 409 |

응답 필드: `id, original_name, mime_type, extension, size, sha256, status, created_at, duplicate`. 내부 저장 키·경로·환경정보는 노출하지 않음.

오류 코드: `UNSUPPORTED_FILE_TYPE`/`NO_EXTENSION`/`SIGNATURE_MISMATCH`/`CORRUPT_PDF`/`CORRUPT_IMAGE`/`IMAGE_TOO_LARGE`/`EMPTY_FILE`(422), `FILE_TOO_LARGE`(413), `FILENAME_TOO_LONG`/`INVALID_FILENAME`(400), `FILE_NOT_FOUND`(404), `FILE_IN_USE`(409), `PREVIEW_NOT_SUPPORTED`(422).

개인 문서함 연결: `POST /documents`, `PATCH /documents/{id}`에 `file_id` 필드 추가 — 동일 워크스페이스·미삭제 파일만(교차 시 403 `CROSS_WORKSPACE_FILE`, 미존재 시 422 `FILE_NOT_FOUND`). 명시적 null은 연결 해제.

네임스페이스 방침(STAGE_3 충돌 방지안): 공통 파일은 `/files`, B2C 개인 문서 메타데이터는 `/documents` 유지, 향후 AI 문서 API는 별도 네임스페이스(`/ai/documents` 등)로 분리 예정.


### OCR API(4단계-2)

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/ocr/files/{file_id}` | OCR 요청(202 비동기). `languages` 쿼리(kor+eng/kor/eng). 동일 설정 완료본 재사용 시 reused=true. 진행 중 409 OCR_ALREADY_RUNNING |
| GET | `/ocr/jobs` | 작업 목록(status 필터, 페이지네이션) |
| GET | `/ocr/jobs/{id}` | 상태+전체 텍스트+페이지 결과 |
| GET | `/ocr/jobs/{id}/pages` | 페이지별 방식/문자수/신뢰도/경고 |
| POST | `/ocr/jobs/{id}/retry` | 실패 작업 재시도(202) |

오류: OCR_ENGINE_NOT_INSTALLED/OCR_LANG_MISSING/OCR_DISABLED(503), PDF_ENCRYPTED/OCR_PAGE_LIMIT/OCR_IMAGE_TOO_LARGE/OCR_TIMEOUT(작업 실패 코드), OCR_JOB_NOT_FOUND(404), OCR_RETRY_INVALID(409).

### AI 문서 분석 API(4단계-3)

모든 경로는 `/api/v1` 하위. 인증 JWT + X-Workspace-Id 필수. `files` 모듈 활성 필요. 조회는 viewer 이상, 분석 실행·재시도는 MEMBER 이상이다. 분석 결과는 사용자 검토 전까지 실제 업무 데이터가 아니며 ERP/개인 업무 테이블에 자동 등록하지 않는다.

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/analysis/ocr-jobs/{ocr_job_id}` | OCR completed/partial 결과에 대한 분석 요청(202 비동기). 동일 analysis_key의 completed/review 결과는 `reused=true` 재사용. 동일 파일 활성 분석은 409 `ANALYSIS_ALREADY_RUNNING` |
| GET | `/analysis/jobs` | 목록 — `page`/`size`/`status`/`doc_type` 필터 |
| GET | `/analysis/jobs/{id}` | 상태·Provider·모델·오류·재시도 메타데이터 |
| GET | `/analysis/jobs/{id}/result` | 구조화 결과, 원문 근거, 경고, 토큰·비용 정보 |
| POST | `/analysis/jobs/{id}/retry` | failed 작업 재시도(202, 원자적 failed→pending 전이) |
| GET | `/analysis/provider/status` | Provider/모델/사용 가능 여부/외부 활성화/예산·토큰 제한. API 키와 프롬프트 본문은 미노출 |

응답 주요 필드: `status(pending/processing/completed/review/failed)`, `provider`, `model`, `model_version`, `prompt_version`, `schema_version`, `is_real_llm`, `doc_type`, `doc_type_candidates`, `needs_review`, `warnings`, `retry_count`, `elapsed_ms`. 결과 응답은 `extracted`, `evidence`, `input_tokens`, `output_tokens`, `cost_krw`, `cost_estimated`를 포함한다.

`extracted` sv1 공통 필드: `business_number, doc_date, doc_number, vendor_name, customer_name, currency, supply_amount, tax_amount, total_amount, items`. 누락 필드는 null이다. null이 아닌 값은 검증 가능한 원문 근거가 있어야 하며, 근거가 없거나 OCR 원문에서 확인되지 않으면 저장하지 않고 경고+검토 필요로 처리한다.

오류 코드: `OCR_JOB_NOT_FOUND`(404), `OCR_NOT_COMPLETED`(409), `OCR_RESULT_UNAVAILABLE`(422), `FILE_DELETED`(409), `ANALYSIS_NOT_FOUND`(404), `ANALYSIS_ALREADY_RUNNING`/`ANALYSIS_RETRY_INVALID`(409), `LLM_INPUT_TOKEN_LIMIT`/`LLM_OUTPUT_TOKEN_LIMIT`/`ANALYSIS_SCHEMA_INVALID`/`ANALYSIS_TIMEOUT`(작업 실패 또는 422), `LLM_EXTERNAL_DISABLED`/`LLM_PROVIDER_UNAVAILABLE`(503), `LLM_BUDGET_EXCEEDED`(403).

OCR 페이지 응답에는 회전 보정 메타데이터가 추가된다: `rotation_applied`, `rotation_method`, `rotation_confidence`, `original_confidence`, `rotation_candidates`. 원본 파일은 변경하지 않는다.


## /mapping(4단계-4) — 문서 매핑·검증. 실제 업무 등록 없음

| Method | 경로 | 권한 | 설명 |
|---|---|---|---|
| POST | /mapping/analyses/{id}?force= | member+ | 매핑 요청(201). 동일 입력 재사용, force=재매핑 이력 |
| GET | /mapping/jobs | viewer+ | 매핑 작업 목록(status 필터) |
| GET | /mapping/jobs/{id} | viewer+ | 상세 — mapped_data/candidates/validation/duplicates |
| GET | /mapping/jobs/{id}/candidates/{kind} | viewer+ | customer/products/account/personal_category/expense_category/purchase 후보 |
| GET | /mapping/targets | viewer+ | 지원 가능 업무 대상(미구현 업무 미포함) |
| GET | /mapping/document-types | viewer+ | 문서 유형·설정(시스템 기본 시드 보장) |

- 상태: completed/review/failed/validated — validated는 기본 검증 통과일 뿐 승인·등록이 아님
- 오류 코드: ANALYSIS_NOT_FOUND/ANALYSIS_NOT_COMPLETED/ANALYSIS_UNAVAILABLE/FILE_DELETED/MAPPING_NOT_FOUND/CANDIDATE_KIND_UNKNOWN


---

## /api/v1/reviews (4단계-5 검토·승인·등록)

인증 필수 + X-Workspace-Id. 검토 생성·수정은 files 모듈 MEMBER 이상, 승인·등록은 대상 업무 모듈 쓰기 권한 연결.

| 메서드 | 경로 | 설명 | 주요 오류 |
|---|---|---|---|
| POST | /reviews | 매핑 기반 검토 생성(201, reused) | 404 MAPPING_NOT_FOUND, 422 MAPPING_FAILED/TARGET_MISSING |
| GET | /reviews | 목록(status 필터, 페이지네이션) | |
| GET | /reviews/{id} | 상세(원본·추출값·매핑·미리보기) | 404 REVIEW_NOT_FOUND |
| GET | /reviews/{id}/preview | 등록 영향 미리보기(읽기 전용) | |
| PATCH | /reviews/{id} | 사용자 수정(edits+version) | 409 REVIEW_VERSION_CONFLICT/REVIEW_LOCKED, 422 EDIT_FORBIDDEN_FIELD/EDIT_NOT_ALLOWED |
| POST | /reviews/{id}/revalidate | 최신 데이터 재검증 | |
| POST | /reviews/{id}/approve | 승인(version) | 409 VERSION_CONFLICT/REVIEW_CLOSED, 422 VALIDATION_ERRORS_REMAIN, 403 viewer/모듈 비활성 |
| POST | /reviews/{id}/reject | 반려(reason 필수) | 422 REJECT_REASON_REQUIRED |
| POST | /reviews/{id}/reopen | 검토 재개 | 409 INVALID_STATE |
| POST | /reviews/{id}/register | 등록(Idempotency-Key 허용) | 409 NOT_APPROVED/APPROVAL_STALE/IDEMPOTENCY_CONFLICT/REGISTRATION_CONFLICT, 422 VALIDATION_FAILED |
| GET | /reviews/{id}/registration | 등록 결과·원본 증빙 연결 | |

validated는 승인이 아니며 approved도 등록 완료가 아니다 — 실제 업무 반영은 registered뿐.


## 4단계-6 프론트엔드 연동 확인(2026-12-07)
- 프론트엔드는 files/ocr/analysis/mapping/reviews API를 `/api/v1` 접두사로 호출한다. 파일 다운로드·미리보기는 Authorization과 X-Workspace-Id 헤더가 필요하며 PDF 인라인 미리보기는 서버 정책상 지원하지 않는다.


## 4단계-6E 실제 브라우저 검증으로 확인한 API 동작(2026-12-07 심야)

- `/reviews/{id}`는 매핑이 실패해도 target이 확인되면 원문 기반 사용자 수정을 위한 검토 상태를 제공한다. 실제로 날짜·품목·발주 연결이 누락된 문서들이 검토 화면에서 복구됐다.
- `/reviews/{id}/approve`는 최신 서버 재검증을 다시 수행한다. 잔여 0인 발주 품목에 70개 입고를 입력한 검토 #34는 승인 시도에서 `VALIDATION_ERRORS_REMAIN` 계열 오류로 차단됐다.
- `/reviews/{id}/register`는 승인과 분리된 명시적 호출에서만 실제 업무를 생성했다. 경비/매입/매출/입고/개인 거래/개인 문서 모두 승인 후 등록 전 상태가 확인됐다.
- viewer 계정으로 기업 워크스페이스 `POST /purchases`는 HTTP 403, 타인 개인 워크스페이스 조회는 HTTP 404였다. 기업 읽기와 본인 워크스페이스 읽기는 성공했다.
- 등록 결과의 최종 금액은 문서 총액 텍스트가 아니라 서버 업무 서비스의 품목 기준 재계산을 따른다. 매출 견적 테스트에서는 품목 기준 4,433,000원이 저장됐다.
## 5단계-1/2 AI 업무 비서 API(2026-12-08)

모든 경로는 `/api/v1` 아래에 있으며 JWT와 `X-Workspace-Id`가 필요하다. `ai_assistant` 모듈이 활성화된 워크스페이스만 접근할 수 있고, 최소 조회 역할은 viewer다. 5단계-4의 쓰기 도구 허용 목록은 실행 '제안' 생성·검증용이며, 5단계-5부터 승인된 제안만 별도 명시적 실행 API로 실제 업무에 반영할 수 있다.

| Method | Path | 설명 | 주요 오류 |
|---|---|---|---|
| GET | `/assistant/provider/status` | 로컬 Provider/모델/프롬프트 버전/문맥 제한/동시 추론 상태 | 403 MODULE_DISABLED |
| GET | `/assistant/tools` | 현재 워크스페이스 유형과 활성 모듈에 맞는 read-only 도구 목록 | 403 MODULE_DISABLED |
| POST | `/assistant/tools/execute` | 서버 고정 read-only 도구 실행 및 envelope 결과 반환 | 404 TOOL_NOT_FOUND, 403 TOOL_FORBIDDEN, 422 TOOL_INPUT_FORBIDDEN/VALIDATION_ERROR |
| GET | `/assistant/tool-runs` | 현재 사용자의 도구 실행 감사 이력 페이지 조회 | 403 MODULE_DISABLED |
| POST | `/assistant/conversations` | 대화 생성 | 201 생성 |
| GET | `/assistant/conversations` | 현재 사용자의 대화 목록(`include_archived` 지원) | 403 MODULE_DISABLED |
| GET | `/assistant/conversations/{id}` | 현재 사용자의 대화 상세 | 403/404 CONVERSATION_NOT_FOUND |
| PATCH | `/assistant/conversations/{id}` | 대화 제목/상태 수정 | 422 INVALID_STATUS |
| POST | `/assistant/conversations/{id}/archive` | 대화 보관 | 403/404 CONVERSATION_NOT_FOUND |
| POST | `/assistant/conversations/{id}/messages` | 사용자 메시지 저장. 클라이언트가 role을 보내도 서버가 user로 강제 | 422 CONVERSATION_ARCHIVED |
| GET | `/assistant/conversations/{id}/messages` | 메시지 페이지 조회 | 403/404 CONVERSATION_NOT_FOUND |

도구 실행 입력에는 SQL, 테이블명, 임의 함수, 외부 URL, `workspace_id`를 넣을 수 없다. 조회 결과는 `period`, `queried_at`, `filters`, `currency`, `aggregation_basis`, `total_count`, `returned_count`, `limited`, `empty`, `source_links`를 포함한다.

### 자연어 질의(5단계-3)

| 메서드 | 경로 | 설명 | 오류 |
|---|---|---|---|
| POST | `/assistant/conversations/{id}/ask` | 자연어 질문 접수. user 메시지와 pending 상태의 assistant 메시지를 함께 생성하고 비동기 처리 시작. 응답: `{user_message, assistant_message}` | 201 생성, 403/404 CONVERSATION_NOT_FOUND, 422 CONVERSATION_ARCHIVED |
| POST | `/assistant/messages/{message_id}/retry` | failed/interrupted 상태의 assistant 메시지를 동일 질문으로 재처리(새 assistant 메시지 생성) | 409 INVALID_STATE, 403/404 |

처리 상태는 `pending → processing(의도 분석) → querying(도구 조회) → answering(답변 생성) → completed` 순서로 갱신되며, 확인이 필요하면 `needs_clarification`, 실패하면 `failed`, 서버 재시작으로 중단되면 `interrupted`가 된다. 완료된 assistant 메시지의 `meta_json`에는 의도 유형, 실제 LLM 추론 여부(`intent_is_real_llm`/`answer_is_real_llm`), 실행된 도구와 tool_run id, 기간, 출처 링크, 수치 검증 실패 시 서버 템플릿 대체 여부(`answer_fallback`)가 포함된다.

업무 생성·수정·삭제 의도는 `write_request`로 분류되며 5단계-4부터 실행 제안 생성으로 연결된다(아래). 의도 분류가 실패하면 임의 조회 없이 실패로 처리한다.

### 업무 실행 제안·승인·실행(5단계-4/5)

제안 생성과 승인만으로는 실제 업무 데이터가 변경되지 않는다. 실제 반영은 승인 완료 후 별도 실행 API를 명시적으로 호출할 때만 수행된다.

| 메서드 | 경로 | 설명 | 주요 오류 |
|---|---|---|---|
| GET | `/assistant/write-tools` | 현재 워크스페이스 유형의 업무 실행 제안 허용 목록(조회 도구와 분리) | 403 MODULE_DISABLED |
| POST | `/assistant/proposals` | 제안 생성 — `{action_type, extracted, conversation_id?, message_id?, idempotency_key?}`. 서버 검증·엔티티 해석·금액 계산·영향 미리보기 생성 | 201, 403 PROPOSAL_FORBIDDEN/MODULE_DISABLED, 404 UNKNOWN_ACTION_TYPE, 409 IDEMPOTENCY_CONFLICT, 422 VALIDATION_ERROR/FORBIDDEN_INPUT_KEY |
| GET | `/assistant/proposals` | 제안 목록 — 요청자 본인 또는 owner/admin은 전체. `status` 필터 지원 | 403 |
| GET | `/assistant/proposals/{id}` | 제안 상세 — 타 워크스페이스 404, 타 사용자 403 | 403 PROPOSAL_FORBIDDEN, 404 |
| POST | `/assistant/proposals/{id}/edit` | 사용자 수정 — `{edits, expected_version, edit_reason?}`. 허용 필드만, 서버 재검증, 승인됐던 제안은 승인 무효화 | 409 VERSION_CONFLICT/FIELD_NOT_EDITABLE/INVALID_STATE, 410 PROPOSAL_EXPIRED |
| POST | `/assistant/proposals/{id}/revalidate` | 최신 데이터로 서버 재검증 갱신 | 410 PROPOSAL_EXPIRED |
| POST | `/assistant/proposals/{id}/approve` | 명시적 승인 — `{expected_version}`. 승인 시점 권한·모듈·만료·버전·최신 데이터 재검증. 실제 업무 실행 없음 | 409 INVALID_STATE/ALREADY_APPROVED/VERSION_CONFLICT/REVALIDATION_FAILED, 410 PROPOSAL_EXPIRED |
| POST | `/assistant/proposals/{id}/reject` | 반려 — `{reason?}` 종료 상태 | 409 INVALID_STATE |
| POST | `/assistant/proposals/{id}/cancel` | 취소 — 종료 상태 | 409 INVALID_STATE |
| POST | `/assistant/proposals/{id}/execute` | 승인된 제안의 실제 업무 실행 — `{expected_version, confirm:true}`와 `Idempotency-Key`. 요청 본문의 업무 데이터는 허용하지 않고 서버 저장 승인 payload만 사용. owner/admin/member만 실행 가능 | 403 PROPOSAL_FORBIDDEN, 409 NOT_APPROVED/VERSION_CONFLICT/APPROVAL_HASH_MISMATCH/EXECUTION_IN_PROGRESS/IDEMPOTENCY_CONFLICT/EXECUTION_REVALIDATION_FAILED, 410 PROPOSAL_EXPIRED, 422 EXECUTION_CONFIRM_REQUIRED |
| GET | `/assistant/proposals/{id}/execution` | 실행 상태·결과 조회 — 응답 유실 후 같은 멱등키 재시도 전 기존 결과 확인용. 요청자 또는 owner/admin만 조회 | 403 PROPOSAL_FORBIDDEN, 404 EXECUTION_NOT_FOUND |

- 제안 상태: needs_info / validation_failed / pending_approval / approved(미실행) / executing / executed / execution_failed / rejected / cancelled / expired. `execution_pending`은 호환용 예약 상태다.
- 실행 이력 상태: executing / completed / failed. 실행 실패는 업무 데이터 롤백 후 별도 트랜잭션으로 기록되며, 같은 멱등키로 안전하게 재시도할 수 있다.
- 실행은 제안 상태 전이 + 최신 데이터 재검증 + 기존 도메인 서비스 실행 + 결과 연결 + 감사 로그를 하나의 DB 커밋으로 처리한다. 매입은 draft, 매출은 quote로만 생성하며 확정·입출고·수금·삭제·재고 조정은 실행하지 않는다.
- `write_request` 자연어 요청은 LLM 구조화 추출 후 서버 정제를 거쳐 제안으로 생성되고, assistant 메시지의 `meta_json.proposal_id`로 연결된다. 채팅에서 "승인해"라고 입력해도 승인되지 않는다 — 승인은 위 API와 명시적 확인 UI뿐이다.
- 장기 대화 요약: 대화가 길어지면 서버가 과거 메시지를 요약해 문맥에 포함한다(원본 보존, 버전 관리, 수치는 과거 확인 값으로만 취급).


---

## 외부 연동 API(2026-12-10 추가, 2026-12-11 보안 강화) — /api/erp/v1

Final-project 경영 분석 연동용 읽기 전용 API. 기존 /api/v1 사용자 인증과 분리된 서버 간 Bearer 인증.
- 인증: 연동 클라이언트별 토큰(DB 해시 저장) — 허용 기업 매핑·만료/폐기·분당 요청 제한(DB 공유 카운터)·감사 로그. 개발 환경만 ERP_INTEGRATION_TOKEN 레거시 전환, production 차단
- GET /capabilities?company_id — 32종 데이터셋 지원 상태(available 5·partial 9·unsupported 18)
- GET /snapshots/latest?company_id — 불변 스냅샷 발급(DB 영속 TTL 600s, 만료 409)
- GET /areas/{area_key}?company_id&snapshot_id&limit&offset — 영역별 행 조회(페이지네이션)
상세: docs/ERP_API_IMPLEMENTATION_RESULT.md + ERP_API_ACTUAL_RESPONSE.json
