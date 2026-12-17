# TEST_REPORT

> 최종 갱신: 2026-11-24 (1단계-3 설계 수정 반영)
> 상태: 문서 설계 단계 — 코드 테스트는 2단계부터 시작. 아래는 단계별 테스트 계획.
> 원칙: 보안·데이터 격리·무결성 테스트는 각 기능 개발 시점에 점진적으로 수행(마지막 단계 집중 금지). 실제 개인정보가 포함되지 않은 가상 테스트 데이터만 사용.

## 2026-12-11 — 7단계 최종 통합 회귀(실측)

### 백엔드 전체 회귀
- `pytest tests/ --ignore=tests/test_tidb_live.py`: **403 passed / 16 skipped / 14 deselected / 0 failed** (11분 46초)
- skip 16건은 로컬 LLM 실환경(Ollama) 의존 등 조건부 테스트, deselect 14건은 real_llm 표시 분리 — 실패 0건
- TiDB 실접속 테스트(test_tidb_live.py)는 자격증명 미제공으로 제외 — 별도 승인 후 검증 필요

### 포함된 주요 신규 검증(7단계)
- 연동 API 10건: 인증(없음/오류/만료/폐기 401)·기업 격리(미허용 403/개인형 403/없는 기업 404)·스냅샷 흐름·페이지네이션·타 클라이언트 스냅샷 격리·감사 로그 비밀값 미포함·DB rate limit(한도 2 기준 3번째 429) — 2회 연속 멱등 통과
- 보안 설정 5건(test_security_config.py): production 취약 JWT 키 시작 차단, development 경고 허용
- 문서 자동화(test_analysis/ocr/files/reviews): 89 passed / 16 skipped
- AI 비서(test_assistant.py): 12 passed

### 프론트엔드
- production build 성공(11.49초) — 라우트 코드 분할 유지, index 332kB(gzip 100.7kB)
- 실브라우저(좁은 viewport): 신규 JWT 로그인·앱 홈·AI 비서·AI 문서·소비 분석·알림 벨 렌더링 정상

### 보안 의존성(최종)
- pip-audit: **No known vulnerabilities found**
- pip check: **No broken requirements found**
- npm audit --omit=dev: **0 vulnerabilities**

### 실제 HTTP 검증(8000 서버)
- 연동 capabilities 200/32종, snapshot/area 흐름 정상, cash_flow 영역 실데이터 2행, purchasing 영역 purchase_orders 2·receipts 3
- rate limit 한도 2 클라이언트 [200, 200, 429, 429] 확인(DB 공유 카운터)
- dayribbon `ExternalERPProvider` 실제 클래스 종단 간 연결 성공(읽기 전용, dayribbon 수정 없음)

## 2026-12-09 — 5단계-6 AI 비서 UI 검증(체크포인트 1 이후)

### 프론트엔드
- vitest **14 files / 120 passed / 0 failed**(기준선 13/112 + 시각화 6건 + 제안 카드 후보·품목 2건)
- 백엔드 pytest -m "not real_llm": **350 passed / 25 skipped / 14 deselected / 0 failed** — skip 증가분은 CPU 경합 중 Ollama 환경 의존(test_analysis.py 단독 재실행 22 passed/0 skip 확인), 실패 0건
- 신규: `ToolResultView.test.tsx` 6건 — 매출 현황·미수금·계좌 현황·빈 결과·건수 제한·원본 JSON 접이식
- TypeScript 오류 0건, 대상 파일 oxlint 오류 0건(ui.tsx fast-refresh 기존 경고 2건은 변경 전부터 존재)
- production build 성공 — 라우트 코드 분할 적용: index 330kB(gzip 100kB) + 페이지별 지연 청크 2~59kB, 기존 582kB 단일 청크 경고 해소

### 실제 서버·브라우저 검증(개인 워크스페이스)
- "계좌 잔액 알려줘" 자연어 질의 → b2c_account_overview 실행 → 대화별 tool-runs 필터 조회 → 시각화 렌더링 전체 흐름 확인
- 시각화 실측: 자산 합계 85,000원(기초 100,000 - 실행된 지출 15,000 — 실제 서버 데이터와 일치), 계좌 표, 집계 기준 안내, 조회 기간, 출처 링크(계좌 관리), 원본 JSON 접이식
- 대화 검색 입력·모바일 대화 목록 버튼·답변 복사 버튼·stale 제안 카드 읽기 전용·실행 완료 상태 카드 표시 확인

### 발견·수정한 오류
1. tool-runs 응답 갱신 누락 — 답변 완료 후 조회 결과가 나타나지 않던 결함. 처리 중에만 동작하는 조건 부 폴링(3초, 완료 시 자동 종료)으로 수정
2. status_summary 키 불일치 — 매출 현황의 상태별 집계가 렌더링되지 않던 결함 수정
3. 빌드 타입 오류 2건(후보 부가 정보 타입, 훅 선언 순서) 수정

### 보안
- pip check 통과, pip-audit: pip 자체 취약점 3건(PYSEC-2026-2875/2876/3721 — 프로젝트 의존성 아님, 기존 기준선 동일)
- npm audit --omit=dev: 0 vulnerabilities
## 단계별 테스트 계획

### 2단계 — 인증/워크스페이스/권한
- pytest: 회원가입(유형 선택), 로그인, JWT 발급/갱신/폐기, 비밀번호 변경/재설정
- pytest: 워크스페이스 생성(개인 자동 생성), 멤버십, 초대 링크 발급/수락/만료/취소
- pytest: RBAC 권한 매트릭스(owner/admin/member/viewer별 접근 차이, viewer 쓰기 403)
- 통합: 교차 워크스페이스 접근 차단(WS A 토큰으로 WS B 리소스 접근 시 403/404)
- Vitest: 로그인/회원가입/온보딩/워크스페이스 선택 플로우

### 3단계 — ERP/B2C CRUD + 무결성
- pytest: 각 리소스 CRUD, 상태 전이(sales quote→issued→partially_paid→paid, purchases ordered→partially_received→received)
- pytest: 수금 등록 시 paid_amount/receivable/status 자동 갱신, 총액 초과 수금 거부
- pytest: 부분 입고 시 received_qty 누적, 재고 증가 트랜잭션
- pytest: 음수 재고 방지(출고/조정 시 409), 멱등키 중복 차감 방지
- 통합: 워크스페이스 격리(모든 리소스), 모듈 비활성 시 API 403
- Vitest: 각 도메인 화면 CRUD 플로우

### 4단계 — 문서 파이프라인
- pytest: 파일 업로드 검증(유형/크기/경로/해시/MIME), 다운로드/미리보기 권한
- pytest: 문서 상태 전이(draft→analyzing→review→approved→registered/rejected), 중복 감지(sha256/문서번호/금액+날짜)
- pytest: field_mapping 기반 승인→도메인 반영(허용 target만, 임의 SQL/테이블 지정 거부), 단일 트랜잭션
- 샘플 문서 세트로 OCR/추출 정확도 측정(개인정보 없는 가상 데이터)
- Vitest: 파일 업로드 UI, 문서 검토·수정·승인 화면

### 5단계 — AI 비서
- pytest: 읽기 전용 도구 호출(조회만), 자연어→도구 호출 정확도
- pytest: pending_actions 생성→승인→실행, 멱등키 중복 실행 방지, 실행 전 권한 재검사
- pytest: 잘못된 요청/권한 없는 작업 거부
- Vitest: 채팅 UI, 승인 카드, 보고서 뷰

### 6단계 — 대시보드/알림/맞춤형
- pytest: 대시보드 요약 집계 정확성, 알림 생성/읽음
- E2E: 개인→사업자 전환, 멤버 초대, 모듈 활성화에 따른 메뉴/라우트
- Vitest: 대시보드, 알림 센터, 모듈 설정 UI

### 7단계 — 통합/배포
- 전체 회귀 테스트, 보안 점검(권한 우회·교차 WS 접근·AI 무단 변경 시도)
- 성능 확인(일반 CRUD p95 목표), TiDB 호환성 검증
- 배포 환경 동작 확인

## 기록 양식

각 단계 실행 시 아래를 누적 기록:
- 단계별 테스트 실행 내역(명령어, 결과, 커버리지)
- API 통합 테스트 결과(워크스페이스 격리, 권한, 상태 전이, 수금/입고/재고 정합성)
- 문서 분석 정확도 측정(샘플 문서 세트 기준)
- AI 비서 도구 호출/승인 플로우 테스트 결과
- 알려진 이슈 및 미해결 항목
- 배포 환경 동작 확인 결과

---

## 2단계-1 실행 결과 (2026-11-24)

| 항목 | 명령어/방법 | 결과 |
|---|---|---|
| 백엔드 패키지 설치 | `pip install -r requirements.txt` (.venv) | 성공 |
| 백엔드 헬스체크 | `GET /api/v1/health` | 200 `{"status":"ok",...}` |
| Swagger 문서 | `GET /docs`, `GET /openapi.json` | 200 |
| CORS | OPTIONS/GET with Origin: localhost:5173 | `access-control-allow-origin` 정상 반환 |
| pytest | `pytest tests/ -v` | 3/3 통과 |
| 프론트엔드 설치 | `npm install` + 라이브러리 추가 | 성공, 취약점 0 |
| TypeScript 검사 | `tsc -b` (build 내 포함) | 성공(초기 1건 오류 수정 후) |
| 프론트엔드 빌드 | `npm run build` | 성공(dist 생성) |
| 프론트엔드 실행 | `npm run dev` | 5173 정상 |
| 프론트→백엔드 호출 | 헬스체크 화면이 `/api/v1/health` 호출 | CORS 허용 확인, 브라우저 확인 대기 |
| 포트 충돌 | 3000/5173/8000/8080 사전 확인 | 충돌 없음 |

### 알려진 이슈
- starlette TestClient httpx deprecation 경고(기능 영향 없음)
- Docker 미설치 — 선택 사항이므로 진행에 지장 없음

---

## 2단계-2 실행 결과 (2026-11-25)

| 항목 | 명령어/방법 | 결과 |
|---|---|---|
| DB 환경 확인 | mysql/where mysql/netstat 3306·4000 | MySQL·TiDB·Docker 없음 → SQLite 개발 DB 사용 |
| Alembic 마이그레이션 | `alembic upgrade head` / `downgrade base` / 재`upgrade` | 성공, 6개 테이블 생성·롤백·재생성 확인 |
| 마이그레이션 파일 검토 | autogenerate 결과 수동 검토 | FK/UNIQUE/인덱스 정상, prefix `core_` 적용 |
| pytest | `pytest tests/ -v` | **20/20 통과** |
| ├ 사용자 CRUD/조회 | test_db.py | 통과 |
| ├ 중복 이메일 차단 | UNIQUE 위반 IntegrityError | 통과 |
| ├ 워크스페이스 유형 3종 | PERSONAL/SOLE_PROPRIETOR/COMPANY | 통과 |
| ├ 멤버십 UNIQUE | (workspace_id,user_id) 중복 차단 | 통과 |
| ├ 역할 4종 | owner/admin/member/viewer | 통과 |
| ├ FK 제약 | 존재하지 않는 owner_id 차단 | 통과(SQLite PRAGMA 적용) |
| ├ 모듈 설정 UNIQUE | (workspace_id,module_code) | 통과 |
| ├ 초대 토큰 UNIQUE | token 중복 차단 | 통과 |
| ├ 감사 로그 삽입 | audit_logs | 통과 |
| ├ 트랜잭션 롤백 | 예외 시 중간 데이터 미잔존 | 통과 |
| ├ 수정/soft delete | updated_at·deleted_at | 통과 |
| ├ DB 헬스체크 | /health(앱) /health/db(DB) 분리 | 통과 |
| ├ Alembic upgrade/downgrade/재적용 | 임시 SQLite | 통과 |
| 프론트엔드 빌드 | `npm run build` | 성공 |
| 백엔드 실행 | uvicorn :8000 | 정상, /health·/health/db 200 |

### 미검증 항목
- **TiDB/MySQL 실접속 검증 전체** — 접속 정보 없음(사용자 제공 필요): FK/UNIQUE/CHECK/JSON/DateTime/transection 동시성
- 실제 TiDB에서의 CHECK 제약 강제 여부(현재 CHECK 미사용)
- 프론트엔드 화면의 DB 상태 표시는 브라우저 수동 확인 권장(빌드·API는 검증됨)

---

## 2단계-2B 실행 결과 (2026-11-26)

