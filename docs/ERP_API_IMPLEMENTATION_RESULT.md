# ERP 연동 API 구현 결과(ERP_API_IMPLEMENTATION_RESULT)

작성일: 2026-12-10 / 최종 갱신: 2026-12-17 | 대상 프로젝트: ai-erp-platform | 계약서: docs/ERP_INTEGRATION_PACKAGE/ERP_API_CONTRACT.md v1.0
※ 2026-12-17 데이터 완성도 보완: orders·order_lines·deliveries·inventory·receipts를 partial→available로 승격(available 5→10, partial 9→4). 승격 근거·변환 방식은 아래 §2·§4와 DAYRIBBON_RUNBOOK §7 참조. 2026-12-17 운영 배포 완료(커밋 6f9f164) — 운영 API 실측 available 10·partial 4·unsupported 18 확인.
※ 연동 패키지 원본은 파일명 `ERP_INTEGRATION_RESULT.md`·`ERP_ACTUAL_API_SAMPLE.json`을 요구하나, 사용자 지시서의 파일명(`ERP_API_IMPLEMENTATION_RESULT.md`·`ERP_API_ACTUAL_RESPONSE.json`)을 우선 적용했다 — 내용은 동일한 전달 항목을 포함한다.

## 1. API 주소 및 인증

- base URL: `{ERP서버}/api/erp/v1` — 로컬 개발 기준 `http://127.0.0.1:8000/api/erp/v1`
- 엔드포인트: `GET /capabilities` · `GET /snapshots/latest` · `GET /areas/{area_key}` — 모두 읽기 전용, company_id 필수
- 인증(7단계 보안 강화 후): 연동 클라이언트별 토큰. `Authorization: Bearer <토큰>` — DB에는 SHA-256 해시만 저장하고 원문은 저장하지 않는다.
  - 클라이언트별 `allowed_workspace_ids`(허용 기업 목록), `expires_at`(만료), `revoked_at`(폐기), `rate_limit_per_minute`(분당 요청 제한) 적용
  - 운영자 CLI `backend/manage_integration_clients.py`로 생성/목록/폐기 — 토큰 원문은 생성 시 한 번만 출력
  - 개발 환경에서는 `.env`의 `ERP_INTEGRATION_TOKEN` 레거시 토큰이 `legacy-env-token` 클라이언트로 자동 전환된다(허용 기업은 `ERP_INTEGRATION_ALLOWED_COMPANY_IDS`로 제한). production에서는 이 자동 전환이 차단된다
  - 모든 접근은 `audit_logs`에 감사 기록(토큰 값 자체는 기록하지 않음)
  - 요청 제한은 DB 공유 카운터(`integration_rate_windows`) — 다중 워커/프로세스에서도 합산 유지. 초과 시 429
- 기업 식별: `company_id` = ERP 워크스페이스 ID(정수). COMPANY·SOLE_PROPRIETOR 유형만 허용, 없는 기업 404·개인형 403·미허용 기업 403
- 테스트 기업 ID: 28(E2F회사) 등 개발 DB의 COMPANY 워크스페이스

## 2. 데이터셋 지원 현황(32종)

### 지원(available) — 10종 (2026-12-17 승격 반영)
| dataset_id | 영역 | 원천 |
|---|---|---|
| suppliers | purchasing_inventory_bom | customers(relation=supplier/both) |
| inventory_movements | purchasing_inventory_bom | inventory_movements 그대로 |
| receivables | lending_receivables_payables | sales(issued/partially_paid, receivable_amount>0) — remaining은 서버 계산 미수금 |
| products | orders | products 마스터 |
| customers | orders | customers(relation=customer/both) |
| orders | orders | sales — confirmation_date=issue_date(주문/확정 통합 구조의 실제 값), 견적=quotation 분리, total_amount는 부가세 포함·supply_amount/tax_amount 별도 제공(12-17 추가 필드) |
| order_lines | orders | sale_items — **출고 완료 라인은 remaining_qty=0·delivered_qty=ordered_qty, 미출고는 remaining=ordered**(실제 shipped_at 기반). unit은 상품 마스터 단위(12-17 보완) |
| deliveries | orders | sales.shipped_at 있는 주문을 **라인 단위로 전개** — delivery_id=`{sale_id}-{line_id}`, delivered_qty=ordered_qty(전량 출고 구조의 실제 값)(12-17 보완) |
| inventory | purchasing_inventory_bom | products 재고 — reserved_qty=0은 예약 개념이 없는 ERP의 **실제 값**, available=on_hand, unit은 상품 단위(12-17 승격) |
| receipts | purchasing_inventory_bom | purchase_receipts items JSON 라인 전개(실제 수량) + 미입고 발주 잔량은 status=expected로 상태 구분(7단계 보완, 12-17 승격) |

