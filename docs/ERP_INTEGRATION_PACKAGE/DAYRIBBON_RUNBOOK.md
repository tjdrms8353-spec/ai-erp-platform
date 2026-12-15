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
| GET `/api/erp/v1/snapshots/latest?company_id=180005` | **500 발생 — ERP 측 결함(아래 §5)**. 정상 시 스냅샷 생성·`snapshot_id` 반환(TTL 600초, DB 영속) |
| GET `/api/erp/v1/areas/{area_key}?company_id=180005&snapshot_id=<id>` | snapshot_id **필수**(없으면 422). 먼저 snapshots/latest 호출이 순서 |

## 3. 테스트 데이터 구성(운영 API로 실제 등록)
- 거래처 5(매출처 3·공급처 2), 상품 5(반도체 가상 품목), 최근 6개월 매출 18건·매입 12건·경비 월 1건
- 추세 계수 1.0/1.2/0.9/1.3/1.1/1.4 — 증감 혼합, 입금은 완납/부분 40%/미납 혼합(미수금 거래처 2), 매입 입고→재고→출고 정합성 유지

## 4. ERP 측 검증 완료 항목
- 정상 토큰 200, 미인증 401, 잘못된 토큰 401, 미허용 기업 404 — 전부 PASS
- capabilities 응답 계약 일치(snapshot_supported, TTL 600초, latest-only)
- 감사 로그·요청 횟수 제한·토큰 해시 저장·만료/폐기 구조는 기존 회귀 검증 유지(10건 멱등 통과 이력)

## 5. 미해결 결함(별도 승인 후 수정 필요)
- `snapshots/latest`가 운영에서 500 — build_rows가 실제 다개월 데이터 처리 중 내부 오류. areas는 snapshot_id가 필요해 현재 연동 데이터 조회가 차단된 상태. **수정 전까지 dayribbon 측 실연동 착수 불가**

## 6. dayribbon 측 후속 검증(결함 수정 후)
어댑터 확인 → 운영 API 연결 → 스냅샷 수신 → BI 수치 비교 → 변경 후 갱신(TTL 600초 이내 캐시 — 갱신은 신규 snapshots/latest 호출) → 통합 분석 → 연결 실패 시 dayribbon 기존 기능 유지. 실패를 가짜 데이터로 위장 금지, 기업별 접근 제한 유지.