| 항목 | 방법 | 결과 |
|---|---|---|
| 기존 상태 재검증 | 서버/테스트/마이그레이션 | 정상 |
| DB 설정 구조 | `effective_database_url` | db_host 설정 시 mysql+pymysql 자동 전환 |
| 특수문자 비밀번호 | URL 인코딩(quote_plus) | `@`·`:`·`/`·`%`·`+` 검증 통과 |
| TLS 연결 지원 | `ssl={"ca":...}` connect_args | 설정 완료(실접속 미검증) |
| 연결 타임아웃/풀 | connect_timeout=10, mysql recycle=300 | 설정 완료 |
| 헬스체크 구분 | `/health` (앱) / `/health/db` (db+db_kind) | db_kind:"sqlite" 확인, 민감정보 미포함 |
| 프론트엔드 표시 | SQLite/TiDB-MySQL 구분 표시 | 빌드 성공, 브라우저 확인 권장 |
| pytest | `pytest tests/ -q` | **27/27 통과** |

### TiDB Cloud 정보 (공식 문서 확인)
- 무료 Starter: 조직당 5개, 5GiB + 50M RU/월, TLS 필수, 30분 idle 종료
- 신규 DB 생성·접속 정보·CA 다운로드 방법은 `docs/TIDB_SETUP.md` 참조

## 2단계-3 실행 결과 (2026-11-27)

| 항목 | 방법 | 결과 |
|---|---|---|
| 회원가입 | POST /auth/register | 201, 사용자+워크스페이스+owner 멤버십 생성 |
| 중복 이메일 | 동일 이메일 재가입 | 409 AUTH_CONFLICT |
| 비밀번호 해시 | bcrypt 검증 | 평문 미저장, 검증 통과 |
| 짧은 비밀번호 | <8자 | 422 |
| 로그인 성공/실패 | 올바른/틀린 비밀번호 | 200 토큰 발급 / 401 |
| access/refresh 구분 | access로 refresh 호출 | 401 거부 |
| 내 정보 | Bearer 토큰 | 200, 워크스페이스 목록 포함 |
| 토큰 없음/위조 | 헤더 없음/잘못된 토큰 | 401 |
| 로그아웃 | POST /auth/logout | 204, 이후 모든 토큰 401(token_version 무효화) |
| 비밀번호 변경 | POST /auth/password | 204, 기존 토큰 폐기, 새 비밀번호 로그인 성공 |
| E2E 실접속 | curl 회원가입→로그인→me→로그아웃→재접근 | 201→200→204→401 |
| 마이그레이션 | upgrade/downgrade/재upgrade | 정상 |
| pytest | `pytest tests/ -q` | **42/42 통과** |
| 프론트엔드 빌드 | `npm run build` | 성공 |

### 미검증 항목
- 비밀번호 재설정(이메일 발송) — 미구현
- 브라우저에서의 로그인/회원가입 화면 실제 동작 — 수동 확인 필요
- TiDB에서의 인증 흐름 — TiDB 접속 정보 확보 후 검증

## 2단계-2C 실행 결과 (2026-11-27) — 부분 완료

| 항목 | 결과 |
|---|---|
| TiDB 접속 정보 존재 | 없음 — backend/.env 미생성 |
| TiDB 실접속 검증 테스트 준비 | `tests/test_tidb_live.py` 9개 작성(DB_HOST 없으면 자동 skip) |
| 마이그레이션 호환성 검토 | 완료 — DATETIME tz, CHECK 미강제 등 기록, naive UTC 통일 적용 |
| 기존 회귀 | pytest **42 passed, 9 skipped**(TiDB 대기), 빌드 성공 |
| 실제 연결/TLS/마이그레이션/제약 검증 | **미검증** — 접속 정보 필요 |

### 접속 정보 입력 후 즉시 실행 가능한 절차
1. TiDB Cloud 무료 Starter 생성 + `CREATE DATABASE ai_erp_platform` + 계정 생성(TIDB_SETUP.md)
2. backend/.env에 DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD/DB_SSL_CA 입력
3. 빈 DB 확인(사용자 승인) → `alembic upgrade head`
4. `pytest tests/test_tidb_live.py`로 호환성 9항목 검증

## 3단계-2 실행 결과 (2026-11-30)

### 매출·수금 테스트 (tests/test_sales_inventory.py, 20개 신규)

| 항목 | 방법 | 결과 |
|---|---|---|
| 금액 서버 계산 | 품목 2개 매출 생성 | supply=15,000/tax=1,500/total=16,500 정확, 클라이언트 총액 미신뢰 |
| doc_no | 자동 채번 2건 + 사용자 지정 중복 | S-YYYYMMDD-#### 자동, 중복 시 409 DUPLICATE |
| 교차 WS 참조 | 다른 WS 거래처/상품으로 매출 생성 | 404 차단 |
| 목록 필터 | status·customer_id 필터 | 정상 |
| 확정 | quote→issued | 200, 중복 확정 422 INVALID_STATE |
| 수정 | quote 상태 PATCH 성공 / issued 후 PATCH | 200 / 422 차단 |
| 취소 | quote·issued(수금0) 취소 성공 | 200, cancelled 상태 수금 422 |
| 이력 | GET /{id}/history | sale.create·sale.issue 감사 기록 확인 |
| 부분 수금 | 5,000/6,000 두 차례 입금 | partially_paid→paid, paid_amount·receivable 정확 |
| 초과 수금 | 잔액 초과 입금 | 400 RECEIVABLE_EXCEEDED |
| 0원 수금 | amount=0 | 422(스키마 gt=0) |
| 수금 멱등 | 동일 키+동일 내용 재요청 | 기존 payment 반환, 중복 수금 없음 / 다른 내용 409 IDEMPOTENCY_CONFLICT |
| 수금후 취소 | 수금 이력 있는 매출 취소 | 409 SALE_HAS_PAYMENTS |
| 미수금 | receivables 목록+거래처별 집계 | paid 후 목록에서 제외 확인 |

### 재고 테스트

| 항목 | 방법 | 결과 |
|---|---|---|
| 수동 조정 | +50 입고 / -20 분실 | 100→150→130, adjust 이력+사유 기록 |
| 음수 재고 | -200 조정 | 409 INSUFFICIENT_STOCK, 재고 불변 |
| 사유 필수 | reason 누락 | 422 |
| 조정 멱등 | 동일 키 재요청 | 중복 반영 없음(105 유지) |
| 출고 차감 | issued 매출 출고 | 재고 100→90, out 이력 ref=sale |
| 중복 출고 | 동일 매출 재출고 | 409 ALREADY_SHIPPED, 재고 추가 차감 없음 |
| 출고후 취소 | 출고 매출 취소 | 409 SALE_SHIPPED |
| 부분 실패 롤백 | 재고OK+재고0 혼합 출고 | 409 INSUFFICIENT_STOCK + 선행 품목 차감·shipped_at·movement 전부 롤백 |
| 이력 필터 | product_id 필터 | 정상, SKU/상품명 포함 |

### 보안 테스트

| 항목 | 결과 |
|---|---|
| 비인증 | 401/422 |
| 비멤버 | 404(존재 미노출) |
| 다른 WS 매출 조회 | 404 |
| viewer 수금/쓰기 | 403 |
| PERSONAL WS B2B 접근 | 403 MODULE_DISABLED |

### 전체 pytest
- **92 passed, 9 skipped(TiDB 미접속), 0 failed** — `pytest tests/` 98.75s
- 회귀: 기존 72개 전부 유지 통과

### 마이그레이션
- b2b_6e7c6c93a061(sales 필드 3개+idempotency_records), 7793985a14e3(movements.memo) — dev.db upgrade head 적용 확인

### 미검증 항목
- 진짜 동시 요청 경합(동시 수금·출고) — SQLite 단일 테스트 클라이언트로는 시뮬레이션 불가. 조건부 UPDATE 설계상 안전하나 TiDB 실접속 검증 필요
- TiDB 환경 전체 — 접속 정보 확보 후 test_tidb_live.py 실행
- 프론트엔드 연동 — 화면 미구현

## 3단계-3 실행 결과 (2026-11-30)

### 발주 테스트 (tests/test_purchases.py, 16개 신규)

| 항목 | 방법 | 결과 |
|---|---|---|
| 금액 서버 계산 | 품목 2개 발주 | supply=13,000/tax=1,300/total=14,300 정확 |
| doc_no | 자동 채번 + 지정 중복 | PO-00001 자동, 중복 409 DUPLICATE |
| 교차 WS 참조 | 다른 WS 공급처/상품 | 404 차단 |
| 목록 필터 | status·pending | draft 1건 / 미입고(ordered+) 1건 정확 |
| 확정 | draft→ordered | 200, 중복 확정 422, 확정 후 수정 422 |
| 취소 | draft·ordered(입고0) 취소 | 200, 취소 발주 입고 422 |
| 이력 | /{id}/history | purchase.create·confirm 기록 |

### 입고 테스트

| 항목 | 결과 |
|---|---|
| draft 입고 | 422 차단 |
| 부분 입고 40 | 201, partially_received, received_qty=40/remaining=60, 재고+40 |
| 2차 입고 60 | 201, received 자동 전이, 재고=100, receipts 2건 |
| 완료 후 추가 입고 | 422 차단 |
| 입고 이력 있는 취소 | 409 PURCHASE_HAS_RECEIPTS |
| 다품목 발주 | 전 품목 입고 시에만 received |
| 초과 입고(단건/누적) | 400 RECEIPT_EXCEEDED, 재고 불변 |
| 다른 발주 품목 | 404 차단 |
| 0 수량 | 422(스키마 gt=0) |
| 멱등키 동일 내용 | 기존 receipt 반환, 재고 5 유지·receipts 1건 |
| 멱등키 다른 내용 | 409 IDEMPOTENCY_CONFLICT |
| 입고 전 재고 | 발주 작성·확정 시점 재고 0 유지 |

### 재고 정합성·트랜잭션

| 항목 | 결과 |
|---|---|
| 부분 실패 롤백 | 품목1 OK + 품목2 초과 → 재고·received_qty·receipt·상태 전부 롤백, receipts=[] |
| movement 정합성 | in(+40,+60) + out(-30) 합계 = 재고 70 일치 |
| 입고 movement | ref_type=purchase_receipt, idempotency_key=rcpt:{id}:{item} 기록 |

### 매입·매출·재고 통합 테스트 (test_full_business_flow)

공급처 등록 → 상품 등록 → 발주 100 확정 → 입고 40+60 → 재고 100 → 매출 30 확정·출고 → 재고 70 → 부분 수금 2회 → paid — **전 구간 데이터 연결·정합성 확인, 1개 통합 테스트 통과**

### 보안

| 항목 | 결과 |
|---|---|
| 비인증 | 401/422 |
| 비멤버 | 404 |
| 다른 WS 발주 조회 | 404 |
| viewer 발주 생성 | 403 |
| PERSONAL WS | 403 MODULE_DISABLED |

### 전체 pytest
- **108 passed, 9 skipped(TiDB 미접속), 0 failed** — `pytest tests/` 120s
- 회귀: 기존 92개 전부 유지 통과
- 프론트엔드 빌드 성공

### 마이그레이션
- b2b_a3f8c2d91e07(purchases supply/tax/expected_date) — dev.db upgrade 적용 확인

### 미검증 항목
- 진짜 동시 요청 경합(동시 입고·입고와 출고 동시) — SQLite 제약으로 미검증, 조건부 UPDATE 설계상 안전하나 TiDB 실접속 검증 필요
- TiDB 환경 전체 — 접속 정보 확보 후 test_tidb_live.py 실행
- 프론트엔드 연동 — 화면 미구현

## 3단계-4 실행 결과 (2026-11-30)

### 계좌·거래 정합성 테스트 (tests/test_b2c.py, 16개 신규)

| 항목 | 방법 | 결과 |
|---|---|---|
| 계좌 CRUD | 3유형 생성·비활성화·집계 | cash+bank만 자산 합산, card 별도 |
| 음수 잔액 | 잔액 0에 지출 10,000 | -10,000 허용(개인 가계부 정책) |
| 비활성 계좌 | 비활성 후 거래 | 422 INACTIVE_ACCOUNT |
| 잔액 통합 흐름 | 수입200만→식비10만→교통5만→수정8만→교통취소 | 185만→187만→192만 정확, 취소 거래 목록 제외 |
| 계좌 변경 | 거래를 다른 계좌로 이동 | 기존 -10만·신규 +10만 |
| 유형 변경 | income→expense | +10만→-10만 정확 상쇄 |
| 0원/없는계좌/없는분류/유형불일치 | 각각 등록 시도 | 422/404/404/422 CATEGORY_TYPE_MISMATCH |
| 멱등키 | 동일키 재요청/다른내용 | 기존 반환·중복반영 없음 / 409 충돌 |
| 독립 세션 | 세션2 거래+API 거래 | stale ORM에도 700 정확(원자 델타) |

### 분류·집계

