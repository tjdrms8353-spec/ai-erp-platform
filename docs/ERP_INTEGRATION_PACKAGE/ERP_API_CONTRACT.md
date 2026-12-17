# ERP API 계약서 v1.0 — 팀 협의 및 구현 기준안
작성: 2026-12-10 | 대상: Final-project ↔ ERP 백엔드

## 1. 범위와 책임
첨부 ERP_DATA_REQUIREMENTS.md(2026-12-10 조사본)의 현재 소비자 계약을 기반으로 제안한다. ERP 실제 DB·인증·스냅샷 구현은 미확인이다. 아래 REST 경로와 상태 규격은 신규 제안이며 팀원 확인 후 확정한다. 기존 ERP DB 구조나 UI 변경은 요구하지 않는다. ERP는 원천 업무 데이터와 정규화 조회 결과를 제공하고 Final-project는 분석·KPI·AI·시뮬레이션을 담당한다. 내부 FinancialMonthly/ProductMonthly/CustomerMonthly는 유지하며 회계 매출과 ERP 계약/납품액을 합산하지 않는다.

P0 20종은 전체 핵심 분석 재현 목표, P1 5종은 보완, P2 7종은 선택이다. ERP에 없는 기능을 개발 완료한 것처럼 표시하거나 수치를 생성하지 않는다. P0라도 미지원이면 명시하고 가능한 영역부터 연동한다. P2 독립 배열은 요구하지 않지만 다른 배열이 참조하는 ID는 유지한다.

## 2. REST 계약 (제안)
HTTPS, UTF-8 JSON, 읽기 전용. API base URL은 팀원이 전달한다. 경로는 `/api/erp/v1` 접두사 사용. ERP는 서버 간 인증을 제공하고 Final-project는 활성 사용자/기업 멤버십과 회사별 연결 설정을 검증한다. 예시 인증 `Authorization: Bearer <server-token>`; 실제 인증 방식은 협의하며 토큰은 서버 환경변수/보안 저장소에서 관리한다. 브라우저에 ERP 자격증명을 전달하지 않는다. company_id는 ERP 기업 식별자이며 내부 기업 ID와 서버에서 매핑하고 ERP 자체도 토큰의 허용 기업을 확인한다.

| 메서드/경로 | 요청 | 응답 |
|---|---|---|
| GET /api/erp/v1/capabilities | company_id 필수 | schema_version, company_id, source, generated_data, datasets별 지원 상태, latest_as_of, snapshot_supported |
| GET /api/erp/v1/snapshots/latest | company_id 필수, as_of 선택 | snapshot_id, as_of_date, version, observed_from/to, forecast_from/to, generated_at, company_id, source, generated_data |
| GET /api/erp/v1/areas/{area_key} | company_id, snapshot_id 필수; start_date/end_date 선택; limit=100(1~500), offset=0(0 이상) | area_key, records, pagination, metadata |

영역 조회는 동일 snapshot_id의 불변 데이터와 안정적인 정렬(dataset_id, 데이터셋 고유키)을 사용한다. snapshot_id가 만료되면 409로 전체 조회를 다시 시작하도록 한다. 기존 소비자는 500행씩 끝까지 읽는다. 중간 빈 페이지, 총계 변경, 중복 키는 오류 처리한다. 서버가 과거 스냅샷을 지원하지 않으면 최신 기준일만 제공하고 다른 기준일에는 404; 최신 데이터를 과거 값으로 위장하지 않는다. 스냅샷 고정이 불가능하면 capability에 명시하고 일관성이 필요한 종합 분석은 검증 전 제한한다.

records는 평탄한 행 배열이며 각 행에 dataset_id를 추가한다. pagination은 offset, limit, total_filtered(해당 영역의 필터 적용 전체 행 수), has_more, next_offset(null 가능). metadata는 snapshot 응답 필드와 datasets 맵을 포함한다. 각 dataset 메타는 status(available/unsupported/partial/error), total_filtered(정상 0건은 0, 미확보는 null), unit/currency/observation_type(복합이면 mixed), date_basis를 포함한다. 전체 dataset 상태는 모든 페이지에 동일하게 제공한다. 정상 0건과 미지원은 반드시 구분한다. partial/error 데이터는 완전한 분석에 사용하지 않는다. source=erp, generated_data=false는 실원천에만 사용한다. ERP 자체 테스트 데이터는 generated_data=true와 별도 출처로 명시하고 운영 실제 데이터로 사용하지 않는다.

HTTP 200 정상 조회(빈 배열 포함), 400 잘못된 기간/offset/limit, 401 인증 실패, 403 기업 접근 불가, 404 없는 기업/영역/스냅샷, 409 만료·일관성 충돌, 422 입력 형식 오류, 429 요청 제한, 503 원천 불가. 오류 JSON은 error.code, error.message, request_id; SQL/토큰 등 민감정보 제외. 실패를 정상 빈 응답으로 숨기지 않는다.

