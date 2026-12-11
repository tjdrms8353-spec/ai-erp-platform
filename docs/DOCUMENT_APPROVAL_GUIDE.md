# 문서 검토·승인·등록 가이드 (4단계-5)

AI 분석·매핑 결과를 사용자가 검토·수정하고 명시적으로 승인한 뒤, 기존 업무 서비스를 통해 실제 ERP/개인 관리 데이터로 등록하는 흐름의 설계 문서.

## 1. 전체 흐름

```
파일 업로드 → OCR → LLM 분석 → 업무 매핑(4단계-4) → 검토 생성 → 사용자 검토·수정
→ 재검증 → 사용자 승인 → 등록 요청 → 승인 직전/등록 직전 최신 데이터 재검증
→ 기존 업무 서비스 실행(단일 트랜잭션) → 등록 결과 연결 → 감사 로그
```

핵심 원칙:
- **AI 분석·매핑만으로 실제 업무 데이터를 변경하지 않는다**
- **validated(검증 통과)는 승인이 아니며, approved(승인)도 등록이 아니다** — 실제 업무 반영은 `registered`에서만 발생
- 원본 `ai_analyses`·`mapping_jobs`는 절대 덮어쓰지 않는다 — 사용자 수정은 `review_jobs`에만 저장
- LLM에 승인 권한·업무 실행 권한 없음. 등록 어댑터는 서버 고정 허용 목록

## 2. 데이터 모델 — review_jobs

| 필드 | 설명 |
|---|---|
| mapping_job_id | 매핑당 검토 1건(UniqueConstraint) — 중복 검토·승인 경합 DB 차단 |
| edited_data | 사용자 수정 최종 데이터 `{필드: 값}` — 원본 매핑과 분리 |
| edit_history | `[{field, before, after, user_id, at, reason}]` — 감사 추적 |
| version | 낙관적 잠금 — 수정·승인·등록 시 일치 필수 |
| validation | 최신 재검증 결과 `{fatal, errors, warnings}` |
| approved_version / approved_hash | 승인 시점 버전·데이터 해시 — 승인 후 변경 감지 |
| registered_record_type/id | 실제 업무 레코드 연결 — 업무 테이블에 AI 전용 컬럼 추가 없음 |
| idempotency_key | 등록 멱등키 — 재시도 시 기존 결과 반환, 다른 키는 충돌 |
| register_error_code/detail | 실패 진단 — register_failed 상태로 안전한 재시도 |

## 3. 상태 전이

```
pending(검토 대기) ─┬→ needs_edit(수정 필요) ─┐
                    └→ validated(검증 통과) ──┴→ approved(승인) → registering(등록 중)
                                                          ↑              ├→ registered(등록 완료)
pending/needs_edit/validated → rejected(반려) ─reopen→ needs_edit      └→ register_failed(등록 실패) ─재시도→ registering
```

전이 규칙:
- 검증 오류·필수값 누락 시 승인 불가(승인 시도 자체가 재검증을 트리거)
- 미승인·반려·취소 상태 등록 불가
- 승인 후 수정하면 승인 자동 무효화(재승인 필요) — approved_version/hash 불일치로 등록도 차단
- 등록 완료 후 승인 취소만으로 업무 데이터가 삭제되지 않음 — 업무 취소는 기존 업무별 취소 정책 사용
- 등록 실패 시 registering에 갇히지 않고 register_failed로 기록 — 재시도 가능

## 4. 낙관적 잠금·동시성

- 모든 수정·승인은 `version` 일치 필수 — 불일치 시 409 REVIEW_VERSION_CONFLICT
- 버전 증가는 원자적 `UPDATE ... WHERE version = :expected`로 수행 — SQLite 직렬화로 동시 수정 중 한쪽만 성공
- 시나리오: 사용자 A가 검토 중 B가 금액 수정 → A의 이전 화면 버전으로 승인 시도 → 409 차단, 최신 데이터 확인 필요
- approved_hash(SHA-256)로 승인 데이터와 현재 데이터의 일치를 등록 시 재검증
- SQLite 단일 writer 기준 검증 완료. TiDB 다중 인스턴스 동시성은 미검증(별도 항목)

## 5. 수정 허용 필드