### 부분 지원(partial) — 4종(사유는 capabilities의 note에도 포함)
| dataset_id | 사유 |
|---|---|
| materials | 자재/상품 구분 없는 단일 상품 테이블 — material_id=product_id로 대체 |
| purchase_orders | 헤더+라인 목록 제공 — material_id/ordered_qty/unit/unit_price는 첫 라인 기준, 다중 자재는 `lines` 배열 참조(7단계 보완) |
| payables | 매입 지급 추적 없음 — remaining_amount=total_amount(미지급 가정 **상한 추정**, confirmed는 입고 완료 여부). 정확한 값은 지급 추적 기능 선행 필요 — 승격 불가 |
| cash_flow_events | 실제 수금(sales_payments, inflow/receivable)과 비용 지출(expenses, outflow/obligation)만 제공. 고유 aggregation_key, confirmed=true, forecast_included=false. 계좌/예정 원장 없음(7단계 보완) |

### 미지원(unsupported) — 18종
bom·inventory_opening·production_material_requirements·production_history·production_plans·work_orders·quality_records·equipment_utilization(생산·BOM·설비 기능 자체 없음), cash_accounts(기업 현금 계좌 원장 없음), scheduled_obligations·balance_sheet_supplement·income_statement_supplement, loan_contracts·debt_schedules·foreign_exposures(대출·외화 기능 없음 — 실데이터 전부 KRW 확인), departments·labor_summaries·capex_plans(인사·설비 투자 없음)

## 3. 계약서와 다른 점(명시)

1. **스냅샷 구현(7단계 보완 완료)**: DB 영속 불변 스냅샷(`integration_snapshots`, TTL 600초) — 서버 재시작 후에도 TTL 내 동일 snapshot_id 조회 가능. 만료 시 계약대로 409. 과거 기준일은 미지원(as_of≠오늘 시 404 — 최신을 과거로 위장하지 않음)
2. **purchase_orders 다중 자재**: 계약 필수 필드는 첫 라인 기준으로 채우고, 다중 자재 발주의 전체 라인은 `lines` 배열로 제공한다(계약 외 추가 필드)
3. **금액 통화**: 우리 ERP는 KRW 중심(currency 필드 존재하나 실데이터 KRW) — 외화 이중 집계 이슈 해당 없음
4. **generated_data=true**: 개발 DB는 가상 테스트 데이터 — 운영 실데이터 연결 시 false로 전환 필요
5. **cash_flow_events 부분 지원 근거**: 예정 현금·계좌 원장이 원천 스키마에 없으므로 확인 가능한 실제 수금/지출만 제공한다(미래 예정 이벤트를 생성하지 않음 — 계약 4항 준수)

## 4. 검증 결과(2026-12-10~11 실제 호출)

| 검증 | 결과 |
|---|---|
| capabilities 32종 상태 분류 | ✅ available 5·partial 9·unsupported 18 정확 반환(12-17 보완 후 available 10·partial 4로 변경) |
| 인증 없음/잘못된 토큰 401, 만료·폐기 토큰 401 | ✅ 확인 |
| 없는 기업 404 / 미허용 기업 403 / 개인형 403 | ✅ 확인 |
| 요청 제한 | ✅ 한도 2 테스트 클라이언트 [200, 200, 429, 429] 실제 HTTP 확인(DB 공유 카운터) |
| 스냅샷 생성 → 영역 조회 흐름 | ✅ snap-id 발급, 페이지네이션(offset/limit/has_more/next_offset) 정상 |
| 스냅샷 영속성 | ✅ 서버 재시작 후 동일 snapshot_id 조회 성공(TTL 내) |
| 잘못된 snapshot_id 404 / 타 클라이언트 소유 스냅샷 접근 403 | ✅ 확인 |
| 실제 데이터 정합성(ws 28) | ✅ purchase_orders 2건(라인 포함)·receipts 3건(예정 1+실제 2)·cash_flow_events 2건 등 DB 원천과 일치 |
| 취소 거래 제외·견적 분리 | ✅ cancelled 제외, quote→quotation 상태 매핑 |
| dayribbon 읽기 전용 회귀 | ✅ dayribbon `ExternalERPProvider` 실제 클래스로 capabilities·snapshot·영역 흐름 종단 간 검증 성공(dayribbon 측 수정 없음) |
| 자동화 테스트 | ✅ tests/test_integration_api.py 10건 통과(인증·격리·스냅샷·페이지네이션·감사·rate limit), 2회 연속 멱등 |

## 5. 구현 파일 및 남은 문제

- 구현: `backend/app/api/v1/integration.py`, `app/db/models/integration.py`(IntegrationClient/IntegrationSnapshot/IntegrationRateWindow), migrations `g6h7i8j9k0l1`·`i8j9k0l1m2n3`, 운영자 CLI `backend/manage_integration_clients.py`
- 남은 문제: ①다중 자재 발주의 계약 필드는 첫 라인 기준(계약 구조상 한계, lines로 보완) ②payables 정확한 지급액은 매입 지급 추적 기능 선행 필요 ③예정 현금 이벤트는 원천 스키마(계좌·결제예정) 부재로 미제공 ④재고 예약·BOM·생산 등 제조 기능은 우리 ERP 사업 범위 밖 — 장기 미지원 가능
- 비밀값·토큰은 본 문서와 샘플에 포함하지 않음