## 3. 기간 및 자료형
기준일은 Asia/Seoul 업무 날짜(실제 ERP 시간대 다르면 협의), 날짜 YYYY-MM-DD, 월 YYYY-MM, 타임스탬프 ISO 8601 offset 포함. 기준일 현재의 잔액/미결제/예약을 제공하며 미래 전망은 기준일 다음날~91일, 납기 전망 +30일. 완료 월 실적은 최소 최근 6개월 목표(가용 범위 명시); 시연 날짜 고정 금지. 날짜 필터 미지정 시 스냅샷 내 전체 범위. 선택 필터는 양끝 포함, 날짜 없는 마스터 및 기준일 스냅샷 행은 보존; 참조 행이 잘리지 않도록 분석 호출은 기본적으로 필터 없이 전체 페이지를 소비한다. 기간 필터는 데이터셋마다 아래 날짜 기준을 사용한다. 참조가 누락되는 제한 조회는 분석 전체 입력으로 사용하지 않는다.

문자열 ID는 안정적이고 회사/데이터셋 내 유일, 필요시 복합키 정규화. 금액은 JSON number(원화 원 단위, 외화 계약 통화 단위), 수량은 JSON number(소수 필요 시 허용), 불리언은 true/false, 결측은 null(0으로 대체 금지). 실제 소비자에서 정수 필드의 소수 지원은 연동 담당이 확인한다. 금리는 연 % (4.2=4.2%). 통화 ISO 4217, 수량 단위 동일화. 필수 계산 필드 누락은 부분/오류 상태로 보고. 데이터셋별 필드표의 필/선/원은 조사 결과의 소비 여부이며, 이 계약에서는 안정 ID/참조/날짜/통화/단위도 해당 데이터가 있으면 필수로 공급한다. 원 필드는 대체로 선택이며 원천 추적과 중복 방지에 필요한 ID는 예외다.

## 4. 정합성 및 상태 매핑
- 주문 confirmed=true, confirmation_date<=기준일, 취소 제외. planned 별도. 실제 납품 완료 기록만 deliveries에 제공(취소/반품은 별도 협의). 주문행/납품량과 계약 단가를 일치시킨다.
- 발주 상태는 confirmed, received, planned, cancelled 등 의미를 명시. 미확정 입고를 확정 expected 입고와 혼합 금지. 부분입고 시 미래 expected_qty는 잔여 예정량만. 현재 소비자의 발주 상태 재검증 부족은 Final-project에서 보완한다.
- 재고 available=on_hand-reserved; 자재별 예약 합계와 소요량 예약 대사. BOM 1,000개당 소요량으로 환산, 단위 일치, 유효 BOM은 기준일/계획에 맞게 ERP가 선정(현 소비자는 다중 버전 선택 미지원). 포장 수량 양수. 안전재고 보충과 실제 부족 해소는 별개.
- 현금은 KRW 가용 잔액 + cash_flow_events 단일 원장만 합산. aggregation_key 유일, amount_krw 양수 및 direction=inflow/outflow. source_type은 receivable/payable/debt_schedule/debt_schedule_interest/obligation/capex_plan. source_id는 안정적 원천 ID. 이미 잔액에 반영된 이벤트·취소·중복 제외. forecast_included 및 confirmed의 의미를 명시하고 현재 코드가 이 플래그를 직접 필터하지 않는 문제는 Final-project에서 보완. 계획 투자 등은 별도 시나리오로 구분하며 확정으로 위장 금지. 원장 생성이 ERP에서 불가능하면 원천 일정과 매핑 규칙을 전달해 Final-project 정규화 여부 협의(중복 생성 금지).
- 채권/채무는 미결제 잔액 양수, paid/settled/cancelled/closed 제외; 확정/계획 별도. 발주 참조 없는 채무 허용. 외화 원장 중복 방지는 주문/발주/청구서의 동일 경제 사건 매핑 및 included_in_krw_cash_forecast 플래그로 보장. USD 외 통화 자동환산 및 헤지 분석은 현재 미지원.
- 실제 상태에는 demo 접미사를 강제하지 않는다. 예: received_demo→received, open_demo→open, fixed_demo→fixed, confirmed_future_demo→confirmed, planned_future_demo→planned. 기존 소비자의 상태 비교는 Final-project에서 명시적 매핑/테스트한다. 기존 시연 전용 필드명 *_demo_krw는 P1 호환 이름일 뿐 실제 값은 생성으로 표시하지 않는다. 내부 행 ID가 필요한 순이익 보완은 팀 간 매핑 전 미지원 가능.
- 제품/고객/공급사/자재/주문/주문행/발주/입고/생산계획/작업지시/채권/채무/대출 ID의 참조 무결성 유지. 납품 및 발주 금액은 회계 매출/비용과 별개. 과거 저장된 분석과 스냅샷은 수정하지 않는다.