- target_registry의 input_fields + 참조 선택(customer_id/account_id/category_id/purchase_id) + 메타 필드(memo/날짜/title 등)만 허용
- 금지 키: `sql`, `table`, `query`, `function`, `__class__`, `exec`, `eval` 및 `_` 접두 — 임의 테이블·SQL·코드 경로 지정 차단
- 사용자 수정값도 반드시 서버 재검증 통과 필요 — "사용자가 수정했다"는 이유로 검증 우회 없음

## 6. 재검증(revalidate)

승인 직전·등록 직전에 최신 DB 상태 기준으로 검증:
- 거래처/상품/계좌/카테고리 존재·활성·역할 — **승인 후 비활성화되면 등록 차단**
- 발주 상태·잔여 입고 수량 — **승인 후 다른 입고가 잔여를 소진하면 차단**
- 금액(Decimal)·날짜·필수값 — 사용자 수정값도 동일 기준
- 원본 파일 참조 상태 — 삭제된 파일은 등록 불가
- 서버 채번·재계산 필드(doc_no/file_id/supply/tax/total_amount)는 사용자 필수 입력에서 제외 — 업무 서비스가 최종 계산하며 AI·사용자 금액을 신뢰하지 않음

## 7. 등록 어댑터 6종(서버 고정)

| target | 동작 | 금지되는 부수 효과 |
|---|---|---|
| b2b_expense | 경비 등록 | 실제 결제·송금 |
| b2b_purchase_draft | 매입 draft 생성(서버 금액 계산) | 발주 자동 확정·입고·재고 변경 |
| b2b_sale_quote_draft | 매출 quote 생성(서버 금액 계산) | 매출 확정·출고·수금·재고 차감 |
| b2b_purchase_receipt_candidate | 기존 발주 입고(재고 증가) | 발주서만으로 입고·초과 입고 |
| b2c_transaction | 개인 거래 + 원자적 잔액 변경 | 실제 금융기관 결제 |
| b2c_document | 개인 문서함 + 원본 file_id 연결 | 동일 파일 중복 문서 생성 |

모든 어댑터는 기존 업무 서비스 함수를 호출한다 — ERP 테이블 직접 INSERT로 검증·상태 전이 우회 없음.

## 8. 단일 트랜잭션 — defer_commit

문제: 기존 업무 서비스는 내부에서 `db.commit()`을 호출한다. 그대로 두면 업무 레코드는 커밋됐는데 등록 결과 연결만 실패하는 부분 반영이 가능하다.

해결: `defer_commit` 컨텍스트가 등록 실행 동안 세션의 `commit`을 flush로 대체한다.

```
원자적 상태 전이(approved→registering, rowcount 검사)
+ 업무 서비스 실행(내부 commit → flush로 대체)
+ 등록 결과 연결 + 감사 로그
= 모두 하나의 db.commit() — 실패 시 전체 롤백
```

- 서비스 내부의 오류 경로 rollback도 flush로 대체(실제 롤백은 어댑터 외부에서 수행)
- 실패 주입 검증: 감사 저장 실패·잔액 변경 후 실패·입고 후 실패 → 재고·잔액·레코드 모두 롤백 확인
- 등록 성공 판정은 실제 커밋 완료 후에만
- 기존 수동 ERP API는 defer_commit 없이 기존 커밋 정책 유지(영향 없음)

## 9. 중복 방지·멱등성

- 동일 승인 중복 등록: approved→registering 원자적 전이의 rowcount로 동시 요청 중 하나만 진행
- 응답 유실 재시도: 동일 Idempotency-Key → 기존 등록 결과 반환(잔액·재고 이중 반영 없음)
- 다른 멱등키로 동일 승인 등록: 409 IDEMPOTENCY_CONFLICT
- 업무 서비스 자체 멱등(receive/create_transaction의 내부 idem_key `review:{id}:...`)과 이중 방어
- 매핑당 검토 1건 UniqueConstraint — 동일 문서의 중복 승인 경합 차단
- b2c_document는 file_id 기준 중복 문서 생성 선조회 차단

## 10. 권한

- 검토 생성·조회·수정: files 모듈 MEMBER 이상(viewer 차단)
- 승인·등록: **대상 업무 모듈의 쓰기 권한과 연결** — TARGET_MODULE 고정 매핑(expenses/purchases/sales/transactions/documents)
- 승인·등록 시점에 모듈 활성 상태를 최신 기준으로 재검증 — 승인 후 모듈 비활성화 시 등록 차단
- 교차 워크스페이스: 모든 조회·변경이 workspace_id 범위로 제한(404)

