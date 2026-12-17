# dayribbon 연동 지시서 (ERP 측 검증 결과 포함, 2026-12-15)

> 두 프로젝트는 완전히 독립 — REST API·읽기 전용 토큰으로만 연동. 이 문서에 실제 토큰 값은 포함하지 않는다.

## 1. 접속 정보
- API 기본 주소: `https://ai-erp-platform.onrender.com`
- 인증: `Authorization: Bearer <토큰>` — 토큰 값은 ERP 저장소의 Git 제외 파일 `backend/.env.dayribbon-integration`에 보관(변수명 `ERP_INTEGRATION_TOKEN`). 사용자가 dayribbon 측 환경에 수동 전달 필요
- 테스트 기업: `company_id=180005` — `[TEST] dayribbon 연동검증 가상기업(반도체제조)` (전부 가상 데이터, `[TEST]` 접두사)
- dayribbon 환경변수 설정: `ERP_API_BASE_URL`, `ERP_INTEGRATION_TOKEN`, `ERP_TEST_WORKSPACE_ID`를 dayribbon의 로컬 환경 파일에 설정(실제 경로는 dayribbon 프로젝트 규칙에 따름)

## 2. 엔드포인트(실측)
| 경로 | 실측 |
|---|---|
| GET `/api/erp/v1/capabilities?company_id=180005` | 200 — `datasets` 키에 영역별 status(available/partial/unsupported)·date_basis |
| GET `/api/erp/v1/snapshots/latest?company_id=180005` | 200 — 스냅샷 생성·`snapshot_id` 반환(TTL 600초, DB 영속). 응답에 데이터 행은 없음 — areas로 조회 |
| GET `/api/erp/v1/areas/{area_key}?company_id=180005&snapshot_id=<id>` | snapshot_id **필수**(없으면 422). 먼저 snapshots/latest 호출이 순서 |

## 3. 테스트 데이터 구성(운영 API로 실제 등록)
- 거래처 5(매출처 3·공급처 2), 상품 5(반도체 가상 품목), 최근 6개월 매출 18건·매입 12건·경비 월 1건
- 추세 계수 1.0/1.2/0.9/1.3/1.1/1.4 — 증감 혼합, 입금은 완납/부분 40%/미납 혼합(미수금 거래처 2), 매입 입고→재고→출고 정합성 유지

## 4. ERP 측 검증 완료 항목
- 정상 토큰 200, 미인증 401, 잘못된 토큰 401, 미허용 기업 404 — 전부 PASS
- capabilities 응답 계약 일치(snapshot_supported, TTL 600초, latest-only)
- 감사 로그·요청 횟수 제한·토큰 해시 저장·만료/폐기 구조는 기존 회귀 검증 유지(10건 멱등 통과 이력)

## 5. 운영 검증 완료(2026-12-15, 커밋 92abd82)
- 이전 500 결함(입고 JSON 문자열 수량 변환 오류) 수정·배포 완료 — 운영 실측 snapshots/latest 200
- 실측 정합성: 매출 orders 18건 정확, 미수금 합계 84,502,000원이 ERP 업무 API와 정확히 일치, 재고 수량 정밀도 유지, cash_flow 18건
- 업무 변경 반영: 신규 매출 등록 후 다음 snapshots/latest 호출에 즉시 반영(18→19건) 확인 — latest 호출마다 신규 스냅샷 즉시 생성되며 TTL 600초는 스냅샷 자체의 유효기간. 갱신은 주기적 latest 호출로 충분
- **dayribbon 측 실연동 착수 가능 상태**

## 6. dayribbon 측 후속 검증(결함 수정 후)
어댑터 확인 → 운영 API 연결 → 스냅샷 수신 → BI 수치 비교 → 변경 후 갱신(TTL 600초 이내 캐시 — 갱신은 신규 snapshots/latest 호출) → 통합 분석 → 연결 실패 시 dayribbon 기존 기능 유지. 실패를 가짜 데이터로 위장 금지, 기업별 접근 제한 유지.

## 7. 데이터 완성도 보완(2026-12-17) — available 5→10

ERP 연동 API의 데이터 제공 범위가 보완됐다. 2026-12-17 운영 배포 완료 — 운영 API 실측으로 available 10·partial 4·unsupported 18 및 신규 승격 영역 필수 필드 충족 확인.

### 변경 전후 영역별 지원 상태
| 상태 | 변경 전 | 변경 후 |
|---|---|---|
| available | 5 (products·customers·suppliers·inventory_movements·receivables) | **10** (+orders·order_lines·deliveries·inventory·receipts) |
| partial | 9 | **4** (materials·purchase_orders·payables·cash_flow_events) |
| unsupported | 18 | 18 (변경 없음) |

### 승격된 데이터셋의 분석 활용
- **orders**: confirmation_date·supply_amount·tax_amount·total_amount(부가세 포함)·status·customer_id 모두 실제 값 — 매출 추이·월별 집계 가능
- **order_lines**: remaining_qty·delivered_qty·unit_price·currency 실제 값 — 출고 완료 라인은 remaining=0, 미출고는 remaining=ordered. 수주잔량(order backlog) 계산 가능
- **deliveries**: 라인 단위 전개 — order_line_id·delivered_qty·delivery_date 실제 값. 전량 출고 구조라 라인 delivered_qty=ordered_qty
- **inventory**: 상품 실제 단위로 on_hand 제공 — reserved_qty=0은 예약 개념 부재의 실제 값
- **receipts**: 실제 입고 라인 전개 + 미입고 발주 잔량은 status=expected로 구분

### supports_analysis() 수정 시 필요한 조건(dayribbon 측 작업)
dayribbon이 지표별로 필요한 데이터셋의 상태를 확인해 **지표 단위로 활성화**하는 방식을 권한다:
1. 매출 추이·매출 분석: orders(available)만으로 가능
2. 수주잔량·납품 분석: orders+order_lines+deliveries(모두 available)로 가능
3. 미수금: receivables(available, 기존과 동일)
4. 재고 분석: inventory+inventory_movements(available)로 수량 추이 가능 — 단 materials가 partial이라 **BOM·소요량 전개가 필요한 지표는 여전히 불가**
5. 채무(미지급금) 확정 분석: payables가 partial 유지 — 지급 추적 기능이 ERP에 없어 정확한 지급액 미제공. 상한 추정값을 확정값처럼 사용하지 말 것
6. 현금 흐름: cash_flow_events는 실제 수금·비용 지출만(partial) — 예정 현금·계좌 잔액 지표는 불가
7. 생산·품질·설비·인사·대출 관련 지표: unsupported 18종 — ERP에 기능 자체가 없어 제공 불가

### 데이터 집계 기준
- 금액: KRW, orders.total_amount는 부가세 포함 — 공급가 기준 집계가 필요하면 supply_amount 사용
- 날짜 기준: orders=confirmation_date(=issue_date), deliveries=delivery_date, receipts=received_date, inventory_movements=date
- 취소 거래(cancelled)는 모든 데이터셋에서 제외됨 — 집계 시 별도 필터 불필요
- 견적은 orders에서 status=quotation으로 분리 제공 — 확정 매출 집계 시 제외 필요
- 데이터 없음과 실제 0: 행이 없으면 데이터 없음, 수량 0은 실제 0

### 정합성 검증 기준(갱신된 실측값은 배포 후 확인)
운영 실측(2026-12-17 배포 후): 매출 orders 19건·미수금 84,832,000원 일치·출고 완료 라인 19건 remaining_qty=0·supply+tax=total 19/19 일치 확인 — dayribbon은 이 기준으로 대조.