## 5. 데이터셋 목록 및 날짜 기준
| 영역 | dataset_id | 우선 | 날짜 기준 |
|---|---|---|---|
| orders | `products` | P2 | 기준일 스냅샷/마스터 |
| orders | `customers` | P2 | 기준일 스냅샷/마스터 |
| orders | `orders` | P0 | confirmation_date (미확정 order_date) |
| orders | `order_lines` | P0 | 부모 주문 기준 |
| orders | `deliveries` | P0 | delivery_date |
| purchasing_inventory_bom | `suppliers` | P0 | 기준일 스냅샷/마스터 |
| purchasing_inventory_bom | `materials` | P0 | 기준일 스냅샷/마스터 |
| purchasing_inventory_bom | `inventory` | P0 | 기준일 스냅샷/마스터 |
| purchasing_inventory_bom | `bom` | P0 | 기준일 스냅샷/마스터 |
| purchasing_inventory_bom | `purchase_orders` | P0 | order_date |
| purchasing_inventory_bom | `receipts` | P0 | received_date 또는 expected_date (상태별) |
| purchasing_inventory_bom | `inventory_opening` | P1 | as_of |
| purchasing_inventory_bom | `inventory_movements` | P2 | date |
| purchasing_inventory_bom | `production_material_requirements` | P0 | 부모 계획 week_start |
| production_quality_delivery | `production_history` | P0 | period (월 범위 교차) |
| production_quality_delivery | `production_plans` | P0 | week_start |
| production_quality_delivery | `work_orders` | P2 | period 또는 week_start |
| production_quality_delivery | `quality_records` | P1 | period |
| production_quality_delivery | `equipment_utilization` | P0 | period |
| cash_flow | `cash_accounts` | P0 | 기준일 스냅샷/마스터 |
| cash_flow | `cash_flow_events` | P0 | date |
| cash_flow | `scheduled_obligations` | P1 | due_date |
| cash_flow | `balance_sheet_supplement` | P1 | 기준일 스냅샷/마스터 |
| cash_flow | `income_statement_supplement` | P1 | period |
| lending_receivables_payables | `loan_contracts` | P0 | 기준일 스냅샷/마스터 |
| lending_receivables_payables | `debt_schedules` | P0 | due_date |
| lending_receivables_payables | `receivables` | P0 | 기준일 미결제 전체 (due_date는 표시) |
| lending_receivables_payables | `payables` | P0 | 기준일 미결제 전체 |
| lending_receivables_payables | `foreign_exposures` | P0 | 기준일 미결제/미정산 전체 |
| workforce_equipment | `departments` | P2 | 기준일 스냅샷/마스터 |
| workforce_equipment | `labor_summaries` | P2 | period |
| workforce_equipment | `capex_plans` | P2 | planned_date |

## 6. 상세 필드 (조사본 기반)
필=계산/조인 필요, 선=보완/표시 또는 조건부 필수, 원=현재 직접 미사용. `?`는 조사본에서 키 누락 관측, null은 명시적 결측. 예시 상태·타입은 원본 시연 관측이며 실제 API 규격은 위 상태 매핑과 자료형 규칙을 우선한다. 예시는 ERP_API_SAMPLE.json 참조. 아래는 실제 코드 의존성 근거로 유지하며 시연 행 수와 ID 후보는 운영 한도가 아니다.

### products · P2

제품 참조 마스터. 계산은 주문행·생산행의 제품 ID와 표시명을 사용한다. 영역 `orders` · 3건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `product_id`.

- **원** `product_id: string`, `product_name: string`, `reference_only: boolean`, `unit: string`
- 시연 지원값 관측: `unit` `"ea"`.

### customers · P2

고객 참조 마스터. ERP 분석은 주문·채권의 고객 ID를 사용하고 내부 매출 집중도는 별도 내부 DB를 사용한다. 영역 `orders` · 5건 · 단위 customer · 통화 행 단위 또는 해당 없음 · 키 후보 `customer_id`.

- **원** `country_code: string`, `customer_id: string`, `customer_name: string`, `reference_only: boolean`

### orders · P0

수주 원본. 외화 매출 연결에는 customer_id와 계약금액이 조건부 필수다. 영역 `orders` · 46건 · 단위 KRW 또는 계약 통화 · 통화 행 단위 또는 해당 없음 · 키 후보 `order_id`.

- **필** `confirmation_date: null/YYYY-MM-DD?`, `confirmed: boolean`, `currency: string`, `order_id: string`, `status: string`, `total_amount: integer/null`
- **선** `customer_id: string`, `customer_name: string`, `promised_delivery_date: null/YYYY-MM-DD`
- **원** `amount_krw: integer/null?[KRW]`, `country_code: string?`, `expected_confirmation_date: null/YYYY-MM-DD?`, `fx_rate: null/number?`, `order_date: YYYY-MM-DD`, `payment_terms_days: integer?`, `scenario_status: string`
- 시연 지원값 관측: `confirmed` `false`, `true`; `currency` `"KRW"`, `"USD"`; `scenario_status` `"confirmed_future_demo"`, `"historical_demo"`, `"planned_future_demo"`; `status` `"cancelled"`, `"completed"`, `"confirmed"`, `"partially_delivered"`, `"planned"`, `"quotation"`.

### order_lines · P0

수주잔량·제품별 주문액·납품 계약가. line_amount 누락 시 잔량×단가로 대체한다. 영역 `orders` · 69건 · 단위 unit / currency · 통화 행 단위 또는 해당 없음 · 키 후보 `order_line_id`.