## 6. 데이터 완성도 보완(2026-12-17) — available 5→10 승격

### 배경
dayribbon 실연동 검증에서 API 연결·데이터 수신은 정상이었으나, 계약상 "partial 데이터는 완전한 분석에 사용하지 않는다"는 규칙에 따라 매출·수주·납품 지표가 차단됨이 확인됐다. 원인은 orders·order_lines·deliveries가 partial이었던 것 — 그런데 실제 ERP 데이터를 검토한 결과, 우리 ERP의 **주문 단위 전량 출고 구조**에서는 라인 잔량·납품 수량이 실제로 확정 가능하므로(출고 시 전 라인 전량 납품), 기존 "라인별 출고 추적 없음" 판정은 변환 로직 미비의 문제였지 데이터 부재가 아니었다.

### 승격 근거(실제 데이터 실측 — 운영 ws 180005 기준)
| dataset | 승격 근거 |
|---|---|
| orders | 19건 필수 필드 누락 0 — confirmation_date·상태·금액·거래처 모두 실제 값. supply_amount·tax_amount 필드 추가 제공 |
| order_lines | 출고 완료 라인 19건 remaining=0·delivered=ordered 검증 True, 미출고는 remaining=ordered — shipped_at 기반 실제 상태 |
| deliveries | 19건 라인 레벨 전개(delivery_id=`{sale}-{line}`, delivered_qty=ordered_qty) — 전량 출고 구조에서 실제 값 |
| inventory | 7건 상품 실제 단위(EA 등) 사용, reserved_qty=0은 예약 개념 부재의 실제 값(추정 아님) |
| receipts | received 30건 필수 필드 결측 0, expected 예정 입고 상태 구분 — 실제 입고 수량 정합 |

### 변환 로직 변경(backend/app/api/v1/integration.py)
- order_lines: shipped_at 있는 매출의 라인은 remaining_qty=0·delivered_qty=ordered_qty, 미출고는 remaining=ordered·delivered=0. unit을 상품 마스터 단위로
- deliveries: 출고 주문을 라인 단위로 전개 — delivery_id·order_line_id·delivered_qty·delivery_date 모두 실제 값
- orders: supply_amount·tax_amount 추가(기존 필드 유지 — 하위 호환)
- inventory: unit을 상품 실제 단위로
- 가짜 데이터 생성 없음 — 모든 값이 ERP 원천(sales/sale_items/products/purchase_receipts)에서 유래

### 검증 결과(2026-12-17)
| 검증 | 결과 |
|---|---|
| 회귀 테스트(tests/test_integration_build_rows.py) | ✅ 6 passed — 문자열 수량 정규화·출고 라인 잔량/납품 진실성·미출고 잔량 검증 추가 |
| 백엔드 전체 회귀 | ✅ 453 passed, 9 skipped(SQLite) |
| TiDB 테스트 DB(ai_erp_test) | ✅ 최소 픽스처로 build_rows 직접 실행 — 출고 remaining=0·미출고 remaining=50·deliveries 라인 전개·unit=EA 확인 후 픽스처 정리 |
| 운영 TiDB 실데이터 읽기 검증(ws 180005) | ✅ orders 필수 누락 0·출고 라인 19건 remaining=0·deliveries 19건 라인 레벨·inventory 7건·receipts received 30건 결측 0 |
| 하위 호환 | ✅ 기존 available 5종 데이터셋 스키마 변경 없음, 신규 필드는 추가만 |
| 신규 마이그레이션 | 불필요 — 변환 로직만 변경, 스키마 변경 없음 |

### 여전히 partial/unsupported인 영역과 사유
- payables(partial): 매입 지급 추적 기능이 ERP에 없음 — remaining=total 상한 추정은 분석용 확정값이 아니므로 승격 불가
- cash_flow_events(partial): 실제 수금·비용 지출만 — 계좌 원장·예정 현금 스키마 부재
- materials(partial): 자재/상품 구분 부재
- purchase_orders(partial): 다중 자재 발주의 헤더 단일 표현 한계(lines로 보완)
- unsupported 18종: 생산·BOM·품질·설비·대출·외화·인사 기능 자체가 ERP에 없음 — 가짜 데이터 생성 금지 원칙상 제공 불가

### dayribbon 측 참고
분석 차단 해제는 dayribbon의 supports_analysis() 판단 로직 영역 — ERP는 계약상 available 데이터를 정확히 제공할 뿐이며, dayribbon 소스는 수정하지 않는다. 필요 조건은 DAYRIBBON_RUNBOOK §7 참조. 운영 반영은 ERP 배포 후 유효하다.