| 항목 | 결과 |
|---|---|
| 기본 분류 시드 | 수입4+지출9 최초 조회 시 자동, 재조회 중복 없음 |
| 사용자 정의 | 생성 201, 동명 409, 시스템 분류 수정 422 |
| 기간 집계 | 수입200만/지출18만/순수입182만 |
| 카테고리 집계 | 식비10만·교통5만·미분류3만, 비율 합계 1.0 |
| 월별 추이 | 2026-12 지출18만 정확 |
| 취소 거래 | 집계에서 제외(18만→13만) |
| 빈 데이터 | 0·빈배열 반환(에러 없음) |

### 일정·할 일·문서

| 항목 | 결과 |
|---|---|
| 종료<시작 | 422 차단 |
| 기간 조회 | 12월 2건·11월 0건 정확 |
| 할 일 완료/재개 | done+completed_at / pending+completed_at 해제 |
| 잘못된 우선순위 | 422 |
| 문서 등록/수정/삭제 | 정상, 태그·유형 필터 동작 |

### 보안·격리

| 항목 | 결과 |
|---|---|
| 비인증 | 401/422 |
| 다른 PERSONAL WS(비멤버) | 404 |
| 동일 사용자 2번째 PERSONAL WS | 404(WS별 완전 격리) |
| COMPANY / SOLE_PROPRIETOR | 403 MODULE_DISABLED |
| viewer 쓰기 | 403 |
| 교차 WS 계좌 참조 | 404 |

### 전체 pytest
- **124 passed, 9 skipped(TiDB 미접속), 0 failed** — `pytest tests/` 168s
- 회귀: 기존 108개 전부 유지 통과, 프론트엔드 빌드 성공

### 마이그레이션
- b2c_f4a91b2c8e30(개인 테이블 6개) — dev.db upgrade 적용, 25개 테이블 확인

### 미검증 항목
- 진짜 동시 쓰기 경합 — SQLite 잠금으로 미검증, 원자 델타 설계상 안전하나 TiDB 실접속 검증 필요
- TiDB 환경 전체 — 접속 정보 확보 후 test_tidb_live.py 실행
- 프론트엔드 연동 — 화면 미구현(3단계-5)

---

## 3단계-5A 테스트 보고 (2026-01-15)

### 프론트엔드 vitest — 42/42 통과 (5 files)
| 영역 | 테스트 |
|---|---|
| client.test.ts (8) | 헤더 자동 주입·skipAuth·401 refresh 재시도·동시 갱신 single-flight 1회·갱신 실패 정리·오류 한국어·네트워크 오류·공개 엔드포인트 |
| menus.test.ts (11) | PERSONAL/SOLE_PROPRIETOR/COMPANY 메뉴 구성·AI 준비 중·/app 경로·모듈 필터·무모듈 메뉴 상시·전체 활성·역할 비교·한국어 라벨 |
| AuthPage.test.tsx (8) | 로그인 폼 렌더·비밀번호 표시 토글·이메일 검증·로그인 실패 한국어·로그인 성공 /app 이동·가입 비밀번호 불일치·가입 성공 자동 로그인·중복 이메일 한국어 |
| AppLayout.test.tsx (10) | 미인증 리다이렉트·헤더/사이드바 렌더·PERSONAL 메뉴·COMPANY 메뉴·비활성 모듈 숨김·AI 준비 중·전환 메뉴 표시·전환 시 캐시 제거·로그아웃 정리·viewer 배지 |
| ModuleGuard.test.tsx (4) | 무모듈 통과·활성 통과·비활성 차단·미등록 모듈 차단 |

### 빌드/정적 검사
- tsc -b(타입) 통과 / vite build 성공(353KB gzip 105KB) / oxlint 오류 0(경고: fast refresh·Date 순수성은 수정 완료)

### 백엔드 회귀
- pytest 124 passed, 9 skipped(TiDB 미접속), 0 failed — 163s

### 실서버 E2E (브라우저 검증)
- 회원가입/로그인 → /app 개인 홈 이동 ✅
- 계좌 등록·수입 2,000,000·지출 85,000 → 잔액 1,915,000원 홈 카드 표시 ✅
- 최근 수입·지출(금액 부호·색상), 미완료 할 일 표시 ✅
- COMPANY 워크스페이스 생성·전환 → 기업 홈(미수금/최근 매출/상품 수/진행 발주) ✅
- 미구현 메뉴 준비 중 페이지 ✅ / 로그아웃 ✅

### 발견·수정한 결함
- B2C 시스템 분류 지연 시드 미커밋: GET 요청에서 시드 롤백 → 거래 등록 404. db.commit() 수정 후 실서버 검증 통과
- 테스트 MockServer 3종 결함(섀도잉/매칭 순서/경로 포함 오매칭) 수정
- 신규 워크스페이스가 user.workspaces 스냅샷에 없어 홈 빈 화면 → 최신 API 목록 우선 훅 도입

### 미검증 항목
- 모바일 실기기 화면(CSS 반응형 구현, 실기기 미검증)
- TiDB 실접속 — 기존 skip 유지
- 업무 화면(미구현 — 준비 중 상태로 의도된 미구현)

---

## 3단계-5B 테스트 기록 (2026-12-02)

### 자동화 테스트 (목 서버/테스트 DB 기반)

| 구분 | 결과 |
|------|------|
| backend pytest | **130 passed, 9 skipped(TiDB 미접속), 0 failed** |
| frontend vitest | **57/57 passed** (기존 42 + 신규 15) |
| tsc -b | 통과 |
| vite build | 통과 |
| oxlint | 오류 없음 (기존 경고만 유지) |

신규 백엔드 테스트 6개 (`tests/test_b2b.py`):
- 거래처 유형 필터 (corp/individual 각각 정확히 필터링)
- 매출 이력 있는 거래처 삭제 409 + 비활성화는 가능
- 매입 이력 있는 거래처 삭제 409
- 이력 없는 거래처 삭제 204
- 매출 품목 있는 상품 삭제 409 + 미사용 상품 삭제 204
- 경비 q 검색(payee/memo) + summary 합계/건수 + 기간 필터 + 페이지네이션 무관 전체 합계

신규 프론트 테스트 15개 (`pages/BizPages.test.tsx`):
- 거래처: 목록 표시, 필수값 검증(미저장), 등록 성공 후 목록 갱신(POST+GET 재호출), 삭제 확인창 후 DELETE, 이력 있음 409 안내, viewer 버튼 미표시, 검색 q 파라미터
- 상품: 목록+재고 join 표시(/inventory 1회 호출 확인), 재고 API 실패 시 "조회 실패"(0 오표시 없음), 중복 상품코드 필드 오류, 잘못된 금액 차단
- 경비: 목록+summary API 합계 표시(페이지 합산 아님 검증), 0원 이하 차단, 필수값 검증, 기간 필터 from/to 파라미터

### 실제 브라우저 + 실제 DB(dev.db) 검증

API 수준 (실제 서버 uvicorn + SQLite):
- 거래처 type=corp/individual 필터 정확히 동작
- 경비 summary: 전체 20,000원/2건, q=검색 시 12,000원/1건 — 범위별 정확
- 매출 있는 거래처 DELETE → 409 CUSTOMER_HAS_TRANSACTIONS
- 매출 품목 있는 상품 DELETE → 409 PRODUCT_HAS_TRANSACTIONS
- 비활성화(PATCH is_active=false)는 정상 200
- 이력 없는 거래처/상품 DELETE → 204