- **필** `currency: string`, `order_id: string`, `order_line_id: string`, `product_id: string`, `remaining_qty: integer`, `unit_price: integer`
- **선** `line_amount: integer`, `product_name: string`, `unit: string`
- **원** `amount_krw: integer/null?[KRW]`, `delivered_qty: integer`, `fx_rate: null/number?`, `ordered_qty: integer`, `scenario_status: string?`
- 시연 지원값 관측: `currency` `"KRW"`, `"USD"`; `scenario_status` `"confirmed_future_demo"`, `"planned_future_demo"`; `unit` `"ea"`.

### deliveries · P0

납품 실적. 납기율은 납품 행 단위이며 status는 현재 필터에서 읽지 않는다. 영역 `orders` · 30건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `delivery_id`.

- **필** `delivered_qty: integer`, `delivery_date: YYYY-MM-DD`, `order_id: string`, `order_line_id: string`
- **원** `delivery_id: string`, `status: string`
- 시연 지원값 관측: `status` `"delivered_demo"`.

### suppliers · P0

구매 계산에서 데이터셋 존재를 요구한다. 명칭이 없으면 공급사 ID를 참조할 수 있다. 영역 `purchasing_inventory_bom` · 4건 · 단위 supplier · 통화 행 단위 또는 해당 없음 · 키 후보 `supplier_id`.

- **필** `supplier_id: string`
- **선** `supplier_name: string`
- **원** `country: string`, `demo_only: boolean`

### materials · P0

자재·구매 포장 단위. 원가·환산 메모는 직접 계산하지 않는다. 영역 `purchasing_inventory_bom` · 3건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `material_id`.

- **필** `material_id: string`, `purchase_pack_size: integer`, `purchase_pack_unit: string`
- **선** `material_name: string`, `supplier_id: string`, `supplier_lead_days: integer`
- **원** `assumption_note: string`, `consumption_unit: string`, `demo_standard_unit_cost_krw: integer[KRW]`, `unit: string`, `unit_conversion_note: string`
- 시연 지원값 관측: `consumption_unit` `"kg"`, `"lot"`; `purchase_pack_unit` `"kg"`, `"lot"`; `unit` `"kg"`, `"lot"`.

### inventory · P0

기준일 재고. 평가단가가 빠지면 재고자산 금액만 미확보 처리한다. 영역 `purchasing_inventory_bom` · 3건 · 단위 material unit · 통화 행 단위 또는 해당 없음 · 키 후보 `material_id + as_of`.

- **필** `as_of: YYYY-MM-DD`, `available_qty: integer`, `material_id: string`, `on_hand_qty: integer`, `reserved_qty: integer`, `safety_stock_qty: integer`, `unit: string`
- **선** `valuation_unit_cost_krw: integer[KRW]`
- **원** `current_shortage_qty: integer`, `material_name: string`, `reorder_lead_days: integer`
- 시연 지원값 관측: `unit` `"kg"`, `"lot"`.

### bom · P0

제품 1,000개당 자재량. 유효일·버전 선택은 현재 미구현이다. 영역 `purchasing_inventory_bom` · 9건 · 단위 material unit / 1,000 products · 통화 행 단위 또는 해당 없음 · 키 후보 `bom_id / product_id + material_id`.

- **필** `material_id: string`, `material_unit: string`, `product_id: string`, `usage_per_1000_products: number`
- **원** `assumption_note: string`, `bom_id: string`, `effective_from: YYYY-MM-DD`, `material_name: string`, `product_name: string`
- 시연 지원값 관측: `material_unit` `"kg"`, `"lot"`.

### purchase_orders · P0

구매 집계 금액·단가는 집계별 조건부 필수이며 외화 원천 ID 검증에도 사용한다. 영역 `purchasing_inventory_bom` · 21건 · 단위 KRW / contract currency · 통화 행 단위 또는 해당 없음 · 키 후보 `purchase_order_id`.

- **필** `currency: string`, `material_id: string`, `order_date: YYYY-MM-DD`, `ordered_qty: integer`, `purchase_order_id: string`, `status: string`, `unit: string`
- **선** `amount_contract_currency: integer?`, `amount_krw: integer/null[KRW]`, `expected_receipt_date: YYYY-MM-DD?`, `supplier_id: string`, `unit_price: integer`
- **원** `applied_fx_rate: null?`, `forecast_cash_included: boolean?`, `material_name: string`, `payment_due_date: YYYY-MM-DD?`, `payment_terms: string?`, `scenario_status: string`
- 시연 지원값 관측: `currency` `"KRW"`, `"USD"`; `forecast_cash_included` `false`, `true`; `scenario_status` `"confirmed_future_demo"`, `"historical_demo"`; `status` `"confirmed"`, `"received"`; `unit` `"kg"`, `"lot"`.

### receipts · P0

예정 입고의 예정일·수량과 실제 입고의 입고일·실수량은 각각 조건부 필수다. 영역 `purchasing_inventory_bom` · 21건 · 단위 material unit · 통화 행 단위 또는 해당 없음 · 키 후보 `receipt_id`.

