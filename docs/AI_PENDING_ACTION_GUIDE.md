# AI 업무 실행 제안(Pending Action) 가이드 — 5단계-4

## 1. 개요

AI 업무 비서는 자연어 업무 요청을 즉시 실행하지 않고 **실행 제안(pending action)**으로 변환한다.
제안은 사용자 검토·수정·승인 절차를 거치며, 승인만으로는 실제 업무가 실행되지 않는다.
실제 실행은 승인 후 별도 확인 UI와 실행 API를 통해 명시적으로 요청할 때만 수행된다.

## 2. 지원 업무 허용 목록(쓰기 도구 registry)

조회 도구(read-only registry 20종)와 완전히 분리된 쓰기 허용 목록이다.

### B2B (COMPANY, SOLE_PROPRIETOR)

| 코드 | 이름 | 위험 | 필수 필드 |
|---|---|---|---|
| b2b_create_customer | 거래처 등록 제안 | low | name |
| b2b_create_product | 상품 등록 제안 | low | sku, name |
| b2b_create_expense | 기업 경비 등록 제안 | medium | expense_date, amount |
| b2b_create_purchase_draft | 매입 발주 초안 제안 | medium | items |
| b2b_create_sale_quote | 매출 견적 초안 제안 | medium | customer_id, items |

### B2C (PERSONAL)

| 코드 | 이름 | 위험 | 필수 필드 |
|---|---|---|---|
| b2c_create_income | 개인 수입 등록 제안 | medium | txn_date, amount |
| b2c_create_expense | 개인 지출 등록 제안 | medium | txn_date, amount |
| b2c_create_schedule | 일정 등록 제안 | low | title, start_at |
| b2c_create_todo | 할 일 등록 제안 | low | title |

### 초기 지원 제외(고위험)

실제 입출고, 재고 조정, 수금, 삭제, 권한 변경, 송금, 결제, 잔액 직접 변경, 대량 작업은 허용 목록에 등록하지 않는다.

## 3. 자연어 → 제안 데이터 추출

- 의도 분류에서 `write_request`로 분류되면 LLM 구조화 추출(`extract.py`)을 수행한다.
- LLM은 필드 후보만 추출한다. 요청에 없는 정보는 임의 생성하지 않고 생략한다.
- 추출 결과는 서버 정제(`sanitize_fields`)를 거친다 — 스키마 외 키·ID 키·금지 키(sql/table/function/url/workspace_id/user_id/db)는 제거된다.
- 파싱 실패 시 제안을 만들지 않고 안내 메시지로 종료한다.

## 4. 서버 검증·계산

- 스키마는 형식·범위만 검증한다. 비즈니스 필수값 누락은 오류가 아니라 `needs_info` 상태 + 확인 요청(confirmations)이다.
- 금액 계산은 모두 서버가 수행한다: 공급가액 = Σ(수량×단가), 부가세 = 공급가액 × 10%(기존 매출·매입 서비스와 동일 정책), 총액 = 공급가액 + 부가세. Decimal 기반.
- 엔티티 해석(거래처·상품·계좌·카테고리): 정확 일치 1건만 확정하고, 동명 복수·부분 일치는 임의 선택하지 않고 후보와 함께 확인을 요청한다. 워크스페이스 격리가 적용된다.
- 유일 활성 계좌는 후보가 하나뿐이므로 명시 확인 없이 해석한다.

## 5. 상태 전이

```
needs_info ──수정──▶ pending_approval ──승인──▶ approved(미실행)
     ▲                    │
validation_failed ────────┤
                          ├──반려──▶ rejected
                          ├──취소──▶ cancelled
                          └──만료──▶ expired
```

- `needs_info`: 필수 정보 부족 — 사용자 수정으로 보완 가능
- `validation_failed`: 서버 검증 오류 — 수정 필요
- `pending_approval`: 승인 가능 상태
- `approved`: 승인 완료 — **실제 업무는 아직 실행되지 않음**. 별도 실행 확인이 필요
- `executing`: 명시적 실행 요청이 처리 중 — 상태 전이와 업무 생성이 같은 트랜잭션으로 진행
- `executed`: 실행 완료 — 결과 레코드와 기존 업무 화면 링크가 연결됨
- `execution_failed`: 실행 실패 — 업무 데이터는 롤백됐으며 같은 멱등키로 안전하게 재시도 가능
- `rejected`/`cancelled`/`expired`: 종료 상태(재승인 불가)
- `execution_pending`: 하위 호환용 예약 상태 — 현재 실행 경로에서는 사용하지 않음

## 6. 제안 버전·낙관적 잠금·승인 무효화

- 모든 제안은 `version`을 가지며 수정 시 1 증가한다.
- 수정·승인 요청은 `expected_version`을 요구한다. 불일치 시 409(VERSION_CONFLICT).
- 승인 시 `approval_hash`(action_type+payload+version 해시)를 기록한다.
- 승인 이후 수정하면 승인이 무효화된다 — approval_hash·승인자·승인 시각이 제거되고 상태가 되돌아간다.

## 7. 만료

- 제안은 생성 시점부터 72시간 후 만료한다.
- 만료된 제안 접근 시 410(Gone)으로 차단하고 상태를 expired로 지연 전이한다.
- `sweep_expired` 배치 정리 함수가 있다.

## 8. 멱등성·중복 방지

- 제안 생성은 idempotency_key를 지원한다(미지정 시 안전한 랜덤 생성).
- 같은 키+같은 데이터면 기존 제안을 반환하고, 같은 키+다른 데이터면 409(IDEMPOTENCY_CONFLICT).
- 이미 승인된 제안의 재승인은 409(ALREADY_APPROVED).

## 9. 감사 로그

생성·수정·승인·반려·취소·승인 무효화가 감사 로그에 기록된다.
승인 로그에는 "실제 업무는 아직 실행되지 않았습니다"가 명시된다.