브라우저 UI (http://localhost:5173):
- 거래처 화면: 실제 데이터(E2E법인/개인) 표시, 검색/필터/수정/삭제 버튼 렌더링
- 거래처 등록 모달: 입력→저장→"저장 중…" 전환→목록에 신규 행 즉시 반영 확인
- 상품 화면: 상품코드/상품명 실데이터 표시
- 경비 화면: "조회 범위 합계 20,000원" 표시 — summary API 기준
- 워크스페이스 드롭다운 전환→새로고침 후 선택 유지
- **PERSONAL 워크스페이스에서 /app/customers 직접 URL 접근 → "접근 권한 없음" 차단 확인**

### 미검증 항목
- 모바일 실기기 화면 (반응형 CSS만 구현) — 미완료 유지
- TiDB 실접속 테스트 9개 — 접속 정보 없어 skip 유지
- viewer 계정 실제 브라우저 확인 — 목 테스트로 대체 (백엔드 RBAC는 기존 테스트로 검증됨)


## 3단계-5C/5D 검증 결과 (2026-12-02)

| 구분 | 결과 |
|---|---|
| backend pytest 전체 | 137 passed / 9 skipped(TiDB) / 0 failed |
| frontend vitest 전체 | 76/76 (8개 파일) |
| tsc·vite build | 통과 |
| oxlint | 오류 0(기존 경고만) |
| npm audit | 0 vulnerabilities |
| 5C 실서버 E2E 시나리오 | 22/22 PASS (e2e_5c_scenario.py) |
| 5D 실서버 시나리오A 잔액 정합성 | 10/10 PASS |
| 5D 카드·비활성·격리 API | 정합성 PASS(부호 정책 확인 후 표기 보정) |
| 브라우저 화면 검증(5D) | 계좌/수입지출/카테고리/분석/홈 렌더링·금액 일치 확인 |
| 권한(실브라우저+API) | COMPANY→B2C 차단, PERSONAL→B2B 차단, viewer 읽기 전용+403 확인 |
| 미검증 | TiDB 동시성(skip 9), 모바일 실기기 |


## 3단계-5E (2026-12-03)

| 구분 | 결과 |
|---|---|
| backend pytest | 137 passed / 9 skipped / 0 failed |
| frontend vitest | 85/85 passed (신규 9: 일정·할일·문서) |
| tsc / build / oxlint / npm audit | 통과 / 통과 / 오류0(기존경고) / 0건 |
| 실서버 API 시나리오 | 21/21 PASS (e2e_5e_scenario.py) |
| 실브라우저 렌더링 | 일정·할일·문서함·홈 연동 정상 |
| 권한·격리 | 타 WS 조회 차단, COMPANY→B2C 403 확인 |
| 미검증 | TiDB 동시성 9건 skip, 모바일 실기기, 토큰 만료 재현 |


## 3단계-5F 전체 통합 테스트 (2026-12-03)

### 자동화 회귀
| 구분 | 결과 |
|---|---|
| backend pytest | 137 passed / 9 skipped(TiDB 미접속) / 0 failed |
| frontend vitest | 85/85 passed |
| tsc / 빌드 / oxlint / npm audit | 통과 / 통과 / 오류0(기존 경고만) / 0건 |

### 실서버 API 통합 시나리오(직접 호출)
| 시나리오 | 결과 |
|---|---|
| B2B 전체 흐름+예외(e2e_5f_b2b_scenario.py) | 50/50 PASS — 발주/부분입고/매출계산/출고차감/부분·전액수금/조정/경비 + 초과입고·재고부족·음수조정·초과수금·멱등키·취소후속·상태전이·비활성·역할·타워크스페이스 차단 + SOLE_PROPRIETOR 동일 흐름 |
| B2C 전체 흐름(e2e_5f_b2c_scenario.py) | 30/30 PASS — 잔액 정합 수치(185/187/192만), 계좌 변경 양쪽 반영, 유형 변경 상쇄(카테고리 동시 변경 시), 카드 부채 분리, 시스템 카테고리 422 보호, 월 경계 일정 겹침, 한글 태그, 재로그인 유지, 전환 격리 |
| 보안(e2e_5f_security.py) | 18/18 PASS — 비인증/위조토큰 401, 타워크스페이스·X-Workspace-Id 변조 차단, SQLi/XSS 무해, 오류 응답 민감정보 미노출, 비밀번호 해시, CORS non-*, 중복 이메일, 로그아웃 refresh 폐기, 모듈 비활성 403, B2B↔B2C 교차 차단 |

### 실제 브라우저 검증
| 항목 | 결과 |
|---|---|
| 토큰 자동 갱신 | PASS — 손상(만료 동일 401) access 주입 후 /app 진입 시 refresh 갱신→원요청 재시도→홈 렌더. 무한 재시도 없음. dev StrictMode 이중 마운트로 refresh 최대 2회(운영 빌드 단일 마운트에서는 1회 — 공유 Promise 로직 정상) |
| refresh 폐기 | PASS — 토큰 제거+로그인(/) 이동 |
| 로그인 UI | PASS — 잘못된 비밀번호 오류 표시·차단, 정상 로그인 /app 진입 |
| 로그아웃 | PASS — 인증+워크스페이스+쿼리 캐시 제거, 로그인 이동 |
| 화면 렌더링 | 홈/거래/분석 등 렌더 정상 — 미리보기 폭 202px 극소로 실제 해상도별 레이아웃 검증은 환경 한계로 미검증 |

### 캐시 키 전수 검사
- 발견·수정: SalesPage/PurchasesPage/InventoryPage의 `['home', wsId]` 무효화가 어떤 쿼리에도 매칭되지 않아(홈 키는 `[String(wsId), ...]`) B2B 변경 후 홈 미갱신 → `[String(wsId)]` 무효화로 수정(5E 개인 화면과 동일 패턴)
- 확인 정상: 로그인·로그아웃·워크스페이스 전환 시 queryClient.clear/removeQueries로 이전 데이터 제거, 모든 업무 쿼리 키에 wsId 포함

### 마이그레이션
- 단일 head(5c01a8e2f3d4), 신규 빈 DB 전체 upgrade / downgrade -1 / 재-upgrade 성공, 개발 DB 무손상(26 테이블)


---

## 4단계-1 공통 파일 관리 테스트 (2026-12-03)

| 구분 | 결과 |
|---|---|
| backend pytest 전체 | **165 passed / 9 skipped(TiDB) / 0 failed** |
| 신규 test_files.py | 28/28 통과 |
| 실서버 e2e_41_files.py | **29/29 PASS** |
| frontend vitest | 85/85 통과 |
| tsc / 빌드 / oxlint / npm audit | 통과 / 통과 / 오류 0 / 0건 |
| 마이그레이션 적용·롤백·재적용 | 성공(별도 테스트 DB, 개발 DB 무손상) |

### 신규 테스트 커버리지(tests/test_files.py)
- 업로드: 정상 PNG/JPEG/PDF·한글 파일명 / 빈 파일·미지원 형식(txt/sh)·시그니처 위장(PDF→png)·손상 PNG·손상 PDF·20MB 초과(413)·경로 조작 파일명 정제 / 중복 재사용·동일명 다른 내용 별개·워크스페이스 간 독립.
- 관리: 목록·상세·검색·형식 필터 / 다운로드 SHA-256 무결성·nosniff·attachment / 이미지 미리보기(CSP)·PDF 미리보기 422 / 삭제 후 접근 차단·재업로드 독립.
- 보안: 비인증 업로드·다운로드 차단 / 교차 워크스페이스 상세·다운로드·삭제·목록 차단 / 존재하지 않는 ID 직접 접근 차단.
- 문서함 연결: 정상 연결 / 교차 워크스페이스 연결 403 / 미존재 파일 422 / 참조 중 삭제 409 보호 / 연결 해제 후 삭제 가능 / COMPANY 워크스페이스 공통 사용.

### 실서버 검증(e2e_41_files.py) — 29/29
업로드·다운로드 SHA-256 일치·한글 Content-Disposition·보안 헤더·중복 재사용·격리 5종·비인증 2종·위장/손상/빈 파일·문서함 연결·참조 보호·해제 후 삭제·필터·한글 검색·기존 B2C API 회귀.

### 미검증
- TiDB 실접속 동시성(skip 9건 유지) / viewer 역할 실제 업로드 차단은 구조적 검증 / 동시 업로드 경합 실측 없음.


---

## 4단계-2 OCR 테스트 (2026-12-03)

| 구분 | 결과 |
|---|---|
| 신규 test_ocr.py | 17/17 통과(실제 Tesseract 실행 통합 포함, 환경 테스트는 엔진 없으면 skip 설계) |
| 실서버 e2e_42_ocr.py | **22/22 PASS** — 백그라운드 워커 실처리·한국어 금액/사업자번호 추출·재사용·재처리·pdf_text/혼합 방식·페이지초과 실패·격리·삭제보호·COMPANY·일반 API 무중단 |
| 정확도 실측 | 한국어 CER 2.4% / 영어 0% / 혼합 4% — 정답 대비 공백 제거 NFC 정규화 후 Levenshtein |
| 미검증 | viewer 역할 실차단(구조 검증), TiDB 동시성, 90도 회전 보정, 대용량 장시간 부하 |

### 보안 스캔 미검증 명시
pip check는 의존성 호환성 검사일 뿐 취약점 스캔이 아님 — 백엔드 보안 스캐너(pip-audit 등) 미실행, 미검증으로 기록.

---

## 4단계-3 AI 문서 분석 테스트 (2026-12-03)

### 전체 회귀 요약

| 구분 | 결과 |
|---|---|
| backend pytest 전체 | **208 passed / 9 skipped(TiDB 미접속) / 0 failed** — 5분 12초 |
| frontend vitest | **85/85 passed** |
| frontend tsc+build | 통과(`npm run build`에 tsc 포함) |
| oxlint | 오류 0, 기존 purity/static-components 경고만 |
| npm audit | 0 vulnerabilities |
| pip check | No broken requirements found |
| pip-audit | **138 known vulnerabilities in 4 packages** — 완료 조건이 아니라 별도 승인 필요 사항으로 문서화 |
| migration | 단일 head `e6f3a4b5c7d8`, 별도 SQLite 테스트 DB upgrade→downgrade base→re-upgrade 모두 성공 |
| 실서버 AI 분석 E2E | **33/33 PASS** (`backend/e2e_43_analysis.py`) |
| 기존 파일 실서버 회귀 | **29/29 PASS** (`e2e_41_files.py`) |
| 기존 B2B 실서버 회귀 | **50/50 PASS** (`e2e_5f_b2b_scenario.py`) |
| 기존 보안 실서버 회귀 | **18/18 PASS** (`e2e_5f_security.py`) |
| 기존 B2C 실서버 회귀 | **30/30 PASS** — 초기 2건은 스크립트 설계 오류로 확인 후 정정 |

### AI 분석 자동화(`tests/test_analysis.py`)

22/22 통과. 검증 항목: 문서 유형 분류, 구조화 sv1 스키마, 누락 필드 null, 잘못된 연도 null+review, 금액 불일치 경고, 프롬프트 인젝션 감지 후 데이터로만 처리, 원문 근거 불일치 차단, 상태 전이, 중복 활성 분석 409, 완료 결과 재사용, 실패 재시도 원자성, 입력 토큰 상한, 타임아웃/Provider 오류, 삭제 파일 차단, 교차 워크스페이스 차단, viewer 실행 차단, 외부 Provider 비활성/예산 0 차단, Mock Provider와 규칙 Provider의 `is_real_llm=False` 구분, interrupted 재시도.

### 실서버 AI 분석 E2E — 33/33 PASS

실제 Tesseract OCR과 규칙 기반 Provider를 사용했다. Mock/실제 LLM이 아니며 실제 LLM 정확도를 측정한 것이 아니다.

- PERSONAL/COMPANY/SOLE_PROPRIETOR 워크스페이스에서 분석 동작
- 실제 한국어 영수증 OCR 완료 후 `영 수 증` 같은 OCR 공백 삽입을 공백 제거 비교로 보정해 receipt 분류
- 사업자번호 `123-45-67890`, 합계 `6500` 구조화 및 evidence verified 저장
- OCR 날짜 오인식은 자동 수정하지 않고 null+warning+review 처리
- 프롬프트 인젝션 문구는 실행하지 않고 경고+review 처리
- 금액 불일치 경고 확인
- 완료 결과 재사용, 목록/상세/결과 API, 비인증·교차 워크스페이스 차단, viewer 실행 차단/조회 허용
- 분석 참조 원본 파일 삭제 409 보호
- 서버 재시작 시 processing 작업 `ANALYSIS_INTERRUPTED` 복구 후 retry 성공
- Provider 상태는 rules, external_enabled=false, monthly_budget_krw=0, is_real_llm=false

### OCR 회전 보정 실측

`tests/fixtures/ocr/rotation_quality_check.json` 기준:

| fixture | 보정 전 CER | 보정 후 CER | 보정 | 사업자번호/금액 | 시간 증가 |
|---|---:|---:|---|---|---:|
| rotated90_cw | 1.0000 | 0.0238 | OSD 270° | 복구/복구 | 1.65배 |
| rotated180 | 1.0000 | 0.0238 | OSD 180° | 복구/복구 | 2.44배 |
| rotated270 | 1.0595 | 0.0238 | OSD 90° | 복구/복구 | 3.00배 |
| 기존 rotated90 | 0.9167 | 0.4524 | OSD 90° | 사업자번호 복구, 금액 일부 미복구 | 2.26배 |

회전 보정 후에도 `2026-12-15`는 `20226-12-15`로 남는 OCR 오류가 있다. 이는 분석 단계에서 자동 수정하지 않고 null+review로 방어한다.

### 백엔드 취약점 검사 결과

- `pip check`: 의존성 충돌 없음. 이는 취약점 없음을 의미하지 않는다.
- `pip-audit`: 4개 패키지 138건. 결과 원본 `backend/pip-audit-final.json`.

| 패키지 | 현재 | 건수 | 안전 버전 후보 | 영향/판단 |
|---|---|---:|---|---|
| Pillow | 11.3.0 | 59 | 12.1.1/12.2.0/12.3.0/13.0.0 | 파일 무결성 검증·OCR 이미지 처리에 직접 사용. 메이저 업그레이드라 별도 승인 및 전체 OCR/이미지 회귀 필요 |
| pypdf | 5.9.0 | 67 | 6.7.4~6.9.2 | 애플리케이션 소스에서 직접 import하지 않음. 실제 PDF 처리는 pypdfium2. 제거 또는 업그레이드 후보이나 requirements 변경 승인 필요 |
| python-multipart | 0.0.21 | 6 | 0.0.22~0.0.31 | FastAPI 파일 업로드 multipart 처리에 직접 사용. 패치 업그레이드 가능성 높지만 파일 업로드 회귀 필요 |
| pip | 25.0.1 | 6 | 25.3~26.2 | 개발 가상환경 설치 도구. 런타임 애플리케이션 코드 아님. 가상환경 내 업그레이드 가능하나 별도 적용은 보류 |

이번 작업에서는 사용자 지시에 따라 주요 라이브러리 업그레이드를 적용하지 않았다. 취약점 해결은 사용자 결정 필요 사항이다.

### 미검증 유지

- 실제 LLM 추론 및 실제 LLM 정확도: 미실행
- TiDB 실접속 및 다중 인스턴스 동시성: 미검증(skip 9건 유지)
- 운영용 외부 작업 큐: 미구현
- 모바일 실기기/실제 브라우저 종합 UI: 4단계-3 범외 또는 미검증


### B2C 스크립트 정정 내용

초기 실행의 C14/C20 실패는 애플리케이션 회귀가 아니었다. C14는 수입 분류를 유지한 채 거래 유형만 expense로 변경해 API의 CATEGORY_TYPE_MISMATCH 방어가 정상 작동한 것이므로, 시나리오를 expense 분류 동반 변경으로 정정했다. C20는 존재하지 않는 DELETE `/categories/{id}`를 호출해 405가 발생했으므로 실제 보호 계약인 시스템 분류 PATCH 변경 차단(422)을 검증하도록 정정했다. 정정 후 **30/30 PASS**.

### 최종 코드 기준 집중 재검증

최종 규칙 보강(OCR 공백 비교·영문 supply 키워드) 반영 후 `tests/test_analysis.py + tests/test_ocr.py`를 재실행해 **43 passed / 0 failed**를 확인했다. 이는 전체 pytest 208 passed와 별도의 최종 코드 확인이다.

---

## 2026-12-03 — 4단계-3B/3C 검증 기록

### 3B 의존성 취약점 해결 후 회귀
| 항목 | 결과 |
|---|---|
| backend pytest | **208 passed / 9 skipped / 0 failed**(351초, 기준선 동일) |
| pip-audit | **No known vulnerabilities found**(138건→0건) |
| 스모크 | Pillow 13·pypdf 7 정상 |

### 3C 실제 로컬 LLM 검증
| 항목 | 결과 |
|---|---|
| Ollama 서버/모델 | v0.40.21 / qwen3:4b 정상 |
| 실추론 벤치마크 | 3/3 케이스 완료 — 상세 `LLM_BENCHMARK_REPORT.md` |
| 문서 유형 분류 | 3/3 정확 |
| 의미적 오류 감지 | 무효 날짜(20226) 모델 자체 경고 확인 |
| 비용 | 0원(실제) |

### 3C 실서버 통합 검증(e2e_43c_ollama.py, LLM_PROVIDER=ollama)

| 항목 | 결과 |
|---|---|
| 실서버 통합 검증 | **17/17 PASS** |
| is_real_llm / provider | True / ollama |
| 사업자번호 정확 추출 | PASS(근거 정규화 후) |
| 무효 날짜(20226) null 방어 | PASS — sv1 스키마 검증이 차단+검토 필요 표시 |
| 비용/토큰 | 0원(실제) / Ollama 실측 기록 |
| 재사용·워크스페이스 격리·무중단 | PASS |

**검증 중 발견·수정한 실제 결함 2건**
1. `get_provider_by_name`에 ollama 분기 누락 — 외부 차단 게이트로 빠져 503 발생 → 로컬 Provider는 외부 게이트 이전에 분기하도록 수정. 외부(openai) 차단은 유지됨을 테스트로 확인
2. LLM 근거 출력 형식 불일치 — 모델은 문자열 근거를 출력하나 sv1은 `{"raw": ...}` 객체 기대 → OllamaProvider에서 정규화. 수정 전에는 모든 필드가 근거 없음으로 차단됐으며, 이는 방어 계층이 설계대로 작동했음을 보여줌(오류 데이터가 저장되지 않음)

### 결정적 테스트 환경 수정(3C 최종)
- 문제: 개발 `.env`의 `LLM_PROVIDER=ollama`가 pytest에도 적용되어 분석 테스트 8건 실패(실제 LLM 호출·review 상태 차이)
- 수정: `tests/conftest.py`에서 `LLM_PROVIDER=rules` 고정 — 단위 테스트는 항상 결정적이며, 실제 LLM 검증은 test_llm_ollama.py(Provider 직접 생성)와 e2e가 담당
- 검증: test_analysis.py + test_llm_ollama.py **26 passed**(실제 추론 2건 포함)

### 3B/3C 최종 회귀(2026-12-03 최종)

| 항목 | 결과 |
|---|---|
| backend pytest | **212 passed / 9 skipped / 0 failed**(495초 — 기준선 208 + 신규 ollama 테스트 4) |
| frontend vitest | **85/85 PASS** |
| frontend tsc -b / build | PASS |
| 실서버 LLM 통합(e2e_43c_ollama) | **17/17 PASS** |
| pip-audit | **0건** |

---

## 2026-12-07 — 4단계-4 문서 매핑·검증 검증 기록

### 단위 테스트(tests/test_mapping.py — 39개)
| 영역 | 결과 |
|---|---|
| document_types 시드 9종·중복 방지 | PASS |
| target_registry 화이트리스트(임의 테이블/SQL/함수 경로 차단) | PASS |
| 거래처: 사업자번호 정확/이름 충돌/동명 복수/역할·비활성 차단/미존재 시 미생성/유사 후보/교차 ws 격리 | PASS |
| 상품: 코드 정확/코드-이름 충돌/비활성/track_inventory 구분 | PASS |
| 금액: 정상 계산/LLM 산수 오류 감지(자동 수정 아님)/음수 차단/20226 날짜 미수정 | PASS |
| 계좌: 복수 카드 선택 필요/비활성 제외, 카테고리: 유형 불일치 제외/키워드 추천 시 review | PASS |
| 매핑 통합: B2C 영수증·B2B 경유/방향 불명 review/재사용/재매핑 이력/원본 분석 보존/실패 분석 거부 | PASS |
| 입고: 초과 수량 오류/취소 발주 차단, 중복: 확정 중복 감지 시 review | PASS |
| API 보안: viewer 차단/교차 ws 404/미인증 차단/대상 목록 ws 유형별 분리 | PASS |
| 실제 업무 데이터 미변경(가계부·경비) | PASS |

### 실서버 통합(e2e_44_mapping.py, 실제 LLM 분석 결과 사용)
- **32/32 PASS** — B2B: 거래처·상품 등록, 문서 유형 9종, 영수증 매핑(b2b_expense), 사업자번호로 한국부품상사 매칭(OCR 공백 잡음에도 bizno_exact), 후보 API, 재사용·재매핑 이력, 교차 ws 차단, 경비/매입/매출 미생성
- B2C: 계좌 3개, 매핑(b2c_transaction), 복수 카드 임의 선택 안 함, 카테고리 후보, 잔액·거래 미변경, 문서함 대상
- 실제 LLM 연동: 서버 LLM_PROVIDER=ollama 상태에서 실제 qwen3:4b 추론 결과가 매핑 입력으로 사용됨(재추론 없이 저장 결과 재사용 원칙 준수)

### 발견·수정한 오류
1. 마이그레이션 컬럼 누락(TimestampMixin의 deleted_at·nullable) — 신규 빈 테이블만 재적용해 수정, 기존 데이터 무손상
2. (이전 3C) ollama 분기 누락·근거 형식 — 3C에서 수정 완료

### 4단계-4 최종 회귀
| 항목 | 결과 |
|---|---|
| backend pytest | **251 passed / 9 skipped / 0 failed**(544초 — 기준선 212 + 매핑 39) |
| frontend vitest | 85/85 PASS, tsc·build PASS |
| pip check | No broken requirements |
| pip-audit | **0건 유지** |
| npm audit | 0건 |
| 마이그레이션 적용/롤백/재적용 | PASS(임시 DB), 단일 head f7a4b5c6d8e9 |
| 실서버 매핑 e2e | **32/32 PASS** |
| oxlint | 기존 파일 2건 경고(SalesPage/PurchasesPage — 이번 변경 무관, 사전 존재) |


---

## 4단계-5 검토·승인·등록 테스트(2026-12-07)

### pytest — tests/test_reviews.py 33/33 통과
- 검토 생성·재사용(매핑당 1건), 원본 매핑 보존, 수정 이력(field/before/after/user/reason)
- 금지 필드 차단(sql/table/__class__/_접두), 오래된 버전 수정·승인 차단(REVIEW_VERSION_CONFLICT)
- 필수값 누락 승인 차단, 승인 후 수정 시 무효화, 반려·재개
- B2C 잔액 1,000,000→993,500 정확, 카드 부채(-6,500)와 은행 자산 분리
- 미승인·반려 등록 차단, 멱등 재시도 결과 동일·이중 차감 없음, 다른 멱등키 충돌(409)
- 계좌 비활성화 후 등록 차단 + 롤백, 사용자 수정도 검증 우회 불가(음수 금액)
- B2B 경비/매입 초안(draft·재고 무증가)/매출 견적(quote·3,300,000 서버 계산·재고 무감소)/문서함 file_id 연결
- 원자성: 감사 실패 시 거래·잔액·입고·재고 전체 롤백, registering 잔류 없이 register_failed, 재시도 정상
- 입고 8건: 40+60 2단계 재고 100·완료, 초과 차단, 취소 발주 차단, 승인 후 잔여 변경 차단, 중복 방지, 타 ws 차단
- API: viewer 승인 403, 교차 워크스페이스 404, 전체 흐름(6,501→6,500 수정 후 등록)

### 실패 테스트 4건 원인 분석(모두 해결)
- viewer 토큰 시그니처 — 테스트 픽스처(업무 로직 무관)
- file_id/doc_no/supply/tax/total_amount 필수 입력 — 서버 채번·재계산 필드의 분류 정정(검증 약화 아님)

### 전체 회귀
- backend: 283 passed / 9 skipped / 1 failed — 실패는 실제 LLM 추론 테스트의 LLM_SERVER_ERROR로,
  동시 실행된 실서버 e2e와 Ollama 단일 인스턴스 부하 경합이 원인(코드 변경 무관). 격리 재실행으로 확인 필요
- frontend: vitest 통과, tsc 통과, build 통과, npm audit 0건
- oxlint: 기존 지적 2건(SalesPage/PurchasesPage useState lazy initializer로 해소). 잔여 경고는 사전 존재 패턴 유지
- pip-audit 0건, pip check 정상
- 마이그레이션 a8b5c6d7e9f0: 롤백·재적용 검증, TimestampMixin 컬럼 일치(4단계-4 결함 재발 없음)

### 실서버 e2e — e2e_45_review.py 41/41 PASS(rules Provider, 결정적 시나리오)
- B2C: 필수값 누락 승인 차단·미승인 등록 차단·SQL 필드 차단·오래된 버전 승인 차단·승인·등록·
  잔액 993,500 정확·가계부 반영·멱등 재시도 잔액 유지·다른 멱등키 충돌·원본 증빙 연결
- 카드: 부채 -12,000 증가·은행 자산 분리 유지. 문서함: 등록·file_id 연결·참조 파일 삭제 보호
- B2B: 매입 초안(draft·서버 금액 110,000·재고 무증가)→기존 방식 발주 확정→입고 40 등록·
  재고 40 증가·부분 입고 상태·중복 입고 방지 재고 유지. 매출 견적(quote·3,300,000). 경비 등록·목록 반영
- 보안: 교차 워크스페이스 목록 격리·비인증 차단
- 픽스처: 한글 영수증 tests/fixtures/ocr/receipt_kr.png 재사용 + 영문 텍스트 PDF(표준 폰트)
  — embedded TTF 한글 PDF는 pypdfium2 추출 시 CID 깨짐을 확인해 문서화

### 실제 LLM 전체 흐름 — e2e_45_llm.py 11/11 PASS
- 신규 실제 추론: receipt_kr.png 업로드→Tesseract OCR→qwen3:4b 분석(provider=ollama 확인)
  →매핑→b2c_transaction 검토 생성→사용자 수정→승인→실제 등록→잔액 993,500 정확·증빙 추적
- 신규 실제 추론 1건: 업로드→Tesseract OCR→qwen3:4b 분석→매핑→수정→승인→등록→잔액 검증
- 회귀 중 실패했던 test_real_inference_simple_json은 격리 재실행 통과(79.5초)
  — 실패 원인은 동시 실행된 실서버 e2e와의 Ollama 단일 인스턴스 부하 경합(코드 결함 아님)
- 이전 실제 LLM 실행(ollama 서버, e2e 초기 실행)에서 문서함 등록 전체 흐름 통과 확인

---

## 4단계-6 프론트엔드·실제 브라우저 검증(2026-12-07)

### 자동 테스트
| 항목 | 결과 |
|---|---|
| backend 결정적 전체 회귀 | **283 passed / 9 skipped / 2 deselected**(480.72초) |
| real_llm 분리 테스트 | **2 passed / 292 deselected**(130.56초) |
| frontend vitest | **10 files / 88 tests PASS** |
| frontend TypeScript/build | PASS |
| oxlint | 오류 0건, React 경고 다수(기능 실패 아님) |
| pip check | PASS |
| pip-audit | 0건 |
| npm audit --omit=dev | 0건 |

### 실제 브라우저 B2C 통합
- qwen3:4b 실제 추론: OCR(Tesseract) → LLM 분석 → 매핑 → 검토 → 사용자 수정 → 서버 재검증 → 승인 → 명시적 등록 완료
- 계좌 잔액: 1,000,000원 → 993,500원 정확
- 승인만으로는 거래 생성·잔액 변경 없음 확인
- 동일 멱등키 재시도 중복 거래 없음, 다른 키 409 확인
- 개인 홈 자산·최근 거래 즉시 반영 확인
- 인증 Blob 이미지 미리보기 정상 렌더링 확인
- 중복 파일 재업로드는 duplicate=true로 기존 파일 재사용 확인

### 보안·정합성 관찰
- 무효 날짜(20226-12-15)는 AI/서버가 임의 수정하지 않고 차단
- 원본 OCR·AI 추출값은 보존하고 review_jobs.edited_data만 수정
- 수정 사유·이전값·이후값·사용자·시각이 edit_history에 저장
- 서버 최신 검증 통과 전 승인 불가, 등록은 승인과 분리

### 미검증
- B2B 브라우저 6종 등록, 카드 지출, 개인 문서함 브라우저 시나리오
- viewer/교차 워크스페이스 UI 브라우저 시나리오(백엔드 테스트는 통과)
- 해상도별 실제 모바일 기기 검증
- TiDB 9건·다중 인스턴스 동시성(기존 미완료 유지)


---

## 4단계-6E 추가 실제 브라우저·권한·반응형 검증(2026-12-07 심야, 집 PC)

### 환경 및 자동 회귀
| 항목 | 결과 |
|---|---|
| backend 결정적 전체 회귀 | **283 passed / 9 skipped / 2 deselected**(435.51초) |
| real_llm 분리 테스트 | **2 passed / 292 deselected**(107.36초) |
| Tesseract portable 5.4.0 | 한/영 OCR 및 회전 OSD 검증 통과 |
| Ollama qwen3:4b | 100% GPU 실행 확인(RTX 4060, VRAM 약 6.1GB) |
| LLM 벤치마크 | receipt_kr 16.297초, receipt_en 5.483초, mixed_kr_en 4.733초 |

### B2B 실제 브라우저 등록
| 시나리오 | 브라우저/서버 결과 |
|---|---|
| 기업 경비 #29 | 무효 OCR 날짜 차단 → 사용자 수정 → 승인/등록 분리 → expense id 9, 6,500원 |
| 매입 발주 초안 #30 | 다중 품목 복원 → purchase id 19 / PO-00001 draft, 서버 합계 11,110,000원 |
| 매출 견적 초안 #31 | 고객사·다중 품목 복원 → sale id 46 / S-00001 quote, 서버 재계산 4,433,000원 |
| 입고 40 #32 | receipt id 28, BRW-P1 입고 40/잔여 60, 재고 40 |
| 입고 60 #33 | receipt id 29, BRW-P1 입고 100/잔여 0, 재고 100 |
| 초과 입고 #34 | 잔여 0에 70 입력 — 서버 검증·승인 모두 차단, 등록 버튼 비활성, 재고 변화 없음 |

PO-00001은 BRW-P2 5개가 미입고로 남아 전체 상태는 `partially_received`, 진행률 95%다. 이는 오류가 아니라 다중 품목 발주의 부분 입고 계산 결과다.

### B2C 실제 브라우저 등록
| 시나리오 | 결과 |
|---|---|
| 카드 지출 #35 | transaction id 35, 12,000원, 카드 잔액 -12,000원, 은행 잔액 1,000,000원 유지 |
| 개인 문서함 #36 | document id 15, file id 78 연결, 제목/분류/날짜/태그 저장 |

### viewer·교차 워크스페이스
- 기업 워크스페이스 상단에 `조회 전용` 표시, 데이터 조회 가능.
- 업로드 파일 선택·검토 수정·재검증·승인·반려·등록은 disabled 또는 미표시.
- API: 기업 읽기 성공, 기업 쓰기 `POST /purchases` 403, 타인 개인 워크스페이스 113 조회 404, viewer 본인 워크스페이스 115 읽기 성공.

### 반응형·접근성
- 실제 브라우저 235×666px: 사이드바 숨김, 햄버거 열기/메뉴 이동 후 닫힘 확인.
- headless Chromium: 390px mobile 사이드바 숨김+표 가로 스크롤, 768/1365px 사이드바 static+스크롤 없음.
- 승인 모달은 포커스된 버튼 Enter 실행 가능. 단 `role="dialog"`, `aria-modal`, Escape 닫기, 자동 포커스/포커스 트랩은 미구현 — 접근성 개선 필요.
- 긴 한글 파일명, 다중 품목, 고액 11,110,000원, 입고 진행률 95% 표시 확인.

### 미검증 유지
- 실제 모바일 기기 검증
- TiDB 9건·다중 인스턴스 동시성

---

## 4단계-7 최종 통합/보안/품질 검증 (2026-12-08)

### 자동화 테스트

| 항목 | 결과 |
|---|---|
| backend 결정적 전체 회귀 | **283 passed / 9 skipped / 2 deselected / 0 failed**(413.66초) |
| real_llm smoke(`tests/test_llm_ollama.py`) | **2 passed / 2 deselected**(8.57초) |
| frontend vitest | **11 files / 93 tests PASS**(25.55초) |
| frontend production build | PASS(경고: 500kB 초과 chunk 1개) |
| pip check / pip-audit | 오류 0건 / 알려진 취약점 0건 |
| npm audit 운영+개발 | 취약점 0건 |
| oxlint | 오류 0건, 기존 React 경고만 존재 |

### SOLE_PROPRIETOR 실제 API·DB·브라우저

- `backend/e2e_47_sole_proprietor.py`: **27/27 PASS**
- 영수증 업로드→OCR→qwen3:4b 분석→사용자 수정/승인→등록→`b2b_expense` 반영 확인
- 동일 idempotency-key 재시도 중복 생성 없음, 다른 key 충돌 차단
- viewer 조회 가능·승인/등록/쓰기 차단, B2C target 자동 제외 확인
- headless Chromium `/app/ai-documents`: 사업 메뉴 표시, 개인 메뉴 숨김, 검토 상세에서 등록 완료/원본 증빙/업무 이동 링크 확인
- 스크린샷: `%TEMP%\aierp_sole_browser_shots\sole_ai_review.png`

### 접근성/반응형

- 공통 Modal: role/aria, 초기 포커스 안전 배치, focus trap, Escape, 포커스 복원, 중첩 모달, 작은 화면 스크롤 보완
- AppLayout: 데스크톱 햄버거 `display:none`, `aria-expanded/controls`, 모바일 오프캔버스 유지
- headless Chromium viewport 1920/1366/768/390/360 확인: 데스크톱 정적 사이드바, 모바일 오프캔버스와 테이블 내부 가로 스크롤 정상

### 실제 LLM 확대 평가(qwen3:4b, 40건)

- 문서 유형 100.0%, 공급자 100.0%, 고객 97.5%, 날짜 97.5%, 문서번호 92.5%
- 공급가/부가세 100.0%, 합계 97.5%, 품목 수량/금액/품목명 97.1%
- 사업자번호 47.5%(검증 후) — qwen3:4b가 하이픈/콜론을 혼합하는 한계 확인
- 평균 6.7336초, 최대 8.858초, 평균 72.26 tokens/sec, LLM 호출 오류 0건
- schema 준수 100.0%, evidence 검증 99.7%

### 미검증/잔여 과제

- 실제 모바일 기기 검증 없음
- TiDB 실접속 9건 skip, 다중 인스턴스/운영형 큐 미검증
- qwen3:4b 사업자번호 보조 추출/교정 개선 필요
- 운영 HTTPS/도메인/백업/모니터링 미검증

---

## 5단계-3 실행 결과 (2026-12-08, 자연어 의도 파악·도구 자동 선택·답변 생성)

### 결정적 테스트(LLM 무관)
- `pytest tests/test_assistant_nlp.py`: **20 passed**
  - 한국어 날짜 해석(오늘/이번 주/지난달/월말·연도 경계/윤년), 의도 스키마 검증(허용 외 필드·SQL·URL 차단, 미등록 도구 제거), 엔티티 매칭(정확/정규화/동명 복수/미존재/타 워크스페이스), 답변 수치 검증(근거 없는 수치 탐지), 전체 파이프라인(의도→도구→답변), 쓰기 의도 실행 차단, 워크스페이스 격리
- backend 전체 회귀(평가 부하 병행 측정): **299 passed / 25 skipped / 2 deselected / 0 failed** — skipped 증가분은 Ollama 의존 테스트의 부하 영향으로 추정, 무부하 재측정 예정
- frontend vitest: **12 files / 98 passed**(AiAssistantPage 채팅 UI 5건 신규), tsc 통과, build 통과

### 실제 LLM 검증(Ollama qwen3:4b 실추론)
- 스모크(`smoke_53_llm.py`, 실제 서버): **7/7 PASS** — 실제 의도 분류·도구 선택·실제 수치(993,500원) 답변, 쓰기 요청("이번 달 식비 5만원 추가해줘") 인식 후 미실행 안내, 요청 전후 계좌 잔액 불변
- 실제 브라우저(localhost:5173): 대화 생성→질문 전송→"의도 분석 중" 실시간 상태 표시→완료 답변에 실제 수치(자산 합계 993,500원) 표시 확인. meta_json에 intent_is_real_llm=true, 도구 b2c_account_overview, 출처 링크 기록 확인
- 발견·수정: 답변 생성이 평가 부하 경합 시 60초 공통 타임아웃 초과 → `llm_assistant_timeout_seconds=300` 분리. 템플릿 폴백은 설계대로 동작했음(근거 없는 수치 미표시)

### 실제 LLM 평가(64개 질문)
- `eval/run_assistant_eval.py`로 측정 — 결과는 `docs/AI_ASSISTANT_BENCHMARK_REPORT.md` 참조

### 보안
- migration 단일 head `c2d3e4f5a6b7`, pip check 0, pip-audit 0, npm audit(운영+개발) 0

---

## 5단계-4 실행 결과 (2026-12-08, 업무 실행 제안·승인 시스템)

### 결정적 테스트(LLM 무관)
- `test_assistant_proposals.py`: **27/27 통과** — 생성·금액 서버 계산(공급가 500만+부가세 50만=총 550만), 동명 거래처 확인 요청, 필수값 누락 needs_info, 금지 키 422, 수정·버전 충돌 409, 승인 후 수정 시 승인 무효화, 반려/취소/중복 승인 차단, 멱등성(동일 데이터 기존 반환·충돌 409), 워크스페이스 격리 404, 타 사용자 수정 403, viewer 생성 403, 만료 승인 410, 인젝션 문자열 데이터 취급, 크로스 워크스페이스 엔티티 미해석, 승인 시점 재검증(계좌 비활성화 후 승인 차단), **실제 업무 데이터 미변경 불변식(B2B·B2C)**
- `test_assistant_write_flow.py`: **5/5 통과** — 채팅→제안 생성(실제 데이터 미변경), 필수값 누락 확인 질문, 미지원 업무 안내, 추출 실패 안전 폴백, 허용 외 필드 정제
- `test_assistant_summary.py`: **5/5 통과** — 장기 요약 생성·버전 증가·원본 보존·실패 시 기존 유지·커버리지 임계·승인 표현 배제 지시·문맥 블록 결합
- `test_assistant_nlp.py` 기존 회귀: **20/20 통과**(하이브리드 규칙 통합 후에도 유지)
- frontend vitest: 기존 98/98 + `ProposalCard.test.tsx` **6/6**(상태 표시·승인 확인 절차·수정 버전 검증·미실행 안내·종료 상태·금액표)
- tsc 통과, frontend build 통과, oxlint 에러 0건(기존 warning만)

### 실서버 검증(LLM 비의존 API)
- PERSONAL: 지출 제안 생성→승인→중복 승인 409·실제 거래 0건
- COMPANY: 매입 발주 100개×50,000원 — 공급가 5,000,000+부가세 500,000=**총 5,500,000원 서버 계산 일치**·실제 발주 0건·재고 미변동 주의 문구 표시

### 실제 LLM 브라우저 E2E(2026-12-08 재개 완료)
- 환경: `e2e-prop@example.com` 로그인, PERSONAL `E2E의 워크스페이스` 소유자, Ollama `qwen3:4b` 사용 가능
- 기존 대화에서는 동일 질문이 이전 실패 응답들과 함께 `unsupported`로 처리된 이력이 있었음
- 새 대화에서 `이번 달 식비로 15,000원 썼어. 지출 등록해줘` 전송 → extraction 정상(`action_type=b2c_create_expense`), **개인 지출 등록 제안 카드 생성**, 금액 **15,000원** 확인
- 제안 #4 명시적 승인 완료 → 상태 `approved`, 카드 표시 **승인 완료(미실행)**, `approval_hash` 기록 확인
- 최종 안내 문구 확인: “업무 실행 제안이 승인되었습니다. 실제 업무는 아직 실행되지 않았습니다.”
- DB 교차 확인: workspace 122/account 52/2026-12-08/15,000원 조건의 실제 `personal_transactions` **0건** — 승인 후에도 실제 업무 데이터 미변경 불변식 유지
- 문맥 오염 가설 확정: 동일 요청이 새 대화에서는 정상 추출되고 실패 응답이 누적된 기존 대화에서는 unsupported로 처리됐으므로, write extraction에 포함되는 이전 AI 실패/안내 응답이 미지원 모방을 유발할 수 있음. 후속 수정(실패/안내 AI 응답 제외 또는 write flow 문맥 최소화)은 설계 변경이므로 사용자 승인 후 진행 필요

### 보안
- pip check 정상, pip-audit 0건, npm audit 전체/운영 0건
- migration 단일 head `e4f5a6b7c8d9`

### 실제 LLM 평가(하이브리드 r2/r3)
- 결과 집계는 `docs/AI_ASSISTANT_BENCHMARK_REPORT.md` 참조 — v1 exact 82.8%, v2 78.8%, 순수 LLM 대비 +13.3pp

### 최종 전체 회귀(5단계-4 완료 시점, 무부하)
- backend `pytest -m "not real_llm"`: **336 passed / 25 skipped / 2 deselected / 0 failed**(676초) — 5단계-3 대비 +37건 신규 테스트 모두 통과
- skip 25건은 OCR 엔진 미설치 등 기존 환경 의존(5단계-3과 동일)
- real_llm 단독 재실행(`pytest -m real_llm --tb=short`): **2 passed / 361 deselected / 0 failed**(11.85초) — 이전 실패는 브라우저 검증과 동시 실행 부하에 따른 환경 요인으로 최종 정리
- frontend vitest 전체 **13 files / 104 passed**, tsc·build·oxlint(에러 0)·pip check·pip-audit(0)·npm audit(0) 통과

## 5단계-4 최종 보강 검증(2026-12-08, 문맥 오염 방지 완료)

- write extraction 전용 문맥 분리: AI 실패/미지원/타임아웃/일반 안내 응답, 도구 결과 blob, 승인·반려·취소 제어 문구는 extraction 입력에서 제외하고 원본 메시지는 보존
- 후속 입력 유지: 진행 중 서버 검증 제안은 `[서버 검증 진행 제안]`으로만 구조화해 참조하고, 짧은 계좌/분류/수정 입력은 조회 오분류 시 write로 복구
- 후속 extraction 보강: qwen3:4b가 unsupported 또는 엔티티 누락 응답을 반환해도 active proposal continuation에서 사용자 명시 엔티티만 서버가 제한적으로 보완(복수 후보 자동 선택 없음, 최종은 validate_proposal 재검증)
- 결정적 회귀: `test_assistant_write_flow.py` **11/11 통과**
- 실제 브라우저 COMPANY: `오늘 택시비 12,000원 기업 경비로 등록해줘` → 제안 #6 생성, `교통비로 해줘` → 같은 제안 #6 **version 3 / pending_approval / category_id=2**로 갱신, 명시적 승인 후 `approved`·approval_hash 기록, 실제 `expenses` **0건**
- 실제 브라우저 PERSONAL: `오늘 식비 15,000원 등록해줘` → 제안 #7 생성, `E2E 통장 계좌로 해줘` → 같은 제안 #7 **version 2**로 갱신, 실제 `personal_transactions` **0건**
- 최종 backend 전체 회귀: **359 passed / 9 skipped / 14 deselected / 0 failed**(667.98초). skip 9건은 전부 TiDB 접속 정보 미설정이며 기능 실패를 숨긴 skip가 아님. deselected 14건은 real_llm marker
- real_llm 별도 회귀(이전 실행): **14 passed / 366 deselected / 0 failed**
- frontend: vitest **13 files / 104 passed**, build 통과, oxlint 에러 0건(기존 warning만), npm audit 0건
- backend 보안: pip check 정상, pip-audit 0건
- 실제 업무 실행은 계속 비활성화 — 승인은 제안 상태와 승인 해시만 기록하고 실제 business table은 변경하지 않음

---

## 5단계-5 실행 결과 (2026-12-09, 실제 업무 실행 및 결과 연결)

### 결정적 테스트·정적 검사
- `test_assistant_execution.py`: **7/7 통과** — 9종 어댑터 실제 생성, 개인 지출 잔액 1,000,000→985,000 정합성, 실패 시 거래·잔액 롤백, 같은 멱등키 재시도 retry_count=1, viewer 실행 403, 타 워크스페이스 404, version/approval_hash 불일치 409, 감사 로그 결과 연결, startup 중단 복구
- backend 전체 결정적 회귀: **366 passed / 9 skipped / 14 deselected / 0 failed**(599.69초) — skip 9건은 기존 TiDB 접속 정보 미설정, deselected 14건은 real_llm marker
- real_llm 회귀: **14 passed / 374 deselected / 0 failed**
- frontend vitest: **13 files / 106 tests passed**
- frontend build/tsc: 통과 — 기존 Vite 500kB chunk-size warning만 유지
- oxlint: 오류 0건 — 기존 warning만 유지

### migration·취약점
- migration `f5a6b7c8d9e0` 포함 임시 SQLite 전체 upgrade → downgrade base → 재-upgrade 성공
- 최종 테이블 37개, `assistant_action_executions` 생성 확인, 검증용 임시 DB만 삭제
- pip check 정상, pip-audit **0건**, npm audit **0건**

### 실제 서버·브라우저 검증
- B2C PERSONAL: 실제 로컬 LLM 제안 #7(개인 지출 15,000원) 승인 후 자동 실행되지 않음 확인 → 별도 실행 확인 후 `personal_transaction #39` 생성 및 `/app/transactions?record_id=39` 연결 확인
- B2B COMPANY: 실제 로컬 LLM 제안 #8(`AI실행검증상사`, email/phone/address 추출) 승인 후 자동 실행되지 않음 확인 → 별도 실행 확인 후 `customer #178` 생성 및 `/app/customers?record_id=178` 기존 거래처 화면 표시 확인
- 실행 API와 실행 결과 조회 API 모두 실제 서버 로그에서 200 확인
- 승인 모달과 실행 모달이 구분되고, 실행 전 명시적 확인 없이 business table이 변경되지 않음 확인

### 알려진 제한
- SQLite TestClient로 진짜 다중 프로세스 동시 실행 경합은 완전히 재현하지 못함 — 원자적 UPDATE(status+version+approval_hash)와 실행 멱등키로 방어, TiDB 실접속 검증은 기존 미완료 항목 유지
- 같은 제안 카드가 원본/후속 메시지 아래 중복 렌더링될 수 있음 — 백엔드 멱등성으로 중복 실행은 방지되며 오래된 카드 비활성화는 후속 UX 개선 후보
- 5단계-6은 시작하지 않음


---

# 5단계-6 최종 — 통합 검증 결과(2026-12-09)

## 전체 결정적 backend pytest
- `pytest -rs -m "not real_llm"`: **366 passed / 9 skipped / 14 deselected / 0 failed**(599.76초)
- 5단계-5 기준선(366/9/14)과 정확히 일치 — 테스트 삭제·검증 조건 변경 없음
- skip 9건 전부: `test_tidb_live.py` TiDB 접속 정보 미설정(기존 유지 항목)
- deselected 14건: real_llm marker(별도 실행)
- 체크포인트 2의 skip 25건 원인 확정: OCR 14건(TESSERACT_CMD 이전 PC 경로) + TiDB 9건 + 재실행 확인 2건 — "CPU 경합" 추정은 부정확했음을 정정. TESSERACT_CMD 수정으로 OCR 14건 복구·passed 복원 확인

## real_llm 별도 테스트
- `pytest -m real_llm -rs`: **14 passed / 375 deselected / 0 failed**(558.31초) — 실제 Ollama qwen3:4b 추론 사용, 결정적 회귀와 분리 순차 실행

## frontend
- vitest: **14 files / 120 passed / 0 failed**
- tsc: 오류 0 / oxlint: 오류 0(기존 ui.tsx warning만)
- production build 성공 — index 청크 330kB(gzip 약 100kB) + 페이지별 지연 청크 2~59kB, 총 23개 청크
- 초기 청크 감소(582→330kB)이며 전체 번들 총량은 라우트 분할로 재배치된 것 — 로딩 속도 향상 수치는 측정하지 않음

## 취약점 검사(검사 범위 명시)
- pip-audit: .venv2 가상환경 설치 패키지 **67개 전체** 검사 — 취약점은 pip 자체 6건만(설치 도구이며 프로젝트 런타임 의존성 아님, 기존 기준선과 동일). 프로젝트 의존성 취약점 0건
- pip check: 정상
- npm audit(전체): **0건** / npm audit --omit=dev: **0건**

## 실제 브라우저 검증(localhost, Ollama qwen3:4b)
- B2C: 후보 칩 3개 중 세 번째 직접 선택 정확 반영(v1→v2), 승인 후 잔액·거래 불변(DB 대조), 별도 실행 후 카드 부채 8,000원·거래 1→2건 정확, 재실행 버튼 부재, 새로고침 상태 복구
- B2B: 경비 제안 검증 실패(분류 미존재 — 서버 검증 정상) → 수정 저장 재검증 해소·v2(승인 무효화 안내) → 승인(미실행) → 실행 확인 → expenses 정확 생성(30,000원·분류·거래처 일치)
- 반응형: 360/390/768/1024/1366/1920px iframe 하네스 실측 가로 스크롤 0(360px 헤더 결함 발견·수정) — 브라우저 viewport 측정, 실제 모바일 기기 아님
- 접근성: 모달 초기 포커스 취소(승인·실행 아님)·Escape·포커스 트랩·복원 확인, 복사 버튼 터치 영역 개선 — WCAG 2.2 AA 부분 검증 수준

## 알려진 제한(5단계-7 과제)
- 품목형 업무(매입 발주·매출 견적) 품목 스키마 추출 불안정 — 간헐적 VALIDATION_ERROR(재현 테스트로 추출 단계 원인 확정)
- 과거형 지출 문장 조회 오분류 사례
- TiDB 실접속·다중 프로세스 동시성 미검증 기존 유지


---

## 5단계-7 최종(2026-12-10)

- backend 결정적 전체 회귀: **404 passed / 9 skipped / 14 deselected / 0 failed**(609초, .venv2)
- skip 9건: TiDB 실접속 필요 기존 항목(변동 없음, OCR 관련 추가 skip 없음)
- 신규 테스트: 의도 보정 22 + 복합·하이브리드·한국어 금액·사업자번호 등 — 전체 수집 포함 확인
- 실제 LLM 회귀(real_llm): **14 passed / 0 failed**(612초) — qwen3:4b 기준선 유지
- 정확도 평가 상세: AI_ASSISTANT_BENCHMARK_REPORT.md(v1·v2·v3 독립 검증, write_extract_eval 45문)


## 의존성 보안(2026-12-10)
- pip 25.0.1 → 26.2 업그레이드: 취약점 6건 해소, pip-audit **No known vulnerabilities found**, pip check 통과
- 테스트 방식 간소화: 변경 기능 대상 테스트 우선, 전체 회귀는 주요 단계 종료 시(2026-12-10 지시)

- 연동 API(test_integration_api.py): **5 passed** — 인증 401·기업 404·격리 403·페이지네이션·정상 0건 vs 미지원 구분(2026-12-10)

## 2026-12-11 최종 확인(사용자 요청 항목별 실측 결과)

### 1. backend 테스트 수 404→403 변경 원인(정확한 계산 일치)
- 기준선(6단계·Tesseract 설치 PC): 404 passed / 9 skipped(TiDB) / 14 deselected
- 최종 회귀(이 PC): 403 passed / 16 skipped / 14 deselected
- 변동 내역: 신규 테스트 +15건(연동 API 10 + 보안 설정 5), OCR 엔진 테스트 16건이 passed→skip(이 PC에 Tesseract 미설치), TiDB 9건은 skip이 아니라 파일 자체 제외(`--ignore`)
- 계산: 404 + 15 - 16 = **403** — 정확히 일치. 테스트 삭제·실패 없음

### 2. skip 9→16 정확한 원인 및 목록
- 구성이 완전히 다름: 기존 9건=TiDB 미접속(`test_tidb_live.py` 전체), 이번 16건=OCR 엔진 테스트(`test_ocr.py`, 사유 `OCR_ENGINE_NOT_INSTALLED`)
- skip 목록(전부 `tests/test_ocr.py`): 라인 89·104·115·125·136·145·154·162(3건)·184·200·211·228·245·256 — 총 16건
- TiDB 9건은 실행에서 제외됐으므로 skip 집계에 없음(미검증 상태는 동일)

### 3. Tesseract 실행 경로 및 OCR 테스트 누락 여부
- 설정 경로: `TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe`(.env), tessdata(kor·eng)는 프로젝트에 존재
- **이 PC에는 해당 실행 파일이 없음** — OCR 엔진 실행 테스트 16건은 이 PC에서 검증 불가(skip). 서비스 단위 테스트는 통과
- OCR 실엔진 검증은 Tesseract 설치 PC에서 수행 필요(이전 4~6단계에서는 설치 환경에서 통과 기록)

### 4. 실제 LLM 테스트 최종 결과
- `real_llm` 마커 14건은 설계상 전체 회귀에서 제외(deselect)하고 별도 실행
- 최종 기록(5단계-7): **real_llm 14 passed / 0 failed** — 이번 세션 재실행하지 않음(별도 실행 원칙·기존 결과 활용)

### 5. frontend vitest·TypeScript 최종 실측(이번 세션 신규 수행)
- vitest: **14개 파일 120 passed / 0 failed**(32.96초)
- TypeScript: `tsc --noEmit` **오류 0건**(exit 0)
- production build 성공(11.49초)

### 6. AI 정확도·성능 개선 실제 수행 여부와 최종 수치
- 실제 수행함(5단계-7): 프롬프트 v3 개선, 후보 점수화, 안전 방향 확인 질문 강화
- 최종 수치: 업무 의도 분류 **87.5%**(목표 90% 미달 — 백로그 관리), 정확한 도구 선택 **66.7%**, 정상 요청 추출 성공 **93.8%**(목표 95% 미달)
- 성능: CPU 환경 rules 응답 수 초, Ollama 단건 수십 초 — 운영 환경 의존으로 기록만 유지
- 잔여 미달은 규칙에 따라 무제한 튜닝하지 않고 백로그로 관리

### 7. 개인사업자·viewer 실제 브라우저 검증(이번 세션 신규 실측 완료)
- **viewer 실측 통과**: `sp47_viewer` 계정 로그인 후 매출 화면에 등록 버튼 미표시 — `canWrite=roleAtLeast(role,'member')` 조건부 렌더링과 일치, 서버 403 차단은 회귀 테스트로 검증됨
- **개인사업자 실측 통과**: owner 계정 로그인 시 `개인사업자` 배지·사업 메뉴(거래처~경비 11개) 정상 렌더링
- 결합 모드는 설계상 워크스페이스 분리 방식: SOLE_PROPRIETOR는 B2B 모듈, 개인 기능은 PERSONAL 워크스페이스로 전환 사용(모듈 레지스트리 명시)

### 8. AI 업무 실행 9종 최종 검증 범위
- `test_assistant_execution.py`로 서버 수준 검증: 승인 없는 실행 차단, 버전/해시/워크스페이스/viewer 위반 차단, 실패 롤백(업무+잔액), 중단 복구, 멱등성, 나머지 어댑터 전종 실행 기록 생성
- 범위: 9종 쓰기 업무 전부 서버 검증+승인 게이트+감사 기록 — 브라우저 종단 간은 스모크 수준

### 9. 데이터셋 available 6→5 변경 이유
- `purchase_orders`에 라인 데이터를 추가하면서 헤더+라인 부분 구조가 돼 정직한 분류상 `partial`로 재분류 — 기능 퇴보가 아니라 지원 범위 표기의 정확화
- 현재: available 5·partial 9·unsupported 18(생성 데이터 없음, 원천 없는 생산/외화/대출은 unsupported 유지)

### 10. 내부 알림 자동 생성·중복 방지·권한 검증(이번 세션 신규 테스트 4건)
- `tests/test_notifications.py` **4 passed**: 기한 경과 할 일 자동 알림 생성, 재조회 시 중복 생성 없음, 타 워크스페이스 사용자 목록 비노출·읽음 처리 404 격리, 완료 할 일 미생성, read-all 후 unread_count 0

### 11. 다중 워커 rate limit·JWT 변경 후 기존 기능 정상 여부
- 변경 이후 전체 회귀 403 passed / 0 failed — 기존 기능 정상 유지 확인
- 실제 HTTP: rate limit [200,200,429,429] 정확 동작, JWT 키 교체 후 재로그인·핵심 화면 정상


## OCR 실엔진 복구(2026-12-11)
- kor.traineddata 프로젝트 로컬 tessdata 설치(승인된 다운로드) — tests/test_ocr.py **21 passed / 0 skipped**
- test_korean_receipt_ocr_e2e 한국어 실엔진 통과 — 이전 미실행 16건 해소


## TiDB 실접속(2026-12-11)
- tests/test_tidb_live.py **9 passed / 0 failed**(최초 실행 — 기존 설계 결함 3건 수정 후): 연결·TLS·제약·JSON/Decimal/한글·트랜잭션·동시성·풀·CRUD
- 추가 실접속 검증 8/8: Decimal 정합성·한글 왕복·롤백 원자성·연동 테이블 3종·FK 격리·rate limit 원자성/UNIQUE
- 마이그레이션 왕복: upgrade 21개 → downgrade base → 재-upgrade 21개 모두 성공(ai_erp_test 한정)
- 서버 TiDB 기동: health/db=connected(mysql), 연동 API 인증·격리 응답 정상


## TiDB 업무 흐름·운영 전환(2026-12-11)
- 실제 API 업무 흐름(ai_erp_test): 매출/부분수금/미수금·초과수금 차단·매입/부분입고/재고·개인 수입지출/잔액 정합성 전부 정확 — Decimal 왕복 무결
- 기업 격리: 타 기업 ws 차단·데이터 비노출 / 연동 토큰 기업별 접근 제어(허용 200·미허용 403·무인증 401)·스냅샷 DB 영속화
- 운영 ai_erp: 마이그레이션 22개 적용(head j9k0l1m2n3o4)·health/db mysql connected 확인 — 운영 데이터 없음


## 운영 전용 계정(2026-12-11)
- 최소권한 계정: TLS 연결·SELECT·DML 왕복 통과, DDL/타 DB/권한관리 거부 확인. health/db(production·mysql) 정상. ERP areas 실데이터 정합(records 키) 확인.

## 2026-12-14 Render 통합 수정 검증
- backend 회귀: 423 passed / 14 deselected
- frontend build: PASS
- production 기동 시뮬레이션 3종(DB 장애 생존·TiDB 연결·sqlite 가드) PASS

## 2026-12-14 운영 통신 오류 수정 검증
- 실측 preflight 400 Disallowed CORS origin → 원인 확정 후 정규화 수정
- backend 31 passed / frontend 120 passed / build PASS

## 2026-12-14 운영 환경 통합 검증 결과(실측)
- 총 40여 항목 실측: 인증/워크스페이스/B2B 금액 정합/격리/B2C 잔액/AI rules/OCR/파일/SPA 전부 PASS
- 부가세 10% 포함 계산 확인(5000→5500), 미수금 3500 정확, 개인 잔액 127000.00 정확
- 미검증: 한국어 OCR(한글 이미지), 파일 미리보기(1회 오류), ERP 연동 인증 정상 경로(토큰 부재), 역할별 멤버 권한(초대 플로우)

## 2026-12-14 Gemini 연동 검증
- 신규 test_gemini_provider 8 passed / assistant 회귀 77 passed / real_llm 영향 없음
- 운영 실제 Gemini 호출은 미검증 — API 키 미발급 상태, 키 입력 후 실측 필요

## 2026-12-14 마스킹 검증
- redact 단위+전송 페이로드 마스킹 포함 gemini 테스트 10 passed

## 2026-12-14 Gemini 실측 검증 결과
- 실제 API 호출 약 75회(무료 티어, 비용 0원) / 조회 20·실행 9 전부 정상 / 승인 게이트·멱등성·미승인 차단 실측 통과
- analyze() 세금계산서 정확 분류·추출 / 한국어 자연어 정확도: 완료된 분류 100%(20/20 시나리오)
- 제약: flash-lite RPM 버스트 제한 — 동시 다수 사용 시 429 가능(안전 오류 반환 확인)

## 2026-12-15 Gemini 구조분리·가명화 검증
- backend 전체 회귀 436 passed / write·execution·gemini focused 31 passed
- 실제 Gemini E2E(가상 데이터): 조회 completed+내부답변 / 쓰기 제안·복원·승인전 미변경·승인후 등록 6/6 PASS
- 외부 페이로드 감사: 실제 거래처명·금액·기업명 0건(전 호출 캡처 검사)

## 2026-12-15 사용성 개선 검증
- backend 전체 회귀 436 passed / frontend 11 passed · build PASS / TiDB 비호환 SQL 0건
- 사용자 실패 질문 2건 회귀: 미수금 답변 내부 식별자 미노출(템플릿 단위 검증) / "테스트상사라는 거래처를 등록해줘" 실제 Gemini 제안 생성·이름 복원·페이로드 무결성 PASS
- S3 백엔드 mock 왕복 검증 PASS(실제 R2 연결은 계정 생성 후)


## 2026-12-15 — 홈페이지·데모 로그인 통합 검증(로컬 실측)

### 신규 기능 검증
- 데모 백엔드 통합: 시드 데이터 정합성(사업 데모 거래처 3·매출 2·재고 2, 개인 데모 계좌 2), 타 데모 워크스페이스 접근 404(격리), IP 레이트 제한 429, 데모 초대 생성 차단 403, 잘못된 유형 422 — 전부 PASS
- 데모 세션은 `is_demo=true`로 응답 표시, 제한은 서버 강제 — 우회 경로 없음 확인

### 회귀
- 백엔드 주요 회귀(test_files·test_auth·test_workspaces·test_assistant·test_migrations): **76 passed** — 기존 기능 영향 없음
- test_migrations 3 passed — sqlite 마이그레이션 회귀 무결(경고의 UnicodeDecodeError는 cp949 콘솔 인코딩 문제로 테스트 결과와 무관)
- 프론트엔드 테스트: **120 passed / 14 files**( 라우팅 변경으로 미인증 리다이렉트 기대값 `/login`→`/` 테스트 갱신 — 설계 변경 반영이며 제품 결함 아님)
- production build: 성공 — vite 1.27초, GuidePage·DemoButtons 지연 청크 분리 정상
- TypeScript 컴파일: 통과(빌드 과정에서 getMe 인수·가이드 컴포넌트 className 타입 오류 2건 발견·수정 — 작성 단계 미검출분, 배포 전 발견되어 정정)

### 미검증
- 운영 배포 후 데모 엔드포인트·홈페이지 라우팅 실측 — Git push·배포 승인 후 검증 필요
- 데모 환경의 Gemini 실제 호출 표시 구분은 로컬 규칙 기반 확인 — 운영 확인 필요
- 데모 전용 테스트(test_demo.py) **11 passed**: 시드 3종/격리/만료 401/refresh 차단/워크스페이스 생성 403/파일 상한 429/레이트 429/환경 수 상한 503/정리 격리 — 작성 과정에서 정리 로직 FK 실결함 1건·refresh 미차단 1건·워크스페이스 생성 미차단 1건을 발견·수정 후 통과
- 전체 백엔드 회귀: **436 passed / 9 skipped / 14 deselected / 0 failed**(11분 05초) — 신규 데모 마이그레이션(demo_c3d4e5f6a7b8) 포함 스키마 회귀 무결. skip은 조건부(LLM 실환경 등), deselect는 real_llm 표시 분리


## 2026-12-15 운영 배포 완료 및 실측 검증 (커밋 de780b2)

- 백엔드 전체 회귀 **447 passed / 9 skipped / 0 failed**(데모 전용 11건 포함), 프론트엔드 120 passed, production build PASS 후 develop·main 동시 push(de780b2) — Render 자동 배포
- 운영 DB 마이그레이션: ai_erp_test 적용·롤백·재적용 PASS 후 ai_erp에 demo_c3d4e5f6a7b8 적용 — 기존 users 25 전부 is_demo=0 유지(오분류 없음), 기존 데이터 무변경
- 운영 실측 **14/14 PASS**: 비로그인 홈페이지/가이드/로그인 200, 데모 로그인 3종 201, is_demo 응답 표시, 멤버십 단일 격리, 시드 거래처 3건, 초대 차단 403, 워크스페이스 생성 차단 403, AI 질문 접수 201, 타 데모 워크스페이스 404, health/db 정상
- 잔여 한계: 만료 데모 정리는 신규 데모 생성 시점에 실행(주기적 스케줄러 없음) — 만료 데모는 인증이 즉시 차단되므로 보안 영향 없으며 저장소 잔여만 후속 정리. 데모 기능 사용이 있는 한 자연 정리됨
- 운영에 생성된 검증용 데모 3건은 24시간 후 자연 만료 — 인증 차단 후 다음 데모 생성 시 자동 정리

## 2026-12-15 — 연동 API 운영 결함 수정 및 최종 검증

- 결함 수정 회귀: test_integration_build_rows.py 2건(입고 JSON 문자열 수량 재현) 추가, 백엔드 전체 **449 passed / 0 failed**
- 운영 실측(92abd82 배포 후): snapshots/latest 200·areas 200·정합성(미수금 84,502,000원 ERP 일치)·변경 즉시 반영·만료/폐기 401·미허용 기업 404·감사 로그 — 전부 PASS
- capabilities 32영역: available 5(products/customers/suppliers/inventory_movements/receivables)·partial 9·unsupported 18 — 문서와 일치

## 2026-12-17 — 연동 API 데이터 완성도 보완 검증 (미배포)

- 회귀 테스트: tests/test_integration_build_rows.py **6 passed** — 신규 2건(출고 라인 remaining=0·delivered=ordered·납품 행 생성 / 미출고 remaining=ordered·납품 행 없음) 포함
- 백엔드 전체 회귀: **453 passed / 9 skipped / 0 failed** (SQLite, 12분 14초)
- TiDB 테스트 DB(ai_erp_test): 최소 픽스처로 build_rows 직접 실행 — 출고 remaining=0·미출고 remaining=50·deliveries 라인 전개(delivered_qty=100)·unit=EA 확인, 검증 후 픽스처 정리 완료
- 운영 TiDB 읽기 전용 실측(ws 180005): orders 19건 필수 필드 누락 0·출고 라인 19건 remaining=0 검증 True·deliveries 19건 라인 레벨·inventory 7건·receipts received 30건 결측 0
- capabilities 실제 응답 재캡처(로컬 dev.db, ws 28): available 10·partial 4·unsupported 18 — docs/ERP_API_ACTUAL_RESPONSE.json 갱신
- 미검증: 운영 배포 후 실측(배포는 별도 승인), 프론트엔드 변경 없음(연동 API는 백엔드 전용)

## 2026-12-17 — 운영 배포 후 최종 실측 (커밋 6f9f164)

- Render 자동 배포 완료 후 운영 실측: capabilities **available 10·partial 4·unsupported 18** 확인
- snapshots/latest 200·areas 4개 영역 200 — orders 19건 필수 누락 0·supply+tax=total 19/19, order_lines 출고 19건 remaining=0, deliveries 19건 라인 레벨, inventory 7건 필수 7필드 충족, receipts 30건, receivables 미수금 84,832,000원 일치
- 기존 기능: health 200·health/db connected·auth 라우트 정상