- **필** `material_id: string`, `purchase_order_id: string`, `receipt_id: string`, `status: string`, `unit: string`
- **선** `expected_date: YYYY-MM-DD?`, `expected_qty: integer?`, `received_date: YYYY-MM-DD?`, `received_qty: integer?`
- 시연 지원값 관측: `status` `"expected"`, `"received_demo"`; `unit` `"kg"`, `"lot"`.

### inventory_opening · P1

음수 기초재고 진단에만 사용한다. 없으면 이력을 확인하지 않은 상태다. 영역 `purchasing_inventory_bom` · 3건 · 단위 material unit · 통화 행 단위 또는 해당 없음 · 키 후보 `material_id + as_of`.

- **선** `material_id: string`, `opening_qty: number`
- **원** `as_of: YYYY-MM-DD`, `scenario_status: string`, `unit: string`
- 시연 지원값 관측: `scenario_status` `"historical_demo"`; `unit` `"kg"`, `"lot"`.

### inventory_movements · P2

과거 재고 이동 이력. 현재고 예측의 직접 입력으로 사용하지 않는다. 영역 `purchasing_inventory_bom` · 39건 · 단위 material unit · 통화 행 단위 또는 해당 없음 · 키 후보 `movement_id`.

- **원** `date: YYYY-MM-DD`, `material_id: string`, `movement_id: string`, `movement_type: string`, `quantity: integer/number`, `scenario_status: string`, `source_id: string`, `source_type: string`, `unit: string`
- 시연 지원값 관측: `movement_type` `"opening_balance"`, `"production_consumption"`, `"receipt"`; `scenario_status` `"historical_demo"`; `source_type` `"demo_opening_stock"`, `"production_requirement"`, `"receipt"`; `unit` `"kg"`, `"lot"`.

### production_material_requirements · P0

계획별 자재 소요와 예약량. 작업지시 ID는 결과 추적용이다. 영역 `purchasing_inventory_bom` · 117건 · 단위 mixed · 통화 행 단위 또는 해당 없음 · 키 후보 `requirement_id`.

- **필** `material_id: string`, `plan_id: string`, `product_id: string`, `required_qty: number`, `requirement_id: string`, `reserved_qty: number`, `unit: string`, `work_order_id: string`
- **원** `observation_type: string`, `reservation_basis: string`, `scenario_status: string`
- 시연 지원값 관측: `observation_type` `"calculated"`; `scenario_status` `"planned_future_demo"`; `unit` `"kg"`, `"lot"`.

### production_history · P0

완료 월 생산 달성률과 품질 대사. 영역 `production_quality_delivery` · 18건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `production_record_id / period + product_id`.

- **필** `defect_qty: integer`, `good_qty: integer`, `period: YYYY-MM`, `planned_qty: integer`, `produced_qty: integer`, `product_id: string`
- **선** `product_name: string`, `unit: string`
- **원** `production_record_id: string`, `scenario_status: string`, `work_order_id: string`
- 시연 지원값 관측: `scenario_status` `"historical_demo"`; `unit` `"ea"`.

### production_plans · P0

미래 생산 및 자재 수요. 주문행 연결은 재고 계산에 필요하다. 영역 `production_quality_delivery` · 39건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `plan_id`.

- **필** `linked_order_line_id: string`, `plan_id: string`, `planned_qty: integer`, `product_id: string`, `week_start: YYYY-MM-DD`, `work_order_id: string`
- **선** `planned_completion_date: YYYY-MM-DD`, `product_name: string`, `scenario_status: string`, `unit: string`
- 시연 지원값 관측: `scenario_status` `"planned_future_demo"`; `unit` `"ea"`.

### work_orders · P2

독립 작업지시 배열 조회만 지원. 분석은 계획·소요량에 이미 붙은 작업지시 ID를 참조한다. 영역 `production_quality_delivery` · 57건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `work_order_id`.

- **원** `bom_id: string`, `linked_order_line_id: string?`, `order_line_ids: array?`, `period: YYYY-MM?`, `plan_id: string?`, `planned_completion_date: YYYY-MM-DD?`, `planned_qty: integer`, `produced_qty: integer?`, `product_id: string`, `product_name: string?`, `scenario_status: string`, `status: string?`, `week_start: YYYY-MM-DD?`, `work_order_id: string`
- 시연 지원값 관측: `scenario_status` `"historical_demo"`, `"planned_future_demo"`; `status` `"planned"`.

### quality_records · P1

불량률·수율. 빠지거나 생산과 불일치하면 수율을 미확보 또는 부분 처리한다. 영역 `production_quality_delivery` · 18건 · 단위 unit · 통화 행 단위 또는 해당 없음 · 키 후보 `quality_record_id / period + product_id`.

- **필** `defect_qty: integer`, `good_qty: integer`, `period: YYYY-MM`, `produced_qty: integer`, `product_id: string`
- **선** `rework_qty: integer`, `scrap_qty: integer`
- **원** `quality_record_id: string`, `scenario_status: string`
- 시연 지원값 관측: `scenario_status` `"historical_demo"`.

### equipment_utilization · P0

설비 가동률. 현 구현은 배열 부재 시 생산 분석 전체를 미확보 처리하므로 P0로 분류했다. 영역 `production_quality_delivery` · 18건 · 단위 hour · 통화 행 단위 또는 해당 없음 · 키 후보 `equipment_record_id / period + equipment_group + product_id`.