## 11. API — /api/v1/reviews

| 메서드·경로 | 설명 |
|---|---|
| POST /reviews | 매핑 기반 검토 생성(재사용 시 reused=true) |
| GET /reviews | 목록(status 필터) |
| GET /reviews/{id} | 상세 — 원본 문서·AI 추출값·매핑 결과·미리보기 포함 |
| GET /reviews/{id}/preview | 등록 영향 미리보기(읽기 전용) |
| PATCH /reviews/{id} | 사용자 수정(edits+version 필수) |
| POST /reviews/{id}/revalidate | 최신 데이터 재검증 |
| POST /reviews/{id}/approve | 승인(version 필수) |
| POST /reviews/{id}/reject | 반려(사유 필수) |
| POST /reviews/{id}/reopen | 반려·취소 재개 |
| POST /reviews/{id}/register | 등록(Idempotency-Key 헤더 지원) |
| GET /reviews/{id}/registration | 등록 결과·원본 증빙 연결 |

## 12. 실패·재시도 정책

- 등록 실패: 전체 롤백 후 register_failed + 오류 코드 기록(별도 트랜잭션)
- 재시도: register_failed에서 동일 멱등키로 재등록 가능 — 검증 통과 시 정상 등록
- registering 잔류: 커밋 전 중단 시 롤백되므로 approved/ register_failed로 복귀 — 영구 잠금 없음
- 치명적 검증 오류(fatal)는 사용자 확인만으로 우회 불가

## 13. 감사 로그

`review.create/edit/revalidate/approve/approval_invalidated/reject/reopen/register` — 워크스페이스 범위. OCR 원문·개인정보는 요약에 포함하지 않음. Decimal은 문자열 직렬화.

## 14. 원본 증빙 보호

- 등록된 업무의 원본 파일은 기존 참조 보호 정책으로 삭제 차단(personal_document file_id 참조)
- registration API의 evidence로 file/analysis/mapping/review 전체 추적

## 15. 4단계-6 프론트엔드 연동

- 타입·API 함수: `frontend/src/api/reviews.ts`(ReviewStatus/ImpactPreview/reviewsApi)
- 승인+등록은 사용자 명시적 동의로 하나의 UI 흐름으로 묶되, 서버에는 2개 호출로 분리
- 등록 후 캐시 무효화: `invalidateKeysForTarget(target_code)` 사용
- 원본 파일 미리보기: 기존 `/files/{id}/preview` 재사용(PDF 보안 정책 유지)


## 16. 실제 브라우저 운영 예시(2026-12-07 심야 검증)

### 정상 등록 흐름
1. AI 추출 누락·오인식이 있어도 원본 OCR과 근거를 비교해 사용자가 수정한다.
2. `수정 저장` 후 `최신 서버 검증`을 실행한다.
3. 오류가 없으면 `승인(등록 아님)`을 승인한다. 이 시점에는 실제 업무 데이터가 생성되지 않는다.
4. 영향 미리보기를 확인하고 `실제 업무 등록` → `실제 등록 실행`을 별도로 확정해야 등록된다.

### 실제 확인된 차단 사례
- 무효 날짜 `20226-12-15`는 서버가 임의 수정하지 않고 차단했다.
- LLM이 상품코드 `BRW-P1`을 발주번호로 오인한 경우 자동 발주 연결을 하지 않았다.
- 잔여 0인 BRW-P1에 70개 입고를 입력한 경우 최신 서버 검증과 승인 모두에서 `품목 입고 수량(70)이 잔여 수량(0.0)을 초과합니다`로 차단됐다.

### 등록 영향 차이
- 매입 발주 초안: draft 생성만, 자동 확정/입고 없음
- 매출 견적 초안: quote 생성만, 출고/수금/재고 변경 없음
- 기존 발주 입고: 입고 이력 생성 + 재고 증가 + 발주 상태 갱신
- 개인 카드 지출: 은행 자산과 분리된 카드 부채 증가
- 개인 문서함: 거래가 아니라 파일 연결 문서 생성

### 접근성 주의
현재 승인/등록 확인 모달은 Enter로 버튼 실행이 가능하지만 `role="dialog"`, `aria-modal`, Escape 닫기, 자동 포커스는 없다. 운영 사용자 안내 시 마우스/터치뿐 아니라 키보드만 사용하는 환경에서는 이 제한을 알고 있어야 한다.