- **필** `period: YYYY-MM`, `planned_hours: integer[시간]`, `run_hours: number[시간]`
- **선** `downtime_hours: number[시간]`, `equipment_group: string`
- **원** `equipment_record_id: string`, `product_id: string`, `scenario_status: string`
- 시연 지원값 관측: `scenario_status` `"historical_demo"`.

### cash_accounts · P0

13주 현금 전망의 시작 잔액. 행 as_of는 보관하지만 계산 함수는 패키지 기준일을 신뢰한다. 영역 `cash_flow` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `account_id + as_of`.

- **필** `available_balance: integer`, `currency: string`
- **원** `account_id: string`, `account_name: string`, `as_of: YYYY-MM-DD`, `book_balance: integer`, `generated_data: boolean`, `restricted_balance: integer`
- 시연 지원값 관측: `currency` `"KRW"`.

### cash_flow_events · P0

단일 전망 이벤트 원장. source_id는 시뮬레이션 옵션 및 외화 중복 억제에 필요하다. 영역 `cash_flow` · 23건 · 단위 KRW · 통화 KRW · 키 후보 `cash_event_id / aggregation_key`.

- **필** `aggregation_key: string`, `amount_krw: integer[KRW]`, `currency: string`, `date: YYYY-MM-DD`, `direction: string`, `source_type: string`
- **선** `source_id: string`
- **원** `amount: integer`, `cash_event_id: string`, `confirmed: boolean`, `forecast_included: boolean`, `note: string`, `scenario_status: string`, `transaction_type: string`
- 시연 지원값 관측: `confirmed` `false`; `currency` `"KRW"`; `direction` `"inflow"`, `"outflow"`; `forecast_included` `true`; `scenario_status` `"scheduled_demo"`; `source_type` `"capex_plan"`, `"debt_schedule"`, `"debt_schedule_interest"`, `"obligation"`, `"payable"`, `"receivable"`; `transaction_type` `"capex_payment"`, `"loan_interest"`, `"loan_principal"`, `"operating_payment"`, `"payroll"`, `"purchase_order_payment"`, `"receivable_collection"`, `"supplier_payment"`.

### scheduled_obligations · P1

AI Context 일정 근거. base 전망은 이 배열이 아니라 정규화된 obligation 이벤트를 가산한다. 영역 `cash_flow` · 7건 · 단위 KRW · 통화 KRW · 키 후보 `obligation_id`.

- **선** `amount: integer`, `currency: string`, `due_date: YYYY-MM-DD`, `obligation_type: string`, `scenario_status: string?`, `status: string?`
- **원** `exclude_from_expense_sum: boolean?`, `obligation_id: string`, `overlap_group: string?`
- 시연 지원값 관측: `currency` `"KRW"`; `obligation_type` `"capex"`, `"payroll"`, `"tax_and_operating_cost"`; `scenario_status` `"scheduled_demo"`; `status` `"proposed"`.

### balance_sheet_supplement · P1

채권·채무 재무상 잔액을 병기한다. 다른 필드는 보조 잔액 객체로 전달되며 내부 재무 비율을 대체하지 않는다. 영역 `cash_flow` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `as_of`.

- **필** `as_of: YYYY-MM-DD`
- **선** `accounts_payable_krw: integer[KRW]`, `accounts_receivable_krw: integer[KRW]`
- **원** `accrued_payroll_krw: integer[KRW]`, `cash_krw: integer[KRW]`, `equity_krw: integer[KRW]`, `fixed_assets_net_krw: integer[KRW]`, `generated_data: boolean`, `inventory_value_krw: integer[KRW]`, `loan_principal_krw: integer[KRW]`, `other_accruals_krw: integer[KRW]`, `total_assets_krw: integer[KRW]`, `total_liabilities_and_equity_krw: integer[KRW]`

### income_statement_supplement · P1

내부 순이익이 없고 대사에 성공할 때만 재계산한다. 저장된 net_income_calculated_krw는 그대로 쓰지 않는다. 영역 `cash_flow` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `period + internal_financial_record_id`.

- **필** `income_tax_demo_krw: integer[KRW]`, `interest_expense_demo_krw: integer[KRW]`, `internal_financial_record_id: integer`, `internal_operating_profit_reference_krw: integer[KRW]`, `internal_revenue_reference_krw: integer[KRW]`, `other_nonoperating_income_demo_krw: integer[KRW]`, `period: YYYY-MM`
- **원** `calculation_basis: string`, `exclude_internal_revenue_and_operating_profit_from_reaggregation: boolean`, `generated_data: boolean`, `net_income_calculated_krw: integer[KRW]`, `source_categories: array`

### loan_contracts · P0

대출 설명과 금리 영향. 일정을 별도 연결하며 최초 원금은 현 계산에서 쓰지 않는다. 영역 `lending_receivables_payables` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `loan_id`.

- **필** `loan_id: string`, `rate_type: string`
- **선** `annual_rate_pct: number[%]`, `currency: string`, `lender: string`, `maturity_date: YYYY-MM-DD`, `outstanding_principal: integer`
- **원** `demo_only: boolean`, `original_principal: integer`
- 시연 지원값 관측: `currency` `"KRW"`; `rate_type` `"fixed_demo"`.

### debt_schedules · P0

원리금 일정·AI 근거. 현금 전망엔 별도 현금 이벤트로 반영한다. 영역 `lending_receivables_payables` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `schedule_id / loan_id + due_date`.

- **필** `due_date: YYYY-MM-DD`, `interest_due: integer`, `loan_id: string`, `principal_due: integer`
- **선** `currency: string`, `principal_after: integer`, `principal_before: integer`, `scenario_status: string`
- **원** `schedule_id: string`
- 시연 지원값 관측: `currency` `"KRW"`; `scenario_status` `"scheduled_demo"`.

### receivables · P0

채권 잔액과 에이징. due_date가 없으면 미확인 버킷이다. 주문 연결은 원천 추적용이다. 영역 `lending_receivables_payables` · 6건 · 단위 KRW · 통화 KRW · 키 후보 `invoice_id`.

- **필** `confirmed: boolean`, `currency: string`, `customer_id: string`, `invoice_id: string`, `remaining_amount: integer`, `status: string`
- **선** `customer_name: string`, `due_date: YYYY-MM-DD`, `invoice_date: YYYY-MM-DD`
- **원** `invoice_amount: integer`, `source_order_id: string`
- 시연 지원값 관측: `confirmed` `true`; `currency` `"KRW"`; `status` `"open_demo"`.

### payables · P0

채무 잔액과 에이징. purchase_order_id와 overlap_group은 원천 추적용이며 에이징 계산에서 중복 제거 키로 쓰지 않는다. 영역 `lending_receivables_payables` · 8건 · 단위 KRW · 통화 KRW · 키 후보 `bill_id`.

- **필** `bill_id: string`, `confirmed: boolean`, `currency: string`, `remaining_amount: integer`, `status: string`, `supplier_id: string`
- **선** `due_date: YYYY-MM-DD`, `invoice_date: YYYY-MM-DD`
- **원** `bill_amount: integer`, `overlap_group: string?`, `purchase_order_id: string?`
- 시연 지원값 관측: `confirmed` `true`; `currency` `"KRW"`; `status` `"open_demo"`.

### foreign_exposures · P0

외화 노출과 민감도. 매출 또는 구매 원천 ID 중 해당하는 하나와 조건에 맞는 고객 ID가 필요하다. 환산 입력은 Finance 관측값이다. 영역 `lending_receivables_payables` · 2건 · 단위 USD / contract currency · 통화 행 단위 또는 해당 없음 · 키 후보 `exposure_id`.

- **필** `amount_contract_currency: integer`, `contract_currency: string`, `customer_id: string?`, `exposure_id: string`, `exposure_type: string`, `purchase_order_id: string?`, `source_order_id: string?`, `status: string`
- **선** `expected_settlement_date: YYYY-MM-DD`, `hedge_status: string`, `included_in_krw_cash_forecast: boolean`
- **원** `applied_fx_rate: null`, `counterparty: string`, `expected_invoice_date: YYYY-MM-DD`, `material_id: string?`, `valuation_krw: null[KRW]`
- 시연 지원값 관측: `contract_currency` `"USD"`; `exposure_type` `"contracted_receivable"`, `"purchase_order_payable"`; `hedge_status` `"unknown"`; `included_in_krw_cash_forecast` `false`; `status` `"confirmed_future_demo"`, `"planned_future_demo"`.

### departments · P2

조직 마스터. 독립 시연 조회는 가능하지만 분석은 읽지 않는다. 영역 `workforce_equipment` · 5건 · 단위 person · 통화 행 단위 또는 해당 없음 · 키 후보 `department_id`.

- **원** `department_id: string`, `department_name: string`, `headcount: integer`

### labor_summaries · P2

인원·근무시간·인건비. 현재 수익성은 내부 월별 인건비로 계산한다. 영역 `workforce_equipment` · 30건 · 단위 hour / KRW · 통화 행 단위 또는 해당 없음 · 키 후보 `period + department_id`.

- **원** `accounting_scope: string`, `department_id: string`, `department_name: string`, `exclude_from_internal_financial_sum: boolean`, `exclude_from_total_cost: boolean`, `headcount: integer`, `labor_cost_krw: integer[KRW]`, `overlap_group: string`, `overtime_hours: integer[시간]`, `period: YYYY-MM`, `regular_hours: integer[시간]`

### capex_plans · P2

독립 투자계획 배열을 현 계산이 읽지 않는다. 투자 전망 기능을 제공하려면 같은 ID를 참조하는 cash_flow_events의 capex_plan 이벤트가 필요하다. 영역 `workforce_equipment` · 1건 · 단위 KRW · 통화 KRW · 키 후보 `capex_id`.

- **원** `amount_krw: integer[KRW]`, `capex_id: string`, `decision_required: boolean`, `description: string`, `planned_date: YYYY-MM-DD`, `scenario_status: string`, `status: string`
- 시연 지원값 관측: `scenario_status` `"planned_demo"`; `status` `"proposed"`.

## 7. Final-project 담당 구현 (ERP 팀원 작업 아님)
기존 demo_data/hanbit_semiconductor/v4 및 Demo Provider 보존. 실제 ERP Provider를 공통 availability(db,user), fetch(area_key,db,user,start_date=None,end_date=None,limit=100,offset=0) 계약에 맞춘다. 실제 연결 설정 존재+include_erp 허용이면 실제 원천 우선. 미연동이며 include_erp, allow_generated_data, ERP_DEMO_ENABLED 및 기존 지정 시연 기업 조건 충족 시에만 v4 자동 fallback. 미연동·생성 불허/권한 불허는 내부 데이터만. 실제 연결 장애/부분 미지원/인증 실패 시 생성 데이터로 자동 전환하지 않으며 명시적 오류/부분 상태 또는 기준일·출처 표시한 실제 캐시를 사용한다. 시연 모드는 명시적 선택과 동일 권한 조건 필요. 분석 실행 단위로 원천 고정, 실제/생성 ERP 혼합 금지. 생성 ERP를 실제 회사 데이터와 결합한 결과는 시연 분석임을 명시한다.
현재 데모 manifest/version/as_of 및 demo_erp/generated_data=True 하드코딩을 요약·Context·AI·시뮬레이션·보고서에서 공통 메타데이터로 전환. 정상 0건을 지원 데이터로 구분, 상태 필터 및 날짜 대사 검증, 부분 데이터 분석 제한. 실제 ERP 접근에 demo 전용 기업 ID/allow_generated_data 조건을 강제하지 않는다. 기존 내부 DB와 Finance API 및 저장된 분석은 유지. 실제 연동 전 데모 회귀 검증과 실 ERP 스냅샷 대사 필요.

## 8. 인수 기준 및 협의 사항
팀원은 지원/부분/미지원 32종 매핑표, 실제 API base URL, 인증 방식(비밀값 별도), 테스트 기업 ID, 기준일/스냅샷 방식, 실제 응답 샘플(비식별), 상태·단위·기간 차이, 미지원 원인과 구현 파일/테스트 결과를 전달한다. 인증 기업 격리, 페이지 중복/누락 없음, 정상 0건 구분, ID 참조 및 현금 원장 중복 방지, 재고/BOM/예약 대사를 확인한다. API 경로와 스냅샷 저장 방식은 신규 제안이며 팀원 구현을 확인한 뒤 조정 가능. 실 ERP 테스트는 아직 수행하지 않았다.

---

## 부록 A. ERP 측 구현 준수 현황(2026-12-17 갱신)

이 부록은 계약 자체의 변경이 아니라, ai-erp-platform 구현이 본 계약의 필수 필드를 어디까지 충족하는지 기록한 것이다. 상세는 `docs/ERP_API_IMPLEMENTATION_RESULT.md` §6 참조.

### 필수 필드 충족으로 available 승격된 데이터셋(변환 로직 보완, 가짜 데이터 없음)
| dataset | 계약 필수 필드 충족 근거 |
|---|---|
| orders | confirmation_date(=issue_date, 주문/확정 통합 구조의 실제 값)·confirmed·currency·order_id·status·total_amount 모두 실제 값. supply_amount·tax_amount·customer_name을 계약 외 추가 필드로 제공 |
| order_lines | currency·order_id·order_line_id·product_id·remaining_qty·unit_price 충족. remaining_qty는 shipped_at 기반 실제 값(출고 완료=0, 미출고=ordered). delivered_qty·ordered_qty·unit(상품 마스터 단위) 추가 제공 |
| deliveries | delivered_qty·delivery_date·order_id·order_line_id 충족 — 라인 단위 전개, delivery_id·status 추가. 전량 출고 구조라 delivered_qty=ordered_qty는 실제 값 |
| inventory | as_of·available_qty·material_id·on_hand_qty·reserved_qty·safety_stock_qty·unit 7개 필수 필드 모두 실제 값(reserved_qty=0은 예약 개념 부재 ERP의 실제 값, safety_stock은 상품 마스터 값) |
| receipts | 실제 입고 라인 전개로 material_id·received_qty 실제 값, 미입고 잔량은 status=expected로 상태 구분 |

### 유지되는 제약(계약상 완전 충족 불가 — partial/unsupported 유지)
- payables: 지급 추적 기능 부재 — remaining_amount는 상한 추정, 확정값 아님
- cash_flow_events: 실제 수금·비용 지출만 — 계좌 원장·예정 현금 없음
- materials: 자재/상품 구분 부재(material_id=product_id 대체)
- purchase_orders: 다중 자재 발주는 헤더 첫 라인 + lines 배열(계약 외 확장)
- 생산·BOM·품질·설비·대출·외화·인사 18종: ERP에 기능 자체가 없음

### 집계 시 주의(구현 기준)
- orders.total_amount는 부가세 포함 — 공급가 기준은 supply_amount 사용
- 취소(cancelled) 거래는 전 데이터셋에서 제외, 견적은 orders.status=quotation으로 분리
- 본 부록의 승격은 2026-12-17 운영 배포(커밋 6f9f164)로 운영 API에 반영 완료 — 운영 실측 검증 통과
