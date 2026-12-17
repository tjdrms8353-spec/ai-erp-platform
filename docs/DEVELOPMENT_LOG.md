# DEVELOPMENT_LOG

## 2026-12-09 — 5단계-6 체크포인트 2 이후 최종 검증 진행(작성 중)

### 백엔드 테스트 수치 감소 원인 확정
- 원인: `backend/.env`의 `TESSERACT_CMD`가 이전 PC 경로(`C:/Users/tjdrm/...`)를 참조 → 이 PC에서 OCR 엔진 미인식 → test_ocr.py 14건이 `OCR 엔진 미준비`로 skip
- 기준선 366 passed/9 skipped(TiDB) ↔ 이 PC 350 passed/25 skipped(9 TiDB + 14 OCR + 잔여 확인 중)
- 조치: `TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe`로 수정(이 PC 실제 설치 경로 — `.env` 주석상 PC별 재설정 항목). ocr_available()=True 확인
- MULTI_PC_SETUP_GUIDE에 Tesseract PC별 설정 절차 추가(기존 Java 언급은 부정확했음)
- 전체 재실행으로 최종 수치 확정 예정

### 환경 결함 발견·복구
- Ollama 프로세스 hang — 모델은 로드됐으나 추론 CPU 0에 수렴, 신규 추론 무응답. `ollama serve` 재시작으로 복구. 이전 세션의 느린 응답 일부도 이 상태와 관련 있을 가능성

### 반응형 실측(iframe 정밀 viewport 하네스 — dev 전용 responsive-test.html)
- 1920/1366/1024/768/390: 가로 스크롤 0 확인
- 360×800: 12px 가로 넘침 발견 → 원인 특정(헤더 워크스페이스 선택 버튼이 축소되지 않음) → AppLayout에 min-w-0·truncate·sm 조건부 표시 적용 → 수정 후 **6개 해상도 모두 overflowX 0**
- 대화 목록: 1366 이상 인라인, 1024 이하 모바일 토글 버튼 — 정상 분기 확인
- 모달 구조 `w-full max-w-lg + 외부 p-4` — 좁은 화면 잘림 없음(CSS 검증)

### 접근성 실측
- 모달 초기 포커스가 "취소"(안전한 요소) — 승인·실행 버튼 자동 포커스 없음 확인
- Escape 닫기 동작 확인. 포커스 트랩·복원 로직은 ui.tsx에 기존 구현
- 복사 버튼 터치 영역 18x15px(WCAG 2.2 최소 24px 미달) 발견 → 패딩 확대 수정
- 메시지 목록 aria-live="polite" 적용됨

### B2C 실브라우저 쓰기 흐름 E2E(개인 ws 122)
- "생활비 계좌에서 식비 8,000원 지출 등록해줘" — 모호한 계좌 참조
- 후보 칩 3개 표시(E2E 통장·생활비 통장·생활비 카드) — 서버 후보만, 자동 선택 없음
- **세 번째 후보(생활비 카드 id 54) 직접 선택 → account_id=54만 반영·버전 v1→v2 서버 재검증** 확인
- 명시적 승인 모달 → 승인 후 잔액 0·거래 1건 불변(승인≠실행)
- 별도 실행 확인 모달(영향·버전 명시) → 실행 후 카드 잔액 -8000(부채 증가)·거래 1→2건·합계 23,000원 정확 반영
- 실행 완료 카드에 재실행 버튼 없음, 새로고침 후 실행 완료 상태 복구 확인
- 발견: "생활비로 식비 8,000원 썼어"(과거형)가 조회 의도로 오분류 — 5단계-7 정확도 과제로 기록
## 2026-12-09 — 5단계-6 체크포인트 2(재개 세션 마무리)

### 완료된 작업(이 세션에서 검증까지 마친 항목)

**조회 결과 시각화 — 구현 + 실브라우저 E2E 검증 완료**
- charts.tsx(의존성 없는 SVG), ToolResultView.tsx, 대화별 tool-runs 필터(백엔드+프론트엔드)
- 실측: "계좌 잔액 알려줘" → b2c_account_overview → 자산 합계 85,000원(기초 100,000 - 실행된 지출 15,000 반영 정확), 계좌 표, 집계 기준, 조회 기간, 출처 링크, 원본 JSON 접이식 모두 실제 서버 데이터로 표시
- LLM 답변도 서버 검증 요약으로 안내("AI 설명 대신 서버가 검증한 결과 요약으로 안내합니다")

**후보 선택 UI** — 서버 candidates 칩 선택, 임의 첫 선택 없음, 선택 필드만 반영·재검증

**제안 카드 개선** — 다중 품목 실제 표(상품·수량·단가)

**대화 관리** — 대화 검색, 모바일 목록 토글(xl 미만), 메시지 복사, 최신 메시지 이동, 스마트 스크롤, aria-live. 실브라우저에서 검색 입력·모바일 버튼·복사 버튼·stale 카드 확인

**성능** — 라우트 코드 분할: 582kB 단일 청크 → index 330kB(gzip 100kB) + 페이지별 지연 청크. 경고 해소

**발견·수정한 결함**
1. tool-runs 갱신 누락 — 답변 완료 후 시각화 미표시. 조건 부 폴링(처리 중만 3초)으로 수정 후 실측 확인
2. status_summary 키 불일치 — 매출 현황 상태 집계 미표시 수정
3. 빌드 타입 오류 2건(후보 타입, 훅 선언 순서)

**검증 수치**
- frontend vitest 14 files / 118 passed / 0 failed
- TypeScript 0, oxlint 오류 0(대상 파일), production build 성공
- npm audit --omit=dev 0건, pip check 통과, pip-audit은 pip 자체 취약점만(프로젝트 의존성 아님)
- 백엔드 회귀 pytest -m "not real_llm": **350 passed / 25 skipped / 14 deselected / 0 failed**(758초). 기준선 366/9와의 차이는 skip 16건 증가 — CPU 경합 중 Ollama 의존 테스트가 환경 미충족으로 skip된 것으로, test_analysis.py 단독 재실행 시 22 passed/0 skip 확인. 실패 0건이며 정확한 1:1 비교용 clean 재실행은 잔여 항목
- frontend vitest 최종: **14 files / 120 passed / 0 failed**(기준선 112 + 시각화 6 + 제안 카드 2)

### 남은 작업(다음 세션 또는 5단계-7 전에 완료 필요)

1. **6해상도 반응형 실측** — 구현 패턴(모바일 목록 토글, 표 overflow-x-auto, 반응형 그리드)은 적용됐으나 해상도별 실측 캡처 미완료. 현재 브라우저는 viewport 크기 제어 불가(215px에서 페이지 가로 스크롤 157px 발생 확인 — 단 목표 최소 360px 미만 환경)
2. **B2B 쓰기 흐름 브라우저 재검증** — 상품 등록·경비·매입 발주·매출 견적(거래처 등록은 5단계-5 검증 재사용). UI 변경분(후보 칩·품목 표) 포함 재확인 필요
3. **B2C 쓰기 흐름 브라우저 재검증** — 수입·카드 지출·일정·할 일(은행 지출은 실행 완료 상태 카드로 부분 확인)
4. **후보 선택 UI 실브라우저 검증** — 복수 후보가 실제 발생하는 시나리오에서 칩 선택→재검증 흐름
5. **SOLE_PROPRIETOR·viewer 권한 회귀 실측**
6. **접근성 심화** — 키보드 Tab 순서·포커스 트랩 실측, 색상 대비 점검
7. **real_llm 테스트** — CPU 경합 방지를 위해 회귀와 동시 실행하지 않음(단독 실행 필요)
8. **실행 이력 UI** — 제안 카드의 실행 이력 표시는 기존 구현(5단계-5) 유지, 별도 이력 목록 화면은 미구현
9. 문서 잔여 — SCREEN_DESIGN·ARCHITECTURE 등의 5단계-6 반영, 진행일지 최종 수치

### 환경 정보(재개용)
- backend: `.venv2`(현재 PC 전용), `./.venv2/Scripts/python -m uvicorn app.main:app --port 8000`
- frontend: `npm run dev`(5173)
- 테스트 계정: e2e-owner@test.com — 개인 ws 122, 기업 ws 123
- 주의: pytest 회귀와 LLM 추론 동시 실행 시 CPU 경합으로 추론이 매우 느려짐
## 2026-12-09 — 5단계-6 체크포인트 1 이후 진행(재개 세션)

### 환경 복구(멀티 PC)
- 이전 PC 경로를 참조해 깨진 `backend/.venv` 삭제, 현재 PC 전용 `.venv2` 재사용·보완(requirements.txt 고정 버전 유지)
- `pip check` 통과, `/api/v1/health` 200 확인. `docs/MULTI_PC_SETUP_GUIDE.md` 작성 — PC별 독립 가상환경 관리 방식 기록

### 조회 결과 시각화(신규)
- `frontend/src/components/charts.tsx` — 의존성 없는 SVG 차트(막대·라인). 신규 라이브러리 설치 없음
- `frontend/src/components/ToolResultView.tsx` — 도구별 지표 카드·차트·표·출처 링크·결과 없음/건수 제한 안내·원본 JSON 접이식(개발용)
- 백엔드 `GET /assistant/tool-runs`에 `conversation_id` 필터 추가 — 대화별 조회 결과만 로드
- 채팅 버블에 메시지별 도구 실행 시각화 연동. 서버 envelope(result_json)만 사용, LLM 임의 수치 미표시
- 신규 테스트 `ToolResultView.test.tsx` 6건 — 실제 응답 구조 기반 fixture

### 후보 선택 UI(신규)
- 서버 confirmations의 candidates를 클릭 가능한 칩으로 표시 — 선택 시 해당 id 필드만 editProposal로 반영·서버 재검증
- 첫 번째 후보 임의 선택 없음. biz_no/sku 부가 정보 표시. 승인된 제안 수정 시 기존 승인 무효화 정책 유지

### 제안 카드 개선
- 다중 품목 건수 표시 → 실제 품목 표(상품·수량·단가, 미입력 항목 경고 표시)

### 대화 관리·접근성·반응형
- 대화 제목 검색 입력, 검색 결과 없음 안내
- 모바일(xl 미만) 대화 목록 접기/펼치기 버튼
- 메시지 복사 버튼(클립보드), 최신 메시지 이동 버튼
- 스마트 스크롤 — 사용자가 이전 내용을 읽는 중(하단 80px 이상 이탈)이면 강제 스크롤하지 않음
- 메시지 목록 aria-live="polite" 적용

### 번들 성능 최적화
- 원인: 모든 페이지가 정적 import로 단일 582kB 청크에 번들
- 조치: AuthPage·HomePage 외 모든 업무 페이지를 React.lazy 라우트 단위 코드 분할, Suspense fallback 추가
- 결과: index 330kB(gzip 100kB) + 페이지별 2~59kB 지연 청크. chunk-size 582kB 경고 해소(500kB 미만)
- AiAssistantPage 56kB·AiDocumentsPage 59kB는 해당 경로 진입 시에만 로드

### 검증 상태(이 섹션 작성 시점)
- frontend vitest 14 files / 118 passed / 0 failed(기준선 13/112에서 시각화 6건 추가)
- TypeScript 0건, 대상 파일 oxlint 오류 0건(ui.tsx 기존 fast-refresh 경고만 잔존)
- production build 성공
- 백엔드 회귀(pytest -m "not real_llm") 진행 중
- 브라우저 실측: 대화 검색 입력·모바일 목록 버튼·답변 복사 버튼·stale 제안 카드 읽기 전용 처리·실행 완료 상태 카드 표시 확인
## 2026-11-24 — 1단계: 요구사항 분석 및 전체 설계

### 작업 내용
- 프로젝트 요구사항 분석 및 MVP 범위 정의
- 전체 아키텍처 설계(멀티테넌트, AI 안전 구조, 문서 파이프라인)
- 데이터베이스 ERD 초안 작성
- API 설계 초안 작성
- 화면 목록, 폴더 구조, 2인 역할 분담, 6~8주 로드맵 작성
- 실현 가능성 검토 및 일정 리스크 대응 방안 정리

### 작업 이유
- 지시서의 1단계 산출물 요구에 따라 구현 전 설계 문서화를 수행
- 2인 동시 개발을 위해 API 계약과 역할 분담을 문서로 먼저 확정

### 사용 기술/방법
- 문서 작성만 수행(코드 구현 없음)
- 멀티테넌트는 `workspace_id` 기반 격리 + 개인 워크스페이스 자동 생성을 통해 B2B/B2C 로직 통일
- AI 쓰기 작업은 `pending_actions` 승인 플로우로 제한하는 안전 설계 채택

### 문서 목록
- `PROJECT_OVERVIEW.md` — 프로젝트 개요/목표/기술 스택
- `REQUIREMENTS.md` — 기능·비기능 요구사항, MVP 범위
- `ARCHITECTURE.md` — 시스템 구조, AI 안전 설계, 파이프라인
- `DATABASE_ERD.md` — ERD 초안(계정/AI/ERP/B2C/공통 영역)
- `API_SPEC.md` — REST API 초안
- `SCREEN_DESIGN.md` — 주요 화면 목록
- `DEVELOPMENT_ROADMAP.md` — 주차별 계획 + 실현 가능성 검토
- `TASK_ASSIGNMENT.md` — 2인 역할 분담 및 충돌 방지 규칙
- `DEVELOPMENT_LOG.md` — 본 문서
- `TEST_REPORT.md` — (7단계에서 작성 예정)

### 테스트 결과
- 문서 산출물이므로 코드 테스트 없음. 사용자 문서 리뷰 대기.

### 문제점 및 확인 필요 사항
- LLM 공급자 및 API 예산 상한 미정
- TiDB 개발 환경(자체 서버/클라우드) 및 개발용 DB 대체 여부
- 개인사업자를 기업 워크스페이스 하위 유형으로 볼지 별도 유형으로 둘지
- 배포 타깃 및 도메인 미정

### 다음 작업
- 사용자 피드백 반영 후 2단계 착수 승인 대기
- 승인 시: 리포지토리 초기화, Docker Compose, Alembic 초기 마이그레이션, 인증/워크스페이스 API

---

## 2026-11-24 — 1단계-2: 설계 교차 검증 및 개발 준비

### 작업 내용
- 작업 경로·문서 존재·Git 상태 검증
- 설계 문서 10개 교차 검증(요구사항↔기능↔ERD↔API↔화면↔로드맵↔역할)
- 기술 스택 검토, 폴더 구조 설계, 업무 프로세스·보안·무결성 검토
- 8주 일정 실현 가능성 평가, 2단계 세부 작업 계획 수립
- 산출물: `DESIGN_REVIEW_REPORT.md` 작성

### 작업 이유
- 구현 전 설계 문서 간 불일치·누락·리스크를 조기에 발견하여 수정 기반 마련
- 2인 동시 개발을 위한 계약(API 스펙)과 역할 분담의 실효성 확인

### 사용 기술/방법
- 문서 정적 분석(교차 참조 검증), 파일 읽기/검색 도구
- 코드 구현 없음

### 생성/수정 파일
- 생성: `docs/DESIGN_REVIEW_REPORT.md`

### 테스트 결과
- 문서 검토 작업으로 코드 테스트 없음. 교차 검증 결과 문제점 8건(높음 2, 중간 4, 낮음 2) 식별.

### 문제점 및 해결 방법
- 식별된 문제: 미수금 부재, 역할 체계 불일치, 누락 API 다수, 음수 재고 정책 미명시, 로드맵 주차 불일치(실제 ~9주) 등
- 해결: 1단계-3에서 설계 문서 수정으로 대응(본 로그 하단 참조)

### 미해결 사항
- LLM 공급자/예산, TiDB 환경, 배포 도메인, 이메일 발송 방식 등 일부 미확정(1단계-3에서 상당수 해소)

### 다음 작업
- 1단계-3 설계 수정 및 최종 검증 → 사용자 승인 후 2단계 착수

---

## 2026-11-24 — 1단계-3: 설계 수정 및 최종 검증

### 작업 내용
- 사용자 확정 개발 방향 반영(8주 목표/필요시 연장, Tesseract 우선, TiDB 목표/MySQL8 로컬, Render 우선, KRW, 역할 4종 통일, 미수금·부분입금 지원, 개인사업자=기업ERP+별도 개인WS, 로컬 파일 저장, Redis 후순위, LLM 교체 가능 인터페이스+유료 승인 필수)
- DESIGN_REVIEW_REPORT 기반 설계 문서 10개 수정
- 개발 일정 8주 재산정(핵심/부가 구분, 의존성·예상시간 명시)
- 수정 후 10개 항목 재검증

### 작업 목적과 이유
- 교차 검증에서 발견된 불일치·누락을 설계에 반영하여 구현 단계의 재작업·충돌·보안 사고를 예방
- 8주 목표와 실제 작업량의 괴리 해소를 위한 현실적 일정 수립

### 수정 방식 및 사용 기술
- 설계 문서 Markdown 수정(코드 구현 없음)
- ERD에 sales_payments/purchase_receipts/notifications 추가, field_mapping/target_registry 개념 도입, 상태 전이·멱등키·CHECK 제약 명시
- API_SPEC에 누락 엔드포인트 보완(파일 다운로드/미리보기, 문서 이력, document-types, 재고 조정, 비밀번호 변경/재설정, 로그아웃, 알림)

### 생성 및 수정 파일
- 수정: `PROJECT_OVERVIEW.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_ERD.md`, `API_SPEC.md`, `SCREEN_DESIGN.md`, `DEVELOPMENT_ROADMAP.md`, `TASK_ASSIGNMENT.md`, `TEST_REPORT.md`, `DEVELOPMENT_LOG.md`

### 테스트 방법과 결과
- 문서 수정 후 10개 항목(요구사항/아키텍처/ERD/API/화면/폴더구조/로드맵/역할분담/보안정책/테스트계획) 교차 재검증 수행
- 결과: 주요 불일치 해소 확인. 잔여 미확정 사항은 14항 참조(LLM 예산 상한, TiDB 환경, 이메일 발송 방식, 배포 도메인)

### 발생한 문제와 해결 방법
- 로드맵 합산 주차가 8주 초과 → 8주 재산정 + 부가 기능 축소 우선순위 명시로 대응
- 역할 체계 불일치 → owner/admin/member/viewer 4종 통일
- 문서 승인→등록 매핑 부재 → document_types.field_mapping + target_registry(허용 서비스 화이트리스트) 도입, AI 임의 SQL/테이블 지정 불가 명시

### 미해결 사항
- LLM 월 예산 상한, TiDB 사용 환경(자체/클라우드), 배포 도메인, 실제 이메일 발송 서비스 여부, OCR 최종 엔진(Tesseract 정확도 실측 후 PaddleOCR 비교 필요)
- TiDB CHECK 제약 지원 여부는 2단계에서 검증 필요

### 다음 작업
- 사용자 승인 후 2단계-1 프로젝트 폴더 구조 및 개발 환경 초기화 착수

---

## 2026-11-24 — 2단계-1: 프로젝트 폴더 구조 및 개발 환경 초기화

### 작업 내용
- 작업 경로·설계 문서 존재 확인 후 확정 구조대로 frontend/backend/scripts/docs 생성
- 백엔드: FastAPI 골격(main.py, api/v1/health, core config/exceptions/logging, db base/session), .env.example, requirements.txt, pytest.ini, tests/
- 프론트엔드: Vite+React+TS 스캐폴드, Tailwind v4, Zustand, TanStack Query, React Router 설치, @/ 경로 별칭, API 클라이언트/오류 타입/헬스체크 화면
- 루트: .gitignore, .env.example, README.md
- 실제 실행 및 검증(헬스체크, Swagger, CORS, 빌드, pytest)

### 작업 목적과 이유
- 8주 개발의 기반이 되는 실행 가능한 개발 환경 구축
- 프론트엔드·백엔드 독립 실행 + 실제 API 통신 확인으로 이후 단계의 연동 리스크 제거

### 설치 기술과 실제 버전
- 백엔드: fastapi 0.165.0, uvicorn[standard] 0.54.0, SQLAlchemy 2.1.9, alembic 1.20.1, pydantic 2.14.4, pydantic-settings 2.16.3, pytest 9.2.0, httpx 0.28.1, python-dotenv 1.2.4 (Python 3.12.10, 전용 .venv)
- 프론트엔드: react 19.3.1, react-dom 19.3.1, vite 8.3.8, typescript 7.0.2, tailwindcss 4.3.5 + @tailwindcss/vite 4.3.5, zustand 5.1.0, @tanstack/react-query 5.108.4, react-router-dom 7.18.6, @vitejs/plugin-react 6.3.0 (Node 22.22.0, npm 10.9.4)

### 사용 이유
- 문서 확정 스택 준수. Tailwind는 v4 권장(Vite 플러그인 방식)으로 @tailwindcss/vite 사용. React Query는 서버 상태 관리 표준으로 채택.

### 구현 방법
- 백엔드: pydantic-settings로 환경변수 관리, CORS 미들웨어, 통일 오류 형식({detail, code}), uvicorn 실행
- 프론트엔드: apiFetch 공통 클라이언트(환경변수 base URL, ApiError 변환), QueryClientProvider+Router, 헬스체크 화면(10초 폴링)

### 실행 방법
- 백엔드: `cd backend && .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`
- 프론트엔드: `cd frontend && npm run dev` (5173)

### 발생한 오류와 해결
- `erasableSyntaxOnly`로 ApiError 생성자 파라미터 프로퍼티 문법 오류 → 명시적 필드 선언으로 수정 후 빌드 성공
- tsconfig에 JSON 주석으로 python json 파싱 실패 → edit 도구로 paths 추가

### 테스트 결과
- pytest 3/3 통과(health, openapi, 404)
- tsc -b + vite build 성공
- uvicorn 기동, /api/v1/health 200, /docs·/openapi.json 200, CORS allow-origin 확인, 프론트 5173 정상

### 미해결 문제
- Docker 미설치(선택 사항, 필수 아님)
- pytest 경고: starlette TestClient의 httpx deprecation(기능 영향 없음, 향후 httpx2 검토)
- DB 연결·인증·업무 기능은 미구현(2단계-2 이후)

### 다음 작업
- 2단계-2: 데이터베이스 연결 및 마이그레이션(Alembic, core 모델)

---

## 2026-11-25 — 2단계-2: 데이터베이스 연결 및 마이그레이션

### 작업 내용
- DB 환경 확인: MySQL/TiDB/Docker 미설치 → 로컬 개발·테스트는 SQLite 사용, TiDB 검증은 접속 정보 확보 후 수행(미검증)
- pymysql 1.1.x 설치(MySQL/TiDB 호환 드라이버, 사전 준비)
- DB 계층 구현: 엔진 생성(풀/pre-ping/recycle), get_db 의존성(예외 시 rollback), SQLite FK 강제(PRAGMA)
- 공통 모델 6종 구현: users, workspaces, memberships, invitations, module_settings, audit_logs (ERD 기준, 역할 4종·워크스페이스 유형 3종)
- Alembic 초기 설정 + 최초 마이그레이션 생성·검토·적용·롤백·재적용
- DB 헬스체크 API 추가(/health/db, 민감정보 미포함) + 프론트엔드 상태 표시 분리
- 테스트 17개 신규 작성(모델/제약/세션/마이그레이션/헬스체크)

### 작업 목적과 이유
- 인증·워크스페이스 기능의 데이터 기반 마련
- TiDB 목표 환경 전환을 대비한 이식성 있는 모델/마이그레이션 구조 확보

### 구현 방식 및 기술
- SQLAlchemy 2.x sync 세션, pydantic-settings 환경변수, Alembic autogenerate + 수동 검토
- Alembic 버전 파일은 `versions/`에 `core_` prefix로 관리(영역별 하위 디렉터리 대신 prefix 채택 — Alembic 스캔 구조상 flat이 안정적)
- 역할/유형은 String 컬럼 + Enum 클래스(앱 레벨 검증), UNIQUE(workspace_id,user_id) 등 제약 DB 레벨 강제

### 생성 및 수정 파일
- 생성: app/db/session.py(재작성), app/db/models/core/{mixins,user,workspace,invitation,audit_log}.py, alembic.ini, alembic/env.py, alembic/script.py.mako, alembic/versions/core_402a8115d906_initial_tables.py, tests/{conftest,test_db,test_migrations,test_health_db}.py
- 수정: app/api/v1/health.py(/health/db 추가), backend/.env.example, requirements.txt(pymysql), frontend/src/api/health.ts, frontend/src/pages/HealthCheckPage.tsx

### 데이터베이스 연결 방법
- 개발 기본: `DATABASE_URL=sqlite:///./dev.db` (backend/ 기준)
- TiDB/MySQL 목표: `mysql+pymysql://USER:PASS@HOST:4000/DB?ssl_ca=...` (TLS 권장, 미검증)

### 마이그레이션 실행 방법
- `cd backend && .venv\Scripts\python.exe -m alembic upgrade head` / `downgrade base`
- 생성: `alembic revision --autogenerate -m "..."` 후 반드시 내용 검토

### 테스트 결과
- pytest 20/20 통과 (기존 3 + 신규 17)
- alembic upgrade/downgrade/re-upgrade 성공, 테이블 6종+alembic_version 생성 확인
- /health → 앱 상태, /health/db → db:connected 확인
- 프론트엔드 빌드 성공, 5173 정상

### 발생한 오류와 해결
- alembic.ini 한글 주석 → cp949 디코딩 오류: 영문 주석으로 교체
- autogenerate 빈 마이그레이션: env.py가 app.db.models(패키지)만 임포트해 core 모델 미등록 → app.db.models.core 명시 임포트 + core/__init__ 임포트 경로 수정
- SQLite FK 미강제: PRAGMA foreign_keys=ON을 엔진 connect 이벤트로 적용(앱+테스트)
- test_membership_roles 논리 오류(UNIQUE 충돌): 역할별 별도 사용자로 수정

### TiDB 호환성 검증 결과
- **미검증** — TiDB 접속 정보 없음. 검증 필요 항목: FK/UNIQUE/CHECK 강제, JSON 타입, DateTime(timezone), 트랜잭션 동시성. SQLite에서 확인된 제약(FK/UNIQUE)은 TiDB에서도 기대되나 CHECK 제약은 미사용(향후 inventory 도입 시 검증 필요).

### 미해결 사항
- TiDB/MySQL 실접속 정보 필요(사용자 안내 예정)
- JWT/인증 세션 모델은 2단계-3에서 결정(JWT stateless 우선, 필요 시 토큰 테이블 추가)
- cross-workspace 참조는 FK로 완전 방지 불가 → 서비스 계층 검증 필요(테스트로 부분 확인)

### 다음 작업
- 2단계-3: 회원가입 및 로그인(JWT, 비밀번호 해시)

---

## 2026-11-26 — 2단계-2B: TiDB 연결 환경 구축 및 검증

### 작업 내용
- 기존 상태 재검증(서버·테스트·모델·마이그레이션 모두 정상)
- TiDB 연결 환경 구현: DB_HOST 등 구조화 환경변수, URL 자동 생성(비밀번호 특수문자 URL 인코딩), TLS CA 검증 지원, connect_timeout, mysql용 pool_recycle=300(TiDB 30분 유휴 종료 대응)
- /health/db에 db_kind(sqlite|mysql) 표기 추가 + 프론트엔드 표시 분리
- backend/.env.example에 TiDB 설정 블록 추가(비밀번호 없는 예시만)
- 사용자용 TIDB_SETUP.md 안내 문서 작성

### 작업 목적과 이유
- SQLite 개발 환경 유지하면서 접속 정보만 입력하면 TiDB로 전환 가능한 구조 확보
- 유휴 커넥션·TLS·특수문자 등 TiDB 특성을 사전 반영해 실접속 시 오류 예방

### 구현 방식 및 기술
- Settings.effective_database_url: db_host 존재 시 mysql+pymysql URL 생성(quote_plus 인코딩)
- _connect_args: mysql일 때 connect_timeout + ssl{ca} (pymysql), sqlite일 때 check_same_thread
- TiDB Cloud 공식 문서: 무료 Starter 5개/5GiB/50M RU, TLS 필수, 30분 idle 종료 확인

### 생성 및 수정 파일
- 생성: docs/TIDB_SETUP.md, tests/test_db_config.py
- 수정: app/core/config.py, app/db/session.py, app/api/v1/health.py, backend/.env.example, frontend/src/api/health.ts, frontend/src/pages/HealthCheckPage.tsx

### 테스트 결과
- pytest 27/27 통과(기존 20 + 신규 7: URL 생성/특수문자/TLS args/db_kind/민감정보 미포함)
- 백엔드 재시작 후 /health/db → db:connected, db_kind:sqlite 확인
- 프론트엔드 빌드 성공

### TiDB 호환성 검증 결과
- **미검증** — 접속 정보 미제공. 검증 항목은 TIDB_SETUP.md에 정리
- 준비 상태: URL/TLS/풀/타임아웃/마이그레이션 구조 모두 준비 완료

### 발생한 문제와 해결
- 없음 (설계상 주의점은 PRAGMA 등 SQLite 전용 코드가 mysql 전환 시 자동 분기되도록 구성)

### 미해결 사항
- TiDB Cloud 접속 정보(호스트/사용자/비밀번호/CA 인증서) — 사용자가 TIDB_SETUP.md 절차로 .env에 입력 필요
- .env 파일 보안: .gitignore 포함 확인 완료, 실제 값은 비커밋 유지

### 다음 작업
- TiDB 접속 정보 입력 시: 빈 ai_erp_platform DB 확인 후 alembic upgrade head + 호환성 검증
- 또는 2단계-3 회원가입/로그인(SQLite로도 진행 가능)

## 2단계-3 회원가입 및 로그인 (2026-11-27)

### 작업 내용 및 목적
- JWT 기반 회원가입/로그인/토큰 갱신/로그아웃/내 정보/비밀번호 변경 구현
- 회원가입 시 계정 유형(PERSONAL/SOLE_PROPRIETOR/기업)에 따라 기본 워크스페이스 + owner 멤버십 자동 생성

### 구현 방식 및 기술
- 비밀번호: bcrypt 5.0.0 해싱(72바이트 제한 적용), email-validator 2.4.0
- 토큰: PyJWT 2.15.1 HS256, claims = sub/type(access·refresh)/tv
- 토큰 무효화: users.token_version 증가 방식(로그아웃·비밀번호 변경 시 발급 토큰 전부 폐기)
- 마이그레이션: 5ad1f5c69d5c (users.token_version 추가, server_default=0)
- 인증 의존성: app/api/deps.py get_current_user (Bearer → decode → tv 검증 → 활성 상태 확인)

### 생성 및 수정 파일
- 생성: app/core/security.py, app/schemas/auth.py, app/services/core/auth.py, app/api/deps.py, app/api/v1/auth.py, frontend/src/api/auth.ts, frontend/src/stores/useAuthStore.ts, frontend/src/pages/AuthPage.tsx, tests/test_auth.py, alembic/versions/5ad1f5c69d5c_*.py
- 수정: app/core/config.py(refresh_token_expire_days), app/db/models/core/user.py(token_version), app/api/v1/router.py, frontend/src/App.tsx, backend/.env.example, requirements.txt(bcrypt/pyjwt/email-validator)

### API 엔드포인트
- POST /api/v1/auth/register (201, 워크스페이스 자동 생성)
- POST /api/v1/auth/login (access+refresh 토큰)
- POST /api/v1/auth/refresh, POST /api/v1/auth/logout (204, 토큰 전부 폐기)
- GET /api/v1/auth/me, POST /api/v1/auth/password (204)

### 테스트 결과
- pytest 42/42 통과 (기존 27 + 신규 15)
- E2E: 회원가입 201 → 로그인 토큰 발급 → me 200 → 로그아웃 204 → 폐기 토큰 401 확인
- 프론트엔드 tsc+vite build 성공

### 발생한 문제와 해결
- JWT HS256 비밀키 기본값("change-me-in-env")이 32바이트 미만 경고 → .env.example에 권장 길이 안내 추가, 실제 배포 시 32바이트+ 설정 필요
- curl 한글 본문 인코딩(cp949) 오류 → UTF-8 JSON 파일로 검증

### 미해결 사항
- 비밀번호 재설정(reset-request/reset)은 이메일 발송 인프라 필요 — 미구현(후속 단계)
- 프론트엔드 토큰 자동 갱신 인터셉터(401 시 refresh 재시도) 미구현
- 프론트엔드 인증 화면은 브라우저 수동 확인 권장

### 다음 작업
- 2단계-4 워크스페이스 관리(생성/전환/설정)
- 3단계 시작 전 TiDB 전환 검증(TIDB_SETUP.md 절차)

## 2단계-2C 실제 TiDB 마이그레이션 및 호환성 검증 (2026-11-27)

### 작업 내용 및 목적
- 실제 TiDB 연결/마이그레이션/호환성 검증을 목표로 함 — 접속 정보 미제공으로 실접속 불가, 준비 작업만 완료

### 완료된 준비 작업
- `tests/test_tidb_live.py` 작성: TiDB 실접속 전용 9개 테스트(연결·TLS·버전·PK/FK/UNIQUE/NOT NULL 실제 강제·CHECK·JSON/DECIMAL/DATETIME/한글·트랜잭션·동시성·풀/타임아웃·공통 모델 CRUD 후 자동 정리). DB_HOST 미설정 시 자동 skip
- 마이그레이션 TiDB 호환성 검토 완료(아래 결과)
- `DateTime(timezone=True)` 사용 컬럼의 기본값을 naive UTC로 통일(mixins, audit_log) — MySQL/TiDB DATETIME은 tz 미저장
- pytest 42 passed + 9 skipped 확인

### 마이그레이션 TiDB 호환성 검토 결과
- DateTime(timezone=True) → TiDB는 DATETIME으로 매핑(tz 미저장): UTC naive 통일로 해결
- JSON / Boolean(TINYINT 1) / String(320) UNIQUE(utf8mb4 인덱스 한도 내): 호환 예상
- CHECK 제약: TiDB는 파싱만 하고 강제하지 않음 → 현재 모델 CHECK 미사용, 향후 도입 시 서비스 계층 검증 필요
- FK: TiDB 버전별 강제 여부 상이 — 실접속 시 test_tidb_live가 검증
- 한글 저장: TiDB utf8mb4 기반이지만 DB/테이블 charset 실접속 확인 필요

### 미해결 사항
- **TiDB 접속 정보 부재**: backend/.env 미생성 — 사용자가 TiDB Cloud에서 클러스터 생성 후 .env 입력 필요(TIDB_SETUP.md 절차)
- 실제 연결/TLS/마이그레이션/호환성 검증 전부 미검증

### 다음 작업
- .env 입력 완료 시: 빈 ai_erp_platform DB 확인 → 사용자 승인 → alembic upgrade head → test_tidb_live 9개 실행 → 결과 기록
- 그 후 2단계-4 워크스페이스 관리

---

## 2단계-4 워크스페이스 관리 (2026-11-27)

### 작업 내용 및 목적
- 워크스페이스 생성/목록/상세/설정 수정 API 구현(온보딩: 업종·사용 목적 포함)
- 멤버 목록/역할 변경/제거, 만료형 초대 링크 생성·수락·취소 플로우 구현
- 모듈 레지스트리 + 유형별 모듈 활성/비활성 API 구현(동적 메뉴 기반, C-4)
- RBAC 의존성(`require_role`, `get_membership`) 구현 — 이후 도메인 API에서 재사용
- 감사 로그 헬퍼(`write_audit`) 도입 — 생성/수정/삭제/승인 행위 기록(요구사항 충족)

### 구현 방식 및 기술
- 권한: 조회는 멤버 전원(viewer+), 워크스페이스 설정·멤버 관리·초대·모듈 변경은 owner 전용(API_SPEC의 admin 제외 규칙 반영)
- 비멤버 접근은 404(워크스페이스 존재 미노출), 역할 미달은 403 FORBIDDEN
- 초대: `secrets.token_urlsafe(24)`, 만료 `invite_expire_days`(기본 7일, 설정 가능), 수락 시 초대 이메일=로그인 이메일 일치 검증, 중복 초대/기존 멤버 409
- 모듈 레지스트리(`app/core/modules.py`): PERSONAL→B2C 5종, 사업자/기업→B2B 6종, 공통 ai_assistant. 워크스페이스 생성 시 기본 모듈 시드(회원가입 경로 포함)
- 멤버 역할 변경/제거: PATCH 단일 엔드포인트, `{"role": ...}` 또는 `{"remove": true}`; 소유자(owner_id) 변경/제거 불가

### 생성 및 수정 파일
- 생성: app/core/{rbac,audit,modules}.py, app/schemas/workspace.py, app/services/core/workspace.py, app/api/v1/{workspaces,invites}.py, tests/test_workspaces.py
- 프론트엔드: src/api/workspaces.ts, src/stores/useWorkspaceStore.ts, src/pages/{WorkspacesPage,WorkspaceSettingsPage,InviteAcceptPage}.tsx
- 수정: app/api/deps.py(get_membership·require_role 추가), app/api/v1/router.py, app/core/config.py(invite_expire_days), app/services/core/auth.py(기본 모듈 시드), app/db/models/core/__init__.py(InvitationStatus export), frontend/src/App.tsx(라우트), frontend/src/pages/AuthPage.tsx(관리 링크)

### API 엔드포인트
- POST/GET /api/v1/workspaces, GET·PATCH /workspaces/{id}
- GET /workspaces/{id}/members, PATCH /workspaces/{id}/members/{uid}
- GET·POST /workspaces/{id}/invites, POST /invites/{token}/accept, DELETE /invites/{id}
- GET /workspaces/{id}/modules, PUT /workspaces/{id}/modules/{code}

### 설계상 결정 사항
- 초대 이메일과 수락 계정 이메일 일치 강제(토큰 탈취 시 타 계정 가입 방지)
- GET /workspaces/{id}/invites 목록 엔드포인트 추가(API_SPEC에 없으나 취소/관리 UI에 필요)
- owner 역할은 초대·역할변경 대상에서 제외(소유권 이전은 별도 플로우로 후속)

### 테스트 결과
- pytest 60/60 통과(기존 42 + 신규 18: CRUD·권한·초대·만료·취소·모듈·교차접근), TiDB 9개 skip 유지
- E2E 검증: 회사 WS 생성 → 모듈 시드 → 초대 → 수락 → 멤버 반영 → member의 설정 변경 403 차단 확인
- 프론트엔드 tsc -b + vite build 성공

### 미해결 사항
- 이메일 발송 인프라 없음 — 초대 링크는 수동 공유(요구사항 MVP 범위)
- 소유권 이전, 멤버 본인 탈퇴(leave) 플로우 미구현(API_SPEC 범위 외)
- 프론트엔드 401 시 refresh 자동 재시도 인터셉터 미구현(2단계-3 잔여)
- TiDB 실접속 검증은 여전히 .env 입력 대기 중

### 다음 작업
- 3단계-1: B2B ERP 도메인 모델 + 마이그레이션(거래처/상품/재고/매출/매입/경비)
- 또는 사용자 판단 시 TiDB 전환 검증 우선 진행

---

## 3단계-1 B2B ERP 도메인 모델 + 기본 CRUD (2026-11-30)

### 작업 내용 및 목적
- B2B 전체 도메인 모델 12개 구현(거래처/상품/재고/movements/매출·품목·수금/매입·품목·입고/경비·분류)
- Alembic 마이그레이션(b2b_b07813fa7214) 생성·검토·dev.db 적용 — 총 19개 테이블
- 거래처/상품/경비분류/경비 CRUD API + 재고 조회 API 구현
- X-Workspace-Id 헤더 기반 워크스페이스 컨텍스트 + 모듈 활성·역할 통합 검증 의존성(require_module)

### 구현 방식 및 기술
- 금액 DECIMAL(15,2)·수량 DECIMAL(15,3)·통화 KRW 기본(ERD 준수)
- inventory.quantity CHECK(>=0) — SQLite는 강제, TiDB는 파싱만(서비스 계층 검증 이중 방어)
- 모든 업무 테이블 workspace_id FK + soft delete(TimestampMixin.deleted_at)
- doc_no/SKU 워크스페이스 내 유일(UNIQUE(ws, sku/doc_no)), movements.idempotency_key UK(후속 단계용)
- 무결성 규칙: 경비 분류는 시스템(ws NULL) 또는 동일 WS만 사용 가능(교차 WS 422)
- 권한: 조회 viewer+ / 쓰기 member+ (require_module로 모듈 활성+역할 통합), PERSONAL WS는 B2B 차단(403 MODULE_DISABLED)
- expenses.receipt_document_id는 documents 테이블 미구현으로 FK 제약 없이 컬럼만 추가(4단계에서 FK 연결)

### 생성 및 수정 파일
- 생성: app/db/models/b2b/{__init__,customer,product,inventory,sale,purchase,expense}.py, app/schemas/b2b.py, app/services/b2b/{__init__,common,customers,products,expenses,inventory}.py, app/api/v1/b2b/{__init__,customers,products,expenses,inventory}.py, tests/test_b2b.py, alembic/versions/b2b_b07813fa7214_b2b_tables.py
- 수정: alembic/env.py(b2b 임포트 + database_url→effective_database_url 버그 수정), tests/conftest.py(b2b 등록), app/api/deps.py(get_ws_membership·WsMembership·require_module), app/api/v1/router.py, app/db/models/b2b/expense.py(category relationship)

### API 엔드포인트 (X-Workspace-Id 헤더 필수)
- /customers, /products: GET(페이지네이션·필터)/POST/GET{id}/PATCH/DELETE
- /expense-categories: GET(시스템 분류 지연 시드)/POST, /expenses: GET(from·to·category 필터)/POST/GET{id}/PATCH/DELETE
- /inventory: GET 상품별·위치별 재고 현황

### 발견·수정한 문제
- alembic/env.py가 database_url 참조 → TiDB 전환 시 마이그레이션이 sqlite를 보던 버그 수정(effective_database_url)
- 시스템 경비 분류는 마이그레이션 시드 대신 지연 시드(최초 GET 시 자동 생성, 멱등) 채택 — 테스트 DB(create_all)와 호환 위해

### 테스트 결과
- pytest 72/72 통과(기존 60 + 신규 12: CRUD·페이지네이션·격리·헤더필수·모듈차단·viewer 403·PERSONAL 차단·SKU 중복·분류 검증)
- alembic upgrade head 적용, 19개 테이블 확인

### 미해결 사항
- 매출/매입 상태 전이·수금·입고·재고 movements는 모델만 존재(3단계-2에서 서비스+API 구현)
- POST 생성의 Idempotency-Key 헤더는 수금/입고/조정 단계에서 적용(단순 CRUD는 미적용)
- pydantic serializer 경고(Decimal 필드에 int 반환) — 출력은 정상, 추후 정리
- B2B 화면(프론트) 미구현 — 3단계 후반 또는 병행 진행
- TiDB 실접속 검증 .env 입력 대기 중

### 다음 작업
- 3단계-2: 매출(상태 전이 quote→issued→partially_paid→paid + 수금/부분입금 + 미수금) + 재고 movements/수동 조정
- 3단계-3: 매입(ordered→partially_received→received + 부분 입고 → 재고 증가 트랜잭션)
- 3단계-4: B2C 개인 관리(계좌/거래/분류/일정/할일/문서함)

## 3단계-2: 매출 관리 및 재고 입출고 (2026-11-30)

### 작업 내용
- 매출 상태 전이 구현: quote → issued → partially_paid → paid (+cancelled)
- 수금 등록/부분 입금/미수금 재계산/수금 내역 조회
- 미수금 목록(기한순) + 거래처별 미수금 집계
- 매출 출고(ship): product_id 연결 품목 재고 차감, shipped_at 기록
- 수동 재고 조정(증가/감소, 사유 필수) + 변동 이력 조회(상품·날짜 필터)
- 멱등키 처리: 수금/출고/조정에 Idempotency-Key 헤더 지원(idempotency_records 테이블)
- 매출 처리 이력 조회(감사 로그 기반)

### 구현 방식 및 기술
- 금액은 서버 계산: supply=Σqty×unit_price, tax=supply×0.1(부가세 포함 시 unit_price/(1+rate) 환산), total=supply+tax — 클라이언트 전달 총액 신뢰 금지
- 상태 전이 원자화: 확정은 UPDATE ... WHERE status='quote'(rowcount=0이면 중복 확정 → 422), 출고는 WHERE shipped_at IS NULL(중복 → 409 ALREADY_SHIPPED)
- 수금 원자화: UPDATE ... WHERE status IN(issued,partially_paid) AND paid_amount+금액<=total — 동시 수금 경합 시 한쪽만 성공(초과 → 400 RECEIVABLE_EXCEEDED)
- 재고 차감 원자화: UPDATE ... WHERE quantity>=차감량 — 동시 출고 경합 시 초과 판매 방지(부족 → 409 INSUFFICIENT_STOCK)
- 출고는 SAVEPOINT(db.begin_nested)로 감쌈 — 다중 품목 중 일부 부족 시 shipped_at·선행 차감·멱등기록 전체 롤백
- 취소 정책: quote는 자유 취소, issued+수금0+미출고만 취소 가능, 수금 이력 있으면 409 SALE_HAS_PAYMENTS, 출고됐으면 409 SALE_SHIPPED(환불/반품 미설계로 후속 확장 예정)
- 멱등키: idempotency_records(UNIQUE(ws,key)), 동일 키+동일 페이로드 재요청 → 기존 결과 반환, 다른 페이로드 → 409 IDEMPOTENCY_CONFLICT
- doc_no 자동 채번 S-YYYYMMDD-#### (WS당 일련, UNIQUE 충돌 시 +오프셋 재시도)
- 조정 타입: ref_type='manual_adjustment' → movement_type='adjust', 그 외 qty 부호로 in/out 판정

### 스키마 변경(마이그레이션)
- sales: supply_amount DECIMAL(15,2) 기본0, tax_amount DECIMAL(15,2) 기본0, shipped_at DATETIME NULL 추가 — 확정 총액 분해 저장 근거(3단계-1은 total만)
- idempotency_records 테이블 신규: UNIQUE(workspace_id,key), 요청 해시+ref 저장 — 멱등 처리 공통 인프라
- inventory_movements.memo VARCHAR(500) 추가 — 수동 조정 사유 기록용
- 마이그레이션: b2b_6e7c6c93a061(sales 필드+idempotency), 7793985a14e3(movements.memo) — dev.db 적용 완료

### 생성 및 수정 파일
- 생성: app/api/v1/b2b/sales.py(195줄), tests/test_sales_inventory.py(389줄), alembic/versions/{b2b_6e7c6c93a061,7793985a14e3}.py
- 수정: app/db/models/b2b/sale.py(supply/tax/shipped_at+customer relationship), app/db/models/core/idempotency.py(신규 — 이전 목록 누락분), app/schemas/b2b.py(Sale/Payment/Movement/Receivable 스키마), app/services/core/idempotency.py(check/record 헬퍼), app/services/b2b/inventory.py(+160줄 movements/조정), app/services/b2b/sales.py(+460줄), app/api/v1/b2b/{__init__,inventory}.py

### API 엔드포인트 (X-Workspace-Id 헤더 필수)
- /sales: GET(페이지·날짜·거래처·상태 필터)/POST/GET{id}/PATCH{id}(quote만)/POST {id}/issue/{id}/cancel
- /sales/{id}/history: 매출 처리 이력(감사 로그)
- /sales/{id}/payments: GET/POST(부분 입금, Idempotency-Key)
- /sales/{id}/ship: 출고 처리(Idempotency-Key)
- /sales/receivables: 미수금 목록, /sales/receivables/by-customer: 거래처별 집계
- /inventory/movements: 변동 이력(상품·날짜 필터·페이지네이션)
- /inventory/adjustments: 수동 조정 POST(사유 필수, Idempotency-Key)
- /inventory/{product_id}: 상품별 위치별 재고

### 발견·수정한 문제
- bulk update 후 ORM 객체에 += 재적용 → 이중 반영 버그(paid_amount 2배·재고 2배 차감): bulk update가 세션 객체를 expire시키므로 += 시 새 값에 다시 더해짐 → refresh로 교체(sales.py add_payment, inventory.py _apply_movement)
- 출고 실패 시 서비스 레벨 롤백 부재 → begin_nested SAVEPOINT 적용
- doc_no 재시도 시 stale id + 동일 번호 재생성 → id=None 초기화 + attempt 오프셋

### 테스트 결과
- pytest 92/92 통과(기존 72 + 신규 20), TiDB 실접속 9개 skip 유지
- 신규 20개: 서버 금액 계산·doc_no 자동/중복·교차WS 참조 차단·필터·확정/수정/취소 규칙·이력·부분/전액 수금·초과/0원 차단·멱등키·수금있는 취소 차단·미수금·조정 증감·음수차단·사유필수·출고차감·중복출고·부분실패 롤백·이력필터·보안(비인증/비멤버/viewer/PERSONAL)

### 미해결 사항
- 환불/반품 프로세스 미설계 — 수금·출고 이력 있는 매출의 취소 차단으로 대체, 후속 확장 필요
- SQLite 단일 연결 테스트라 진짜 동시 요청 경합은 미검증 — 조건부 UPDATE 설계상 TiDB에서도 안전하나 실접속 검증 필요(접속 정보 대기 중)
- 매출 번호(doc_no) 재시도 횟수 상한 내 충돌 시 에러 — 발생 확률 극히 낮음
- 프론트엔드 매출/재고 화면 미구현(3단계 프론트 작업에서 진행)

### 다음 작업
- 3단계-3: 매입(ordered→partially_received→received) + 부분 입고 → 재고 증가 트랜잭션 + 매입대금 지급

## 3단계-3: 매입 관리 및 부분 입고 (2026-11-30)

### 작업 내용
- 발주 상태 전이 구현: draft(작성) → ordered(확정) → partially_received → received (+cancelled)
  ※ ERD는 ordered부터 시작이었으나 스펙의 "발주서 작성/발주 확정" 구분을 위해 draft 상태 추가
- 부분 입고: 품목별 누적 received_qty 관리, 잔여 수량(remaining_qty) 응답, 다회 입고
- 입고 시 재고 자동 증가 — 발주 작성/확정 시 재고 미변경, 실제 입고 시점에만 증가
- 미입고 발주 목록(/purchases/pending, 입고 예정일순)
- 입고 멱등키 처리 + 발주·입고 처리 이력(감사 로그) 조회

### 구현 방식 및 기술
- 3단계-2 패턴 재사용: 금액 서버 계산(공급가+부가세10%), 조건부 UPDATE 상태 전이, SAVEPOINT 롤백
- 발주 확정 원자화: UPDATE ... WHERE status='draft'(rowcount=0 → 422 중복 확정)
- 입고 원자화 2중 방어:
  1) 발주 상태: WHERE status IN(ordered,partially_received) → 0행이면 INVALID_STATE
  2) 품목 수량: UPDATE ... WHERE received_qty+입고량<=qty → 0행이면 RECEIPT_EXCEEDED(초과/완료품목/동시경합 모두 차단)
- 입고 트랜잭션: receipt 생성 → 품목별 조건부 누적 → product 연결 품목 재고 증가(_apply_movement 재사용) → 전 품목 완료 시 received 자동 전이 → 멱등·감사 기록을 SAVEPOINT로 일괄 처리
- movement.idempotency_key=rcpt:{receipt_id}:{item_id} 자연 중복 방지, ref_type='purchase_receipt'
- 취소 정책: draft·ordered(입고0) 취소 가능, 입고 이력 있으면 409 PURCHASE_HAS_RECEIPTS(반품 미설계로 후속 확장)
- doc_no 자동 채번 PO-00001 (매출 S- 와 동일 패턴, UNIQUE 충돌 시 오프셋 재시도)

### 스키마 변경(마이그레이션)
- purchases: supply_amount·tax_amount DECIMAL(15,2) 기본0, expected_date Date NULL 추가 — 매출과 동일한 금액 분해 저장 + 입고 예정일 관리
- purchases.status 기본값 ordered→draft, PurchaseStatus.DRAFT 추가(모델만, 컬럼 타입 변경 없음)
- purchases.supplier relationship 추가(공급처명 응답용)
- 마이그레이션: b2b_a3f8c2d91e07 — dev.db 적용 완료

### 생성 및 수정 파일
- 생성: app/services/b2b/purchases.py(434줄), app/api/v1/b2b/purchases.py(159줄), tests/test_purchases.py(388줄), alembic/versions/b2b_a3f8c2d91e07_purchase_fields.py
- 수정: app/db/models/b2b/purchase.py(DRAFT+필드+relationship), app/schemas/b2b.py(매입 스키마), app/api/v1/b2b/__init__.py(라우터 등록)

### API 엔드포인트 (X-Workspace-Id 헤더 필수)
- /purchases: GET(페이지·날짜·공급처·상태 필터)/POST(draft)/GET{id}/PATCH{id}(draft만)
- /purchases/pending: 미입고 발주 목록(예정일순)
- /purchases/{id}/confirm: draft→ordered / /{id}/cancel: 취소
- /purchases/{id}/receipts: GET 입고 내역 / POST 입고 등록(Idempotency-Key, 부분·전체)
- /purchases/{id}/history: 발주·입고 처리 이력

### 발견·수정한 문제
- 취소 시 received 체크가 입고 이력 체크보다 선행되어 received 발주가 409 대신 422 반환 → 입고 이력 체크 우선으로 순서 수정(received는 입고 이력이 필수라 중복 검사 제거)

### 테스트 결과
- pytest 108/108 통과(기존 92 + 신규 16), TiDB 실접속 9개 skip 유지
- 신규 16개: 금액 계산·doc_no·교차WS·필터/pending·확정/수정/취소·이력·전체/부분/다회 입고·다품목 전체완료·초과/누적초과/타발주 품목 차단·멱등키·부분실패 롤백·0수량·입고전 재고미변경·보안·통합흐름(입고100→출고30→수금완료→재고70+정합성)
- 프론트엔드 빌드 정상(tsc+vite)

### 미해결 사항
- 매입 반품/매입채무 지급 관리 미설계 — 입고 이력 있는 발주 취소 차단으로 대체, 후속 확장 예정
- 진짜 동시 입고/출고 경합은 SQLite 단일 클라이언트로 미검증 — 조건부 UPDATE 설계상 안전하나 TiDB 실접속 검증 필요
- 프론트엔드 매입/입고 화면 미구현(3단계 프론트 작업에서 진행)

### 다음 작업
- 3단계-4: B2C 개인 관리(계좌/거래/분류/일정/할일/문서함) — PERSONAL 워크스페이스 전용

## 3단계-4: B2C 개인 관리 기능 (2026-11-30)

### 작업 내용
- B2C 모델 6개 구현 — personal_accounts/categories/transactions/schedules/todos/documents
- 개인 계좌: cash/bank/card 유형, 초기 잔액, 비활성화, 유형별 잔액 집계
- 수입·지출 거래: 등록·수정·취소 시 계좌 잔액 원자 연동(잔액=초기+수입-지출)
- 수입/지출 분류: 시스템 기본 분류 지연 시드(수입4+지출9) + 사용자 정의 + 비활성화
- 소비 집계: 기간별 수입/지출/순수입, 월별 추이, 카테고리별 합계+비율
- 개인 일정(기간 겹침 조회), 할 일(완료/재개+완료시각), 개인 문서함(메타데이터)
- PERSONAL 워크스페이스 전용 — COMPANY/SOLE_PROPRIETOR는 모듈 레지스트리로 403 차단

### 구현 방식 및 기술
- 잔액 정합성: UPDATE ... SET balance=balance+delta 원자 델타 — 동시 거래 유실 방지,
  stale ORM 상태와 무관하게 DB 값 기준 누적(독립 세션 테스트로 검증)
- 거래 수정: 기존 계좌 효과 상쇄 → 신규 계좌 반영(계좌 이동·유형 변경·금액 변경 통합 처리)
- 거래 취소는 소프트 삭제 — 조회·집계 제외 + 잔액 복구를 동일 트랜잭션으로
- 음수 잔액 정책: 모든 계좌 유형 허용(가계부는 미기록 거래·마이너스 통장 존재 — 재고와 다른 정책)
- card 유형: 결제수단 기록용 — 잔액 집계 시 자산(cash+bank)에서 분리(카드채무·결제일은 추후 확장)
- 분류 참조 무결성: 시스템(ws NULL) 또는 동일 WS만, 거래 유형과 분류 유형 불일치 422, 비활성 계좌/분류 422
- 날짜 정책: txn_date는 사용자 입력 달력 날짜(KST) 그대로 저장·집계 — 과거·미래 모두 허용(정정·예정 기록)
- 멱등키: 거래 등록에 Idempotency-Key — 기존 idempotency_records 재사용
- 문서 태그 검색: JSON 이스케이프(\uXXXX)+원문 이중 LIKE 매칭

### 스키마 변경(마이그레이션)
- 신규 테이블 6개: personal_accounts(initial_balance 포함 — 잔액 정합성 검증용, ERD balance 외 추가 근거), personal_categories(is_system/is_active — 기본 분류+비활성 요구), personal_transactions, personal_schedules, personal_todos(completed_at), personal_documents(description/doc_date 추가)
- personal_documents.file_id·personal_transactions.document_id: 공통 파일 테이블 미구현으로 컬럼만(FK는 4단계)
- 마이그레이션: b2c_f4a91b2c8e30 — dev.db 적용 완료

### 문서 보완
- DATABASE_ERD.md purchases 상태에 draft 추가 + supply/tax/expected_date 기록(3단계-3 구현과 일치)
- API_SPEC.md 매입 상태 전이에 draft 반영

### 생성 및 수정 파일
- 생성: app/db/models/b2c/{__init__,account,schedule,document}.py, app/schemas/b2c.py, app/services/b2c/{__init__,accounts,categories,transactions,analytics,schedules,documents}.py, app/api/v1/b2c/{__init__,accounts,categories,transactions,analytics,schedules,todos,documents}.py, tests/test_b2c.py, alembic/versions/b2c_f4a91b2c8e30_personal_tables.py
- 수정: alembic/env.py, tests/conftest.py, app/api/v1/router.py(b2c 등록), docs/DATABASE_ERD.md, docs/API_SPEC.md

### API 엔드포인트 (X-Workspace-Id + PERSONAL 전용)
- /accounts: GET(비활성 포함 옵션)/POST/GET{id}/PATCH{id}/GET {id}/transactions + /balance-summary
- /categories: GET(?type)/POST/PATCH{id} — 시스템 분류 자동 시드·보호
- /transactions: GET(기간·계좌·분류·유형 필터·페이지)/POST(Idempotency-Key)/GET{id}/PATCH{id}/DELETE{id} + /recent
- /analytics: /summary(기간 수입·지출·순수입) /monthly(월별 추이) /by-category(합계+비율)
- /schedules: GET(기간 겹침)/POST/GET{id}/PATCH{id}/DELETE{id}
- /todos: GET(status·마감일 필터)/POST/GET{id}/PATCH{id}/DELETE{id} + /{id}/complete/{id}/reopen
- /documents: GET(유형·태그·날짜 필터)/POST/GET{id}/PATCH{id}/DELETE{id} — 메타데이터만(파일은 4단계)

### 발견·수정한 문제
- 월별 추이 strftime → SQLite 전용이라 TiDB 호환 위해 extract(year/month)로 변경
- 문서 태그 검색: SQLAlchemy JSON이 한글을 \uXXXX로 저장해 원문 LIKE 불일치 → 이스케이프 패턴 병행
- cast(str) → Cast 객체 type 오류 → cast(String) 수정
- 독립 세션 동시성 테스트: SQLite 파일 잠금 — 세션1 트랜잭션 해제 후 검증(원자 델타로 stale 읽기 영향 없음 확인)

### 테스트 결과
- pytest 124/124 통과(기존 108 + 신규 16), TiDB 실접속 9개 skip 유지
- 신규 16개: 계좌 CRUD·음수 허용·비활성 차단·잔액 통합(1850→1870→1920)·계좌이동·유형변경·검증·멱등키·필터·독립세션·분류 시드/보호·집계·빈집계·일정 검증·할일 완료·문서 필터·보안(비인증/교차WS/COMPANY/SOLE_PROPRIETOR/viewer/교차참조)
- 프론트엔드 빌드 정상

### 미해결 사항
- /documents 경로는 4단계 AI 문서 파이프라인(/documents/analyze 등)과 네임스페이스 공유 — 4단계에서 라우트 우선순위 조정 필요
- 진짜 동시 쓰기 경합은 SQLite 잠금으로 미검증 — 원자 델타 설계상 안전하나 TiDB 실접속 검증 필요
- 반복 일정·계좌 이체·카드 결제일·파일 업로드·외부 캘린더 연동 — 후속 확장
- B2C 화면(가계부/일정/할일) 미구현 — 3단계-5 프론트 작업

### 다음 작업
- 3단계-5: B2B·B2C 프론트엔드 구현 및 연동(매출/매입/재고/가계부/일정/할일 화면)

---

## 3단계-5A: 공통 프론트엔드 기반 및 사용자 환경 구축 (2026-01-15)

### 작업 내용
- API 클라이언트 재작성(client.ts): 토큰 자동 주입, X-Workspace-Id, 401→refresh 단일 비행(single-flight) 갱신 후 원요청 재시도, 15s 타임아웃, 네트워크 오류 한국어, 갱신 실패 시 인증 정보 제거+로그인 이동
- errors.ts 재작성: 오류 코드→한국어 매핑 24종 + 상태코드별 폴백
- 공통 UI 컴포넌트(ui.tsx 290줄): 버튼/입력/선택/필드/카드/데이터테이블/페이지네이션/상태배지/모달/확인대화상자/토스트(zustand)/로딩/빈화면/오류화면/접근권한없음/페이지헤더
- lib/menus.ts: 유형별 메뉴 정의(PERSONAL 10종, 기업 12종) + 모듈 필터 + 역할 라벨
- lib/format.ts: KRW·수량·날짜·날짜시간 포맷 / lib/useCurrentWorkspace.ts: 최신 API 목록 우선 워크스페이스 조회 훅
- api/personal.ts, api/b2b.ts: 홈 화면용 타입+함수
- AppLayout: 헤더(서비스명·워크스페이스 전환 드롭다운·유형/역할 배지·알림 자리·사용자 메뉴·로그아웃) + 사이드바(동적 메뉴·준비 중 표시·접기·모바일 오버레이) + 본문. 전환 시 queryClient.removeQueries()로 이전 데이터 격리
- ModuleGuard: 비활성 모듈·직접 URL 접근 차단(403 화면) — 실제 보안은 백엔드 require_module 유지
- HomePage: PERSONAL(자산 합계/유형별 잔액/최근 거래/미완료 할 일/이번 주 일정), 기업(미수금·최근 매출·상품 수·진행 발주 요약 + 미수금/최근 매출/재고 주의/입고 대기 목록) — 실제 API 데이터만, 쿼리 키에 wsId 포함
- AuthPage 보완: 비밀번호 표시/숨기기, 이메일 형식·비밀번호 확인 검증, 한국어 오류, 로그인/가입 성공 시 /app 이동, 가입 시 유형별 워크스페이스 자동 생성 안내
- SettingsPage: 내 정보/현재 워크스페이스/비밀번호 변경 + 워크스페이스 설정 링크
- PlaceholderPage: 미구현 메뉴 준비 중 표시
- App.tsx 재구성: /app 중첩 라우트(모듈별 ModuleGuard) + 공개 라우트 유지
- vitest 5.1.1 + Testing Library 도입(취약점 패치 버전): mock-server.ts(fetch 목), 테스트 42개
- WorkspacesPage: 선택 시 캐시 제거 후 /app 이동

### 발견·수정한 문제
- MockServer 변수 섀도잉(respond의 body 파라미터가 등록된 responseBody 가림)으로 빈 응답 → responseBody로 분리
- MockServer 핸들러 순방향 매칭 시 beforeEach 기본값이 구체적 핸들러를 가림 → 역순 매칭으로 변경
- '/workspaces' 문자열 매칭이 '/workspaces/1/modules'도 잡음 → 경로 끝 일치 방식으로 변경
- 새 워크스페이스 생성 후 user.workspaces(로그인 스냅샷)에 없어 홈이 빈 화면 → 최신 API 목록 우선 조회 훅으로 수정
- **B2C 시스템 분류 지연 시드가 flush만 하고 commit하지 않아 GET 요청(commit 없음)에서 시드가 롤백되어 사라짐** → db.commit()으로 수정. B2B 경비는 이미 commit 사용 중이었음. 실서버 검증에서 발견(분류 목록은 보이지만 DB에 없고 거래 등록 시 404)

### 테스트 결과
- 프론트 vitest 42/42 통과: client(헤더 주입/refresh 재시도/동시 갱신 1회/실패 시 정리/한국어/네트워크), menus(유형별/필터/역할), AuthPage(렌더/토글/검증/실패 한국어/성공 이동/가입/중복 이메일), AppLayout(미인증 리다이렉트/유형별 메뉴/비활성 숨김/AI 준비 중/전환 메뉴/캐시 제거/로그아웃/역할 배지), ModuleGuard(통과/차단/미등록 모듈)
- TypeScript tsc -b 통과, vite build 성공(353KB), oxlint 오류 0
- 실서버 E2E: 회원가입/로그인/계좌/수입 200만/지출 8.5만 → 잔액 191.5만원 홈 표시, 기업 워크스페이스 전환 및 기업 홈, 준비 중 페이지 브라우저 확인

### 미해결 사항
- 모바일 반응형은 CSS 구현됐으나 실기기 화면 미검증
- 업무 화면(계좌/거래/매출 등)은 준비 중 — 3단계-5B부터 순차 구현

### 다음 작업
- 3단계-5B: 기업용 거래처·상품·경비 관리 화면

---

## 3단계-5B: 기업용 거래처·상품·경비 관리 화면 (2026-12-02)

### 작업 범위
- 거래처·상품·경비 관리 화면 3종 구현 및 실제 API 연동
- 스펙상 필요한 최소 백엔드 보완 (대규모 재설계 없음)

### 백엔드 최소 보완 (변경 이유)
1. **거래처·상품 삭제 보호** (`services/b2b/customers.py`, `products.py`)
   - 이유: 기존 soft delete는 참조 확인이 없어 매출·매입 이력이 있는 거래처/상품 삭제 시 참조 무결성 손상 가능
   - 매출(sales)·매입(purchases) 참조 거래처 삭제 시 409 `CUSTOMER_HAS_TRANSACTIONS`
   - 매출·매입 품목(sale_items/purchase_items) 참조 상품 삭제 시 409 `PRODUCT_HAS_TRANSACTIONS`
   - 이력 없는 경우 기존처럼 삭제(soft delete) 가능, 비활성화는 항상 가능
2. **거래처 유형 필터** (`type=corp|individual` 쿼리 파라미터)
   - 이유: 화면 요구사항의 유형별 필터를 서버 쪽에서 처리하기 위함
3. **경비 검색·합계** (`services/b2b/expenses.py`, `api/v1/b2b/expenses.py`)
   - `q`: 지출처(payee)·메모 검색
   - `GET /expenses/summary?from&to&category_id&q`: 필터 범위 전체 합계·건수 반환
   - 이유: "현재 페이지만 합산해 전체 금액처럼 표시 금지" 요구사항 — 서버 집계 없이는 정확한 합계 불가
   - `/expenses/summary`는 `/expenses/{id}`보다 먼저 등록해 경로 충돌 회피

### 프론트엔드 구현
- `api/b2b.ts` 확장: 거래처·상품·경비 타입+CRUD+검색/필터/페이지네이션+`expenseSummary`
- `api/errors.ts`: `toUserMessage()` 헬퍼 추가 (ApiError → 한국어 메시지 통합)
- `pages/CustomersPage.tsx`: 목록·검색·유형/상태 필터·페이지네이션·등록/수정 모달·삭제 확인창
  - 409 CUSTOMER_HAS_TRANSACTIONS 시 "비활성화해주세요" 안내
  - 필수값·이메일 형식 검증, 저장 중 비활성화, 변경 유실 안내(confirm)
- `pages/ProductsPage.tsx`: 목록·검색·분류 필터·등록/수정 모달·삭제
  - 재고는 `/inventory` 1회 조회 후 product_id로 join (상품별 반복 호출 없음)
  - 재고 API 실패 시 "조회 실패" 표시 (0으로 오표시하지 않음)
  - DUPLICATE 시 상품코드 필드 오류 표시, 금액 소수점 2자리 검증
  - 재고 수량은 수정 불가 (3단계-5C 재고 화면에서 처리)
- `pages/ExpensesPage.tsx`: 목록·기간/분류/검색 필터·등록/수정/삭제
  - 합계는 summary API 기준으로 "조회 범위 합계" 표시 (페이지 합산 아님)
  - 0원 이하 금액 차단, 날짜·분류 필수 검증
- `App.tsx`: customers/products/expenses 라우트를 실제 페이지로 연결, 나머지는 준비 중 유지
- 공통: 쿼리 키에 wsId 포함, 변경 후 관련 캐시 무효화, viewer는 버튼 미표시(백엔드 RBAC 유지)

### 검증 결과 요약
- 백엔드 pytest: 130 passed, 9 skipped(TiDB 미접속 유지), 0 failed (기존 124 + 신규 6)
- 프론트 vitest: 57/57 passed (기존 42 + 신규 15)
- tsc·vite build·oxlint 통과 (oxlint는 기존 경고만)
- 실제 브라우저 E2E: 상세는 TEST_REPORT.md 참조

### 알려진 제약 (스키마 미지원 — 화면에 표시하지 않음)
- 거래처 "고객/공급처" 구분 없음 (type은 corp/individual뿐)
- 상품 is_active/description/재고관리여부 필드 없음
- 경비 거래처 연결 필드 없음

---

## 3단계-5C 진행 중 기록 (2026-12-02, 1차)

### 완료된 부분
1. **스키마 보완 + 마이그레이션** (`alembic/versions/b2b_5c01a8e2f3d4_schema_extension.py`)
   - customers.relation: customer/supplier/both, NULL=레거시(양쪽 허용 호환 정책)
   - products: is_active/description/track_inventory 추가 (기존 상품 활성+관리 기본값)
   - expenses.customer_id: 선택적 거래처 참조
   - 백필: 매출만 있으면 customer, 매입만 있으면 supplier, 둘 다면 both, 무이력은 NULL 유지
   - SQLite batch 모드 사용, upgrade/downgrade/re-upgrade 전체 주기 검증 완료
   - dev.db 백업: `backend/dev.db.backup-5c-20261202`
2. **백엔드 검증 로직**
   - 매출: customer 역할 customer/both/NULL만, supplier 전용 차단(422 CUSTOMER_ROLE_MISMATCH)
   - 매입: supplier/both/NULL만, customer 전용 차단
   - 역할 변경 보호: 매출 이력 있으면 supplier 전용 변경 불가 등(409 CUSTOMER_ROLE_CONFLICT)
   - 비활성 상품 신규 거래 차단(422 INACTIVE_PRODUCT) — sales/purchases _build_items
   - 미관리 상품: 출고/입고 시 재고 변동 없음, 수동 조정 차단(422 INVENTORY_NOT_TRACKED)
   - track_inventory 변경 제한: 재고/거래 이력 있으면 409 TRACK_INVENTORY_LOCKED
   - 경비-거래처: 같은 워크스페이스만(422 INVALID_REFERENCE), 삭제 보호에 경비 참조 포함
   - customers list: relation 필터(customer/supplier 조회 시 both+NULL 포함)
   - expenses list/summary: customer_id 필터, 응답 customer_name
3. **백엔드 테스트**: test_b2b.py 25/25 통과 (5B 18개 + 5C 신규 7개)
   - 역할 검증/변경 충돌/상품 확장/미관리 출고/혼합 출고/경비 연결/교차 WS 차단
4. **프론트 기반**
   - errors.ts: 신규 오류 코드 5개 한국어 매핑
   - api/b2b.ts: 매출/수금/미수금/발주/입고/재고 타입+함수 확장
   - 미수금 경로는 `/api/v1/sales/receivables` (라우터가 sales 아래에 마운트됨 — 주의)
   - HomePage 호출부 신규 시그니처로 수정, tsc 통과

### 남은 부분 (다음 작업)
- 프론트 화면 5종: 매출(목록/등록/상세/확정/취소/출고), 수금 모달+미수금 화면, 발주(목록/등록/확정/취소), 부분 입고, 재고(현황/변동 이력/수동 조정)
- 5B 화면보완: 거래처 relation 선택/필터, 상품 is_active/description/track_inventory 입력, 경비 거래처 선택
- 기존 백엔드 전체 pytest 회귀(130+7), vitest 신규+기존 57, 브라우저 E2E 통합 시나리오
- 문서: DATABASE_ERD.md, API_SPEC.md 갱신 필요

### API 핵심 메모
- 매출: POST /sales(견적 생성), POST /sales/{id}/issue(확정), /cancel, /ship(Idempotency-Key), GET /sales/{id}/history
- 수금: POST /sales/{id}/payments(Idempotency-Key) — RECEIVABLE_EXCEEDED 코드
- 미수금: GET /sales/receivables, GET /sales/receivables/by-customer
- 발주: POST /purchases, POST /purchases/{id}/confirm, /cancel, GET /purchases/pending
- 입고: POST /purchases/{id}/receipts(Idempotency-Key) — RECEIPT_EXCEEDED
- 재고: GET /inventory(전체 list), GET /inventory/movements(page), POST /inventory/adjustments(Idempotency-Key)
- sale 상태: quote/issued/partially_paid/paid/cancelled, 출고는 shipped_at 별도
- purchase 상태: draft/ordered/partially_received/received/cancelled
- 견적 수정은 quote만, 발주 수정은 draft만 가능
- Idempotency-Key: 같은 업무 재시도 시 유지, 새 업무는 새 키(crypto.randomUUID)

### 5C 중간 체크포인트 (화면 구현 진행)
- SalesPage.tsx 완성: 목록(필터/페이지네이션), 견적 등록·수정 모달(복수 품목, 상품 선택 시 기본 단가, 금액 미리보기 표시·서버 최종 계산), 상세 모달(품목/수금 내역/처리 이력/상태·출고 배지), 상태별 작업 버튼(확정/수금/출고/취소), 수금 모달(잔여 미수금 표시·전액 버튼·초과 차단)
- 멱등키 정책: 새 작업 시작 시 crypto.randomUUID 생성, 실패 시 유지(재시도 중복 방지), 성공 시 갱신
- App.tsx sales 라우트 연결 완료, tsc 통과

### 5C 체크포인트 2
- ReceivablesPage.tsx 완성: 전체 합계(by-customer 서버 집계 합산, 페이지 합산 아님), 거래처별 집계 카드(클릭 필터), 미수금 매출 목록+수금률 프로그레스바
- 라우트 연결(sales/receivables 실제 페이지), tsc 통과
- 남은 화면: PurchasesPage(발주 목록/등록/확정/취소/입고 모달), InventoryPage(현황/변동 이력/수동 조정), 5B 화면 보완
- PurchasesPage는 SalesPage 구조 재사용 권장 — 입고 모달은 품목별 잔여 수량 표시 + 이번 입고 수량 입력, receivePurchase 사용
- InventoryPage: listInventory는 Page 아닌 배열 반환 주의, 상품 검색은 products 목록과 조인, adjustStock은 qty 양수=증가/음수=감소, reason 필수


## 3단계-5C 매입·매출·수금·재고 관리 화면 및 스키마 보완 (2026-12-02, checkpoint-3)

### 완료 내용
- 스키마 보완 + 마이그레이션 `b2b_5c01a8e2f3d4`(거래처 relation/상품 is_active·description·track_inventory/경비 customer_id) — upgrade·downgrade·재적용 전체 주기 검증, 기존 데이터 보존
- 백엔드 검증 로직: 거래처 역할 검증·비활성 상품 차단·미관리 재고 정책·track_inventory 변경 제한·경비-거래처 연결
- 프론트 화면 4종 신규: SalesPage(목록/견적/상세/확정/취소/출고/수금·멱등키), ReceivablesPage(서버 집계 미수금), PurchasesPage(발주/확정/취소/부분 입고·잔여 전체 입고), InventoryPage(현황/변동 이력/수동 조정·미관리 상품 구분 표시)
- 5B 화면 보완: CustomersPage 역할 선택, ProductsPage is_active/track_inventory/description, ExpensesPage 거래처 연결
- 프론트 테스트: TradePages.test.tsx 11개 신규 — 목 서버 기반

### 수정한 실제 버그
1. `apply_updates` 감사 요약에 Decimal이 그대로 들어가 JSON 직렬화 500 — str 변환으로 수정(상품 수정 불가 버그)
2. 멱등키 DB 전역 UNIQUE 충돌 시 500 → 409 IDEMPOTENCY_CONFLICT 반환하도록 `_apply_movement`에 가드 추가
3. 구버전 uvicorn 프로세스가 좀비 상태로 포트 점유해 코드 갱신이 반영 안 되던 문제 — 자식 프로세스까지 종료 후 재기동

### 검증 결과
- 백엔드 pytest: 137 passed / 0 failed (tidb_live 제외, 9 skip 유지)
- 프론트엔드: vitest 68/68 (기존 57+신규 11), tsc·빌드 통과, oxlint 경고만(기존)
- **실서버 E2E 통합 시나리오 22/22 PASS** (`e2e_5c_scenario.py`, 실제 uvicorn+dev.db):
  발주 확정 시 재고 유지·부분 입고 40/60·전체 입고 완료·매출 금액 서버 계산(300만/30만/330만)·확정 시 재고 유지·출고 시 차감·재출고 차단·부분/전액 수금·초과 수금 차단·멱등키 중복 방지(입고/수금)·수동 조정·변동 이력·역할 검증·미관리 상품 출고·비활성 상품 차단·재고 부족 출고 차단
- 브라우저 렌더링 검증: 미완(다음 세션)
- 미해결/보류: 모바일 실기기 미검증, TiDB 미접속 skip 유지, 브라우저 수동 확인 일부

### 다음: 3단계-5D 진행 중 — B2C 개인 계좌/수입·지출/카테고리/소비 분석 화면


## 3단계-5D 개인 계좌·수입·지출 관리 화면 (2026-12-02, checkpoint-1, 진행 중)

### 완료
- api/personal.ts 확장: 계좌 CRUD·balance-summary·계좌별 거래, 거래 CRUD(멱등키)·필터, 카테고리 CRUD, analytics summary/monthly/by-category
- 화면 4종 신규(`src/pages/personal/`):
  - AccountsPage — 목록·등록·수정·비활성화, 자산 요약(현금+은행)과 카드 사용액(부채) 분리 표시, 비활성 계좌 토글
  - TransactionsPage — 목록(유형/계좌/기간 필터·페이지네이션)·등록·수정·취소(잔액 복구 안내), 수입/지출 시각 구분, 유형별 카테고리 제한, 비활성 계좌 선택 제한, 멱등키 적용
  - CategoriesPage — 수입/지출 그룹, 시스템 카테고리 보호(수정·비활성화 불가), 사용자 정의 등록·수정·비활성화
  - AnalyticsPage — 기간 프리셋(이번 달/지난달/직접), 핵심 지표 5종, 월별 수입지출 CSS 막대 차트, 카테고리별 지출 비율, 최근 거래 — 차트 라이브러리 미도입(의존성 추가 없이 CSS 구현, 이유: 무료 차트 lib 도입 검토 전 최소 구현 요구 충족)
- 라우트 연결: /app/accounts·transactions·categories·analytics(신규 메뉴 '소비 분석')
- 테스트: PersonalPages.test.tsx 8/8 통과(목 서버)

### 검증 결과 (checkpoint-2)
- 프론트 전체 회귀: vitest **76/76**(기존 68+신규 8), tsc·빌드 통과
- 백엔드 핵심 회귀: test_b2b+sales_inventory+purchases 61/61
- **실서버 5D 시나리오 10/10 PASS**(uvicorn+dev.db): 계좌 등록·기본 카테고리 시드·수입 200만→잔액 반영·지출 15만→185만·식비 8만 수정→187만·교통비 취소→192만·기간 집계(수입200/지출8/순192)·계좌 변경 시 양쪽 잔액 정상·멱등키 중복 방지·시스템 카테고리 비활성화 차단

### 미완(다음 세션)
- 브라우저 화면 렌더링 확인, 개인 홈 화면 연동 검증, 카드 계좌 시나리오·PERSONAL/B2B 격리 브라우저 검증, TEST_REPORT.md·API_SPEC.md 갱신, [작업 완료 요약] 최종 보고


## 3단계-5D 최종 검증 완료 (2026-12-02, final)

### 실제 브라우저 검증 (uvicorn+vite+dev.db 연결)
- 계좌 관리 화면 렌더링 정상 — 자산 요약 카드 금액 DB와 일치
- 수입·지출 화면 렌더링 정상 — 실제 거래 행·금액 부호 표시 확인
- 카테고리 화면 — 기본 카테고리(급여/부수입/용돈 등) 보호 표시·수정 불가 안내 확인
- 소비 분석 화면 — 기간 프리셋·월별 차트 렌더링, 2026-02 순수입 1,910,000원이 홈 화면 자산 합계와 정확히 일치
- 개인 홈: 자산 합계(현금+은행) 1,910,000원 = 시나리오 결과(192만-1만)와 일치, 카드 분리 표시
- COMPANY 워크스페이스에서 /app/accounts 직접 접근 → "접근 권한 없음" 차단
- PERSONAL 워크스페이스에서 /app/customers 직접 접근 → "접근 권한 없음" 차단
- viewer 실브라우저 검증: 데이터 조회 가능, +계좌 등록/수정/비활성화 버튼 미표시
- viewer 백엔드 검증: POST /accounts·/transactions 모두 403 FORBIDDEN
- 로그아웃 시 캐시·인증 정리 후 로그인 화면 복귀 확인

### API 수준 검증 (실서버)
- 시나리오A 잔액 정합성 10/10 PASS(수입·지출·수정 차액·취소 복구·계좌 변경 양쪽 반영·기간 집계·멱등키·시스템 카테고리 보호)
- 카드 시나리오: 카드 지출 시 음수 잔액(부채) 증가·자산 합계 미포함, 수정 12만 반영(-27만 정확), 취소 시 복구 — 정합성 정상
- 비활성 계좌 신규 거래 차단, 타 워크스페이스 계좌 참조 차단, 타 사용자 계좌 미노출

### 수정한 오류
- 카드 잔액 음수 표시 UX — 부채는 라벨과 함께 절대값으로 표시(AccountsPage·AnalyticsPage·HomePage)
- 백엔드 카드 부호 정책: 지출 시 잔액 음수(부채 증가)가 기존 정책임을 확인하고 화면 표기만 보정

### 전체 회귀 최종
- backend pytest: 137 passed / 9 skipped(TiDB 미접속) / 0 failed — 기준선 유지
- frontend vitest: 76/76 passed / tsc·빌드 통과 / oxlint 오류 없음(기존 경고만) / npm audit 0 vulnerabilities

### 미해결·보류
- 모바일 실기기 미검증(반응형 Tailwind 클래스 적용, 화면 크기 시뮬레이션은 브라우저 도구 한계로 미실시)
- TiDB 동시성 미검증(skip 9건)
- 토큰 자동 갱신은 기존 클라이언트 로직 유지(별도 만료 시나리오 실브라우저 재현은 미실시)


## 3단계-5E 개인 일정·할 일·문서함 화면 (2026-12-02, checkpoint-1, 진행 중)

### 완료
- api/personal.ts 확장: 일정 CRUD+기간겹침 조회, 할 일 CRUD+complete/reopen, 문서 CRUD+태그 검색
- 화면 3종 신규(src/pages/personal/):
  - SchedulesPage — 월간 캘린더(CSS 그리드, 외부 라이브러리 미도입: 단순 그리드로 충분·의존성 최소화), 이전/다음 달·오늘 이동, 날짜별 최대 2건+초과 표시, 종일/시간 구분 색상, 여러 날 걸친 일정 각 날짜 매핑(62일 한도), 기간 겹침 조회로 월 경계 누락 방지, 선택 날짜 목록, 등록/수정/삭제, 종료<시작 검증
  - TodosPage — 상태 필터(전체/미완료/완료), 제목 검색, 서버 건수 조회(페이지 합산 아님), 우선순위 배지, 기한 지남 표시, 체크박스 완료/재개(처리 중 중복 클릭 방지, 실패 시 상태 유지 — 낙관적 업데이트 없음), 완료 시간 표시
  - DocumentsPage — 유형 필터/제목 검색/태그 검색(한글), 태그 추가·제거(최대 20개·중복 차단), 상세 모달, 파일 미연결 명시(4단계 지원 예정 문구, 가짜 다운로드 없음)
- 라우트 연결 완료, tsc 통과

### 미완(계속)
- 홈 화면 연동, 테스트, 회귀, 브라우저 검증, 문서 최종, 완료 보고


## 3단계-5E 최종 완료 (2026-12-03, checkpoint-2)

### 홈 화면 연동
- 홈 쿼리 키가 `[String(wsId), ...]` 형식인데 화면 무효화는 `personal-home` 키라 갱신이 안 되던 문제 발견·수정 — 모든 개인 화면의 invalidate를 `[String(wsId)]` 접두사 무효화로 통일(계좌·거래·일정·할일·문서 5개 화면)
- 홈 화면 보강: 최근 문서 섹션+전체 보기 링크, 미완료 할 일 헤더에 완료 건수 표시, 마감 지난 미완료 항목 빨간 강조+'기한 지남'

### 테스트 결과
- 목 서버 프론트 테스트 신규 9개(LifePages.test.tsx): 일정 캘린더 렌더링/시간 역전 차단, 할 일 목록/complete 호출/실패 시 상태 유지/제목 검증, 문서 목록/한글 태그 등록 요청/tag 파라미터 검색 — 9/9 통과
- 전체 프론트 vitest **85/85 통과**(기존 76+신규 9), tsc 통과, 빌드 통과, oxlint 오류 0(기존 경고만), npm audit 0
- 전체 백엔드 pytest **137 passed / 9 skipped(TiDB 미접속) / 0 failed** — 기준 유지
- 실서버 API 시나리오(e2e_5e_scenario.py) **21/21 PASS**: 일정 등록·종일·여러날·기간 겹침 조회·수정·삭제, 할 일 완료(완료시간)/재개(초기화)/필터/삭제, 문서 한글 태그 등록·검색·수정·삭제, 타 워크스페이스 조회 차단, COMPANY에서 B2C API 403 차단
- 백엔드가 종료<시작 일정을 422로 차단함을 확인(프론트 검증과 이중 방어)
- 실제 브라우저 검증: 일정 화면 캘린더에 종일/시간 일정·+1 초과 표시·선택 날짜 목록 정상, 할 일 3건(기한지남/미완료/완료) 표시, 문서 목록 표시, 홈 최근 문서 섹션 표시 — 모두 실서버 데이터

### AI 문서 자동화 연동 준비(문서화)
- 현재 documents API는 `/api/v1/documents`(B2C 네임스페이스) — 4단계 공통 파일/AI 문서 API는 별도 경로(`/api/v1/files` 등) 사용 권장, 기존 경로 변경 없음
- personal_documents.file_id 필드 유지 — 4단계 공통 파일 테이블과 FK 연결 예정, 문서 메타데이터 모델 중복 생성 방지
- OCR/AI 분석은 4단계 범위, 이번 작업에서 미구현

### 미검증 유지
- TiDB 동시성(skip 9건), 모바일 실기기, 토큰 만료 자동 갱신 실브라우저 재현(기존 로직 유지)


## 3단계-5F 전체 통합 테스트 (2026-12-03, checkpoint-1, 진행 중)
- 착수: 기준선 회귀 → 인증/토큰 갱신 → B2B/B2C 시나리오 → 보안 → 캐시 → 마이그레이션 → 성능/UI → 문서


### checkpoint-2 (2026-12-03)
- 기준선 회귀: pytest 137/9/0, vitest 85/85, tsc·빌드·audit 0 통과
- B2B 통합 50/50 PASS(e2e_5f_b2b_scenario.py, 초기엔 스크립트 필드명 quantity·ordered·경로 오류 3건 수정)
- B2C 통합 30/30 PASS(e2e_5f_b2c_scenario.py — C14/C20은 테스트 설계 오류, 유형 변경 정상·시스템 카테고리 422 보호 확인)
- 보안 18/18 PASS(e2e_5f_security.py — SQLi/XSS/CORS/헤더 변조/비밀번호 해시/모듈 비활성/교차 차단)
- 토큰 자동 갱신 실브라우저: 만료 access→refresh 갱신→재시도 성공·데이터 렌더. 폐기 refresh→토큰 제거+로그인 이동. 무한 재시도 없음(StrictMode 이중 마운트로 dev에서 refresh 최대 2회 — 운영 단일 마운트에서는 1회, 공유 Promise 로직 정상)
- 인증 UI 실브라우저: 잘못된 비밀번호 오류 표시·차단, 정상 로그인 /app, 로그아웃 시 토큰+워크스페이스 제거+로그인 이동


### checkpoint-3 최종 (2026-12-03) — 3단계-5F 완료
- 캐시 키 전수 검사: B2B 3개 화면 홈 무효화 불일치 수정→tsc·vitest 85/85·빌드 재통과
- 마이그레이션: 단일 head, 빈 DB upgrade/downgrade/re-upgrade 성공, dev DB 무손상
- 성능 기준선(127.0.0.1 직접): 로그인 392ms(bcrypt), 목록 8-17ms — localhost DNS 지연(2초)은 PC 환경 이슈로 앱 무관 확인
- 페이지네이션 total/중복0, 한글 검색 정상
- STAGE_3_COMPLETION_REPORT.md 작성(4단계 준비 검토 포함) — 3단계 로컬 기준 완료 판정


## 4단계-1 공통 파일 관리 (2026-12-03, checkpoint-1, 진행 중)
- 착수: 설계 파악 → 모델/마이그레이션 → 스토리지 → API → 문서함 연결 → 테스트 → 검증 → 문서


---

## 4단계-1. 공통 파일 관리 및 안전한 업로드 시스템 (2026-12-03)

### 구현 범위
- **공통 파일 모델** `uploaded_files`: workspace_id 격리, uploader 추적, 원본명(표시용)/UUID 저장키 분리, MIME·확장자·크기·SHA-256·상태, 소프트 삭제. 복합 인덱스(ws+sha256, ws+created_at). Alembic `c4f1a2b3d4e5` — personal_documents.file_id FK를 SQLite batch mode로 추가.
- **저장소 추상화** `app/services/storage/`: StorageBackend 인터페이스(save/open_read/exists/delete/size) + LocalStorage 구현. 키는 `[A-Za-z0-9-]` UUID만 허용, resolve 후 루트 외부 차단, tmp→원자적 이동, 실패 시 임시 파일 정리. 환경변수 `STORAGE_BACKEND`/`STORAGE_LOCAL_PATH`/`UPLOAD_MAX_MB`(기본 20MB).
- **업로드 API** `POST /api/v1/files`: 확장자 화이트리스트(pdf/jpg/jpeg/png) → 청크 스트리밍 크기 계측(Content-Length 무관, 256KB 청크, 초과 즉시 중단 413) → 빈 파일 차단 → 시그니처 검증 → PDF EOF 마커·이미지 Pillow 디코딩 무결성 → 픽셀 폭탄 상한(1.2억 픽셀) → SHA-256 → 동일 워크스페이스 중복 시 기존 파일 재사용(duplicate=true, 메타데이터 중복 생성 없음) → 원자적 저장 → DB 등록(실패 시 저장 파일 삭제 보상) → 저장 상태 확인 후 응답.
- **조회 API**: 목록(검색 q·형식 ext·기간 from/to·페이지네이션), 상세. 응답에 storage_key·내부 경로 미포함.
- **다운로드/미리보기**: 인증 API만(공개 URL 없음). RFC 5987 한글 파일명, nosniff, private no-store, CSP `default-src 'none'`. 이미지 인라인 미리보기 지원. **PDF 미리보기는 미지원(다운로드만)** — 브라우저 PDF 뷰어의 JavaScript 실행·외부 링크 접근을 서버 정책으로 통제 불가.
- **삭제**: 논리 삭제. 개인 문서가 참조 중이면 409 차단(원본 증빙 보호 기반). 물리 파일은 유지(감사·복구 가능) — 참조 없는 삭제 파일의 물리 정리는 별도 보존 기간 정책 대상.
- **개인 문서함 연결**: PersonalDocCreate/Update에 file_id 추가. 동일 워크스페이스·미삭제·존재 파일만 연결(위반 시 403/422). 명시적 null로 연결 해제(파일 자체는 유지).
- **모듈**: `files` 모듈을 MODULE_REGISTRY에 추가(3개 워크스페이스 유형 공통). 쓰기는 MEMBER 이상(viewer 업로드·삭제 차단).
- **프론트엔드**: `src/api/files.ts` 타입·호출 구조 준비. apiFetch가 FormData 시 Content-Type을 자동 설정하지 않도록 수정(multipart boundary). 고급 파일 관리 UI는 4단계-6.

### 정합성 설계(파일시스템-DB 트랜잭션 불가 대응)
- 저장은 원자적(tmp→rename). DB 등록 실패 시 저장 파일 삭제 보상. 응답 전 저장소 존재 재확인.
- 고아 파일 가능 경로: 저장 성공 후 프로세스 강제 종료 등 — `uploaded_files`에 없는 저장소 파일은 보존 기간(예: 7일) 경과 후 정리 대상이나 **자동 정리 작업은 아직 구현하지 않음**(기존 사용자 파일 무단 삭제 금지 원칙에 따라 별도 승인 필요).

### 추가 라이브러리(최소 범위)
- `python-multipart` 0.0.21 — FastAPI multipart/form-data 업로드 처리 필수.
- `Pillow` 11.3.0 — 이미지 시그니처 이후 실제 디코딩 무결성 검증·픽셀 폭탄(압축 해제 메모리 공격) 차단.

### 검증 결과
- pytest **165 passed / 9 skipped(TiDB) / 0 failed** — 신규 test_files.py 28개 포함.
- 실서버 시나리오 `backend/e2e_41_files.py` **29/29 PASS**(업로드·SHA-256 무결성·한글 파일명·중복·격리·미리보기 정책·참조 보호·문서함 연결·기존 API 회귀).
- vitest 85/85, tsc·빌드 통과, oxlint 오류 0(기존 purity warning만), npm audit 0, pip check 정상.
- 마이그레이션: 단일 head, 별도 테스트 DB 적용·롤백·재적용 성공, 개발 DB 무손상.

### 미해결·미검증
- TiDB 실접속 동시성(동일 파일 동시 업로드 UNIQUE 충돌 경합) 미검증 — TiDB 환경에서 추가 검증 필요.
- viewer 권한 테스트는 pytest에서 역할 픽스처 미구성으로 실서버 모듈·역할 정책에 의존 — require_module("files", MEMBER) 구조로 차단 확인.
- 고아 파일 자동 정리 작업 미구현(정책만 문서화).
- 악성코드 검사 도구 미연결 — 파일 **형식 검증**만 수행하며 악성코드 검사 완료로 표시하지 않음.
- Render 배포 시 임시 파일시스템은 영구 저장 불가 — 상용 배포 전 외부 객체 저장소(S3 호환) 연결 필수(이번 작업에서 미구현·미연결).

### 4단계-2 OCR 준비 상태 조사 결과
- **Tesseract v5.4.0 설치 확인**: `C:\Program Files\Tesseract-OCR	esseract.exe` (PATH 미등록 — 연동 시 절대경로 또는 PATH 설정 필요).
- **언어팩: 영어(eng)만 존재 — 한국어 kor.traineddata 없음.** 4단계-2 시작 시 tessdata 디렉터리에 kor.traineddata 추가 필요(사용자 승인 후 설치).
- Python 연동 후보: `pytesseract`(Tesseract 래퍼, 사실상 표준) — 미설치, 4단계-2에서 도입 검토.
- PDF 텍스트 추출 후보: `pypdf`(순수 파이썬, 텍스트 레이어 추출), 스캔 PDF는 페이지를 이미지로 렌더링 후 OCR — `pdf2image`+poppler(외부 의존) 또는 `PyMuPDF`(자체 렌더링, 단일 패키지로 유리) 후보. 4단계-2에서 확정.
- 이미지 전처리: Pillow 보유 — 그레이스케일·대비 보정·리사이즈는 추가 의존 없이 가능.
- 제한 설정 방향(4단계-2에서 본격 적용): PDF 최대 20페이지·OCR 페이지당 타임아웃 30초·전체 작업 타임아웃 5분 권장. OCR은 웹 요청 스레드와 분리된 백그라운드 작업 큐로 처리하고 실패 시 uploaded_files.status를 failed로 표시·사용자에게 재시도 안내.


---

## 4단계-2 OCR 작업 체크포인트(진행 중)

- 상태: 완료(2026-12-03)


### 4단계-2 구현 내용
- **Tesseract 환경**: 시스템 설치 v5.4.0 재사용, 프로젝트 `backend/tessdata/`에서 언어팩 관리(시스템 전역 미변경). 표준 tessdata kor/eng 채택 — fast 버전은 금액 쉼표를 마침표로 오인식(6,500→6.500)하여 기각. configs 복사로 TSV 신뢰도 수집.
- **모델**: `ocr_jobs`(Alembic d5e2b3c4a6f7) — 상태(pending/processing/completed/partial/failed), 엔진·버전·언어·settings_key(엔진+버전+언어+전처리버전), 페이지별 결과 JSON(방식/문자수/신뢰도/경고/오류/소요), 재시도 횟수, 소요 시간. 파일 원본과 분리, LLM 재사용 설계.
- **엔진 추상화**: `app/services/ocr/engine.py` — subprocess 직접 제어(shell 미사용, 타임아웃, TSV 파싱 신뢰도). `ocr_available()`로 미설치 PC는 OCR만 503 명확 오류.
- **문서 처리**: `extract.py` — 텍스트 PDF 직접 추출(pdf_text, 신뢰도 null)/스캔 OCR/혼합 페이지별 자동 선택(30자 미만 시 OCR). EXIF 보정+grayscale 최소 전처리(작은 글자 손실 방지, 이진화 미적용). pypdfium2(Apache/BSD) 채택 — PyMuPDF AGPL 상용 충돌 회피.
- **작업 실행**: DB 상태 기반 + 인메모리 워커 스레드(동시 1). 서버 재시작 시 processing→interrupted 실패 복구, retry API. 테스트는 동기 pump로 격리(워커가 dev.db 미접촉).
- **중복 제어**: 동일 파일+동일 settings_key 완료본 재사용(reused), 실행 중 409, 언어/엔진버전/전처리 변경 시 재처리.
- **파일 보호**: OCR 참조(pending/processing/completed/partial) 파일 삭제 409.
- **API**: POST /ocr/files/{id}(202), GET /ocr/jobs, /jobs/{id}, /jobs/{id}/pages, POST /jobs/{id}/retry. viewer 쓰기 차단(MEMBER 이상), files 모듈 권한 재사용.

### 실측 OCR 품질(실제 Tesseract 실행, tests/fixtures/ocr/quality_check.json)
- 한국어 영수증 CER 2.4%(conf 89, 655ms) / 영어 0%(conf 91) / 한영혼합 4%(conf 88) / 기울기5도 6.4% / 저대비 2.1%
- 정확 항목: 금액 6,500·사업자번호 123-45-67890 일치. **날짜 2026-12-15가 20226-12-15로 오인식(여분 숫자) — 렌더링 글꼴 간격 영향, 후속 개선 과제**
- 90도 회전 문서는 CER 100% 실패 — 회전 보정(OSD) 미구현, 후속 과제. 문자 없는 이미지는 no_text 경고 정상
- OCR 신뢰도는 실제 정답률이 아닌 엔진 추정치 — 업무 자동 등록 근거로 사용 금지 원칙 유지


---

## 4단계-3 LLM 문서 분석 체크포인트(2026-12-03, 진행 중)

- 상태: 기반 구현 중 — 세션 한계로 중단, 다음 세션에서 재개 필요

### 완료된 것(검증됨)
1. LLM Provider 추상화 `app/services/llm/base.py` — BaseLLMProvider/LLMResult/get_provider/check_budget, PROMPT_VERSION pv1, SCHEMA_VERSION sv1, 외부 Provider는 external_enabled+키+예산>0 모두 필요 시에만(기본 차단)
2. 규칙 기반 Provider `app/services/llm/rules.py` — 유형 분류 9종(receipt/purchase_order/statement/quote/tax_invoice/receiving_report/contract/general/unknown, 미분류 임의 분류 금지), 금액/날짜/사업자번호/문서번호 추출+근거, 날짜 유효성 검증(20226→null+경고, 자동 수정 금지), 공급가+부가세≠합계 불일치 경고(자동 수정 금지), 프롬프트 인젝션 패턴 감지·기록만, 근거 원문 존재 검증, is_real_llm=False. 동작 검증 완료
3. Mock Provider `app/services/llm/mock.py` — 테스트용, is_real_llm=False 명시
4. config LLM 환경변수 11개 추가(llm_provider=rules 기본, external=false, budget=0)
5. 모델 `app/db/models/analysis.py` AiAnalysis + 마이그레이션 e6f3a4b5c7d8 — 개발 DB 적용 완료, import ok
6. osd.traineddata는 4-2에서 이미 tessdata에 복사되어 있음(회전 보정 준비물 존재)

### 다음 세션에서 이어서 할 것(순서)
1. 분석 서비스 `app/services/analysis.py` — request_analysis(analysis_key 재사용/진행중409), process(동기/워커 재사용, ocr_jobs 결과 입력, completed/partial만 분석, OCR 실패·interrupted 제외), OCR 작업 구조 최대 재사용. 상태 pending/processing/completed/review/failed
2. API `app/api/v1/analysis.py` — POST /analysis/ocr-jobs/{ocr_job_id}(202), GET /analysis/jobs, /{id}, POST /{id}/retry, GET /analysis/provider/status. 라우터 등록. 권한은 files 모듈과 동일(MEMBER 쓰기)
3. OCR 회전 보정 — extract.py의 ocr_image에서 conf 낮거나 텍스트 없을 때 OSD(psm 0) 1회 시도 후 회전 재OCR(불확실 시 검토 필요 상태), 원본 불변. 개선 전후 quality_check 비교
4. 파일 삭제 보호에 ai_analyses 참조 추가(files.py _referenced)
5. pip-audit 설치 승인 요청 후 백엔드 취약점 검사(4-2 미수행분)
6. pytest tests/test_analysis.py — 규칙 기반 분류/추출/날짜오류/금액불일치/인젝션/중복재사용/격리/비용차단 등
7. 실서버 e2e_43_analysis.py (Mock/규칙 사용 명시 — 실제 LLM 검증 아님)
8. LLM_PROVIDER_REVIEW.md — Gemini/OpenAI/Ollama 비교(공식 문서 출처+확인 날짜), 추천. 현재 PC ollama 설치 여부 읽기 전용 점검
9. 문서 6종+OCR_SETUP_GUIDE 갱신, 회귀(pytest/vitest/tsc/build), 완료 보고
10. 주의: 실제 LLM 연결은 사용자 별도 승인 필요 — 이번 단계 승인 범위는 규칙/Mock 기반 기반 구축까지

---

## 4단계-3 LLM 문서 분석 및 유형 자동 분류 완료(2026-12-03)

### 구현 완료
- `app/services/analysis.py`: OCR completed/partial 연결, analysis_key 재사용, 동일 파일 활성 분석 409, pending→processing 원자적 선점, 실패 retry 원자 전이, 서버 재시작 interrupted 복구, 로컬 인메모리 워커.
- `app/services/analysis_schema.py`: sv1 스키마 검증, 누락 null 유지, 알 수 없는 필드 제거, null이 아닌 값의 OCR 원문 근거 검증, 근거 불일치 값 차단+warning+review.
- `app/api/v1/analysis.py` 및 OpenAPI/프론트엔드 타입: 요청·목록·상세·결과·retry·Provider 상태 API.
- 규칙 Provider 보강: OCR 공백 삽입(`영 수 증`, `합 계 금 액`)을 분류/키워드 비교에서만 공백 제거 보정, 원문 evidence는 원문 유지. 영문 supply 키워드 추가.
- OCR 회전 보정: EXIF 유지 + Tesseract OSD + 실패 시 제한 후보 비교. 원본 파일 불변, `PREPROCESS_VERSION=pp2`, 회전 메타데이터 저장.
- 파일 참조 보호: AI 분석 참조 파일 삭제 차단, 프로세스 내 파일 단위 잠금으로 삭제/분석 경합 직렬화. 다중 인스턴스/TiDB는 미검증 유지.
- 보안 정책: 외부 LLM 기본 차단, 예산 0원, 입력/출력 토큰 상한, Mock/rules는 `is_real_llm=False`, 실제 LLM 성공으로 표시하지 않음.

### 검증 결과
- backend pytest **208 passed / 9 skipped(TiDB) / 0 failed**
- frontend vitest **85/85**, tsc+build 통과, oxlint 오류 0(기존 경고), npm audit 0
- 실서버 `e2e_43_analysis.py` **33/33 PASS** — 실제 Tesseract OCR + rules Provider. 실제 LLM 추론 아님
- 기존 회귀: 파일 29/29, B2B 50/50, 보안 18/18. B2C 30/30(스크립트 기대값 오류 2건 정정 후 재실행 통과)
- migration: 단일 head `e6f3a4b5c7d8`, 별도 테스트 DB upgrade/downgrade/re-upgrade 성공, 개발 DB 미삭제
- OCR 회전 실측: 신규 90/180/270 fixture CER 약 1.0→0.0238, 사업자번호·금액 복구, 시간 1.65~3.0배 증가. 기존 날짜 오인식은 남아 분석 단계 review로 방어
- pip check 정상. pip-audit은 Pillow 59 + pypdf 67 + python-multipart 6 + pip 6 = 138건 확인. 업그레이드 미적용, 사용자 승인 필요 사항으로 문서화

### 발견·수정한 오류
- OCR 공백 삽입으로 규칙 기반 receipt 분류/금액 키워드 인식 실패 가능성 — 비교용 compact 문자열로 수정
- 영문 `supply` 공급가액 키워드 누락으로 금액 불일치 경고 미발생 — 키워드 추가
- 분석/삭제 경합 가능성 — 프로세스 내 파일 단위 잠금 추가
- B2C e2e 스크립트 오류 2건 — 유형 변경 시 분류 미동반, 존재하지 않는 DELETE 호출. 앱 버그가 아니라 스크립트 설계 오류로 확인하고 정정

### 문서 갱신
- `LLM_PROVIDER_REVIEW.md` 신규 작성: Gemini/OpenAI/Ollama/Qwen/Gemma/Render 비교, 확인 날짜와 공식 출처 기록
- `API_SPEC.md`, `ARCHITECTURE.md`, `DATABASE_ERD.md`, `OCR_SETUP_GUIDE.md`, `DEVELOPMENT_ROADMAP.md`, `TEST_REPORT.md` 갱신
- 4단계-4 준비 상태 문서화: `document_types.field_mapping` 입력으로 sv1 extracted 사용 가능, `target_registry` 실제 연결/자동 등록은 미구현·승인 필요

### 미해결·사용자 결정 필요
- 실제 LLM Provider 미선정·미연결. 추천 첫 후보는 Ollama + qwen3:4b(로컬/Apache 2.0/약 2.5GB)이나 현재 PC 여유 RAM 약 4GB·VRAM 2GB로 성능 검증 필요
- 취약점 해결을 위한 Pillow/python-multipart/pypdf/pip 업그레이드 또는 pypdf 제거 승인 필요
- TiDB·다중 인스턴스 동시성 검증은 계속 미완료


---

## 4단계-3B 백엔드 취약점 해결(2026-12-07)

- Pillow 11.3.0→13.0.0, pypdf 5.9.0→7.3.0, python-multipart 0.0.21→0.0.34, pip 25.0.1→26.3 (가상환경만)
- pip-audit: 138건 → **0건(No known vulnerabilities found)** — backend/pip-audit-after.json
- 회귀: pytest 208 passed/9 skipped/0 failed(업그레이드 전 기준선과 동일), requirements.txt 핀 갱신
- 상세: docs/SECURITY_DEPENDENCY_REPORT.md

---

## 2026-12-03 — 4단계-3B/3C: 보안 취약점 해결 + 실제 로컬 LLM 연동

### 4단계-3B 의존성 취약점 해결(완료)
- pip-audit 기준 138건 → **0건** (상세: `SECURITY_DEPENDENCY_REPORT.md`)
- Pillow 11.3.0→13.0.0, pypdf 5.9.0→7.3.0, python-multipart 0.0.21→0.0.34, pip 25.0.1→26.3
- 회귀: backend pytest 208 passed / 9 skipped / 0 failed(기준선과 동일)
- 스모크: Pillow 13 이미지 처리, pypdf 7 import 정상

### 4단계-3C Ollama 로컬 LLM 연동(완료)
- Ollama 0.40.21 사용자 영역 설치(`%LOCALAPPDATA%\Programs\Ollama`), qwen3:4b(약 2.5GB) 다운로드
- `OllamaProvider` 구현 — `/api/chat`의 `think:false` 필수(qwen3는 `/no_think` 프롬프트 지시가 무시됨을 실측 확인), JSON 모드+temperature 0
- 외부 Provider(openai 등)는 여전히 차단 — ollama 도입이 외부 보안 정책을 열지 않음을 테스트로 검증
- 실제 OCR 텍스트 3종 실추론 벤치마크(`llm_bench_result.json`):
  - 문서 유형 분류 3/3 정확, 사업자번호 정확 추출
  - 모델이 무효 날짜(20226)를 스스로 경고 — 규칙 엔진이 못 하는 의미적 오류 감지 확인
  - 한계: 문서당 88~109초(저메모리 CPU), 소형 모델 산수 오류(합계 6501) — 스키마 검증 계층이 방어
  - 상세: `LLM_BENCHMARK_REPORT.md`, 설정: `LLM_SETUP_GUIDE.md`
- 실서버 통합 검증: `backend/e2e_43c_ollama.py`(LLM_PROVIDER=ollama 실서버 기준)

### 4단계-3C 검증 중 발견·수정한 결함
- ollama Provider 등록 누락(외부 게이트 오진) 수정 — 로컬/외부 구분 정확화
- 근거 형식 정규화 추가(문자열 → {"raw": ...}) — sv1 스키마와 정합
- 실서버 통합 검증 17/17 PASS(e2e_43c_ollama.py)

### 4단계-3B/3C 최종 상태(2026-12-03)
- backend pytest 212/9/0, frontend 85/85, tsc·build 통과, e2e 17/17, pip-audit 0건
- 결정적 테스트 격리: conftest에서 LLM_PROVIDER=rules 고정 — 개발 .env(ollama)와 분리
- **4단계-3 전체(3A+3B+3C) 완료** — 다음은 사용자 승인 후 4단계-4

---

## 4단계-4 체크포인트(진행 중) — 문서 유형별 데이터 매핑 및 검증

시작: 4단계-3 완료 상태(212/9/0, e2e 17/17)에서 착수 승인됨.

### 완료된 조사
- ERD: document_types(id/code UK/name/extraction_schema/target_module_code/field_mapping), target_registry는 코드 상수 화이트리스트로 설계됨
- 기존 모델 확인: Customer(relation: customer/supplier/both, NULL=레거시), Product(sku ws-unique, track_inventory), Purchase(draft→ordered→partially_received→received, PurchaseItem.received_qty 부분입고), Expense(category_id/expense_date/amount/payee/customer_id), PersonalAccount(cash/bank/card, is_active), PersonalCategory(income/expense, is_system), PersonalTransaction

### 구현 계획(순서)
1. document_types + mapping_jobs 모델 + 마이그레이션(기존 head e6f3a4b5c7d8 다음)
2. target_registry 코드 화이트리스트(b2b_expense/b2b_purchase_draft/b2b_sale_quote_draft/b2b_purchase_receipt_candidate/b2c_transaction/b2c_document)
3. 매핑 서비스: 거래처/상품 매칭(5단계 우선순위), 계좌/카테고리 후보, 매입매출 방향, 금액 서버 검증, 중복 검사
4. API /mapping — 조회/요청/재매핑 중심, 실제 업무 등록 없음
5. pytest + e2e + 회귀 + 문서

### 세션 재개 시 주의
- 실제 업무 데이터(거래처/상품/매출/매입/재고/수금/계좌/가계부) 생성·변경 절대 금지 — 매핑은 후보 데이터만 생성
- LLM 재호출 금지 — 매핑은 서버 결정적 규칙으로만

### 4단계-4 체크포인트 2(진행 중)

**완료**:
- `document_types`+`mapping_jobs` 모델, 마이그레이션 `f7a4b5c6d8e9`(단일 head, dev.db 백업 dev.db.bak_44)
- target_registry 화이트리스트 6종(b2b_expense/b2b_purchase_draft/b2b_sale_quote_draft/b2b_purchase_receipt_candidate/b2c_transaction/b2c_document) — 기업 문서함 등 미구현 업무는 미등록
- 매처: 거래처(5단계 우선순위·역할 검증·충돌 시 review·자동생성 없음), 상품(코드/이름 충돌 처리·비활성 차단), 계좌(복수 카드 선택 필요·비활성 제외), 카테고리(키워드 추천·유형 불일치 제외)
- validators: Decimal 서버 금액 검증(수량×단가·합계·공급가+부가세, 20226 날짜 수정 금지), direction(발행/수신 근거, 불명 시 unknown), dedup(확정/유사 중복 구분)
- service.py 오케스트레이션 + API /mapping 6종(요청/목록/상세/대상/문서유형/후보) + 라우터 등록
- pytest tests/test_mapping.py — 39개 중 38개 통과 확인(수정 중 1개)

**남은 작업**: B2B/B2C e2e 스크립트, 실제 LLM 연동 검증(저장 결과 재사용 중심), DOCUMENT_MAPPING_GUIDE.md, API_SPEC/ERD/ARCHITECTURE 갱신, 프론트 타입, 전체 회귀, 완료 보고
**재개 시 주의**: 원본 분석 덮어쓰기 금지·업무 데이터 생성 금지 원칙 유지. validated≠승인

### 4단계-4 체크포인트 3 — 구현·검증 완료(회귀 대기)

**완료된 검증**
- pytest test_mapping.py 39/39 PASS
- 실서버 e2e_44_mapping.py 32/32 PASS(LLM_PROVIDER=ollama 실추론 결과 사용 — 사업자번호 매칭, 복수 카드 미선택, 교차 ws 차단, 업무 데이터 미변경)
- 마이그레이션 적용/롤백/재적용 임시 DB 검증, 단일 head f7a4b5c6d8e9
- frontend tsc PASS, vitest 85/85, npm audit 0건, oxlint는 기존 파일 2건 경고(SalesPage/PurchasesPage Date 렌더 — 이번 변경 무관)
- pip check OK, pip-audit 0건 유지
- 문서: DOCUMENT_MAPPING_GUIDE.md 신규, DATABASE_ERD/API_SPEC/ARCHITECTURE/DEVELOPMENT_ROADMAP 갱신
- 발견·수정 오류: 신규 마이그레이션 TimestampMixin 컬럼 누락(deleted_at) — 빈 신규 테이블만 재적용해 정정

**남은 것**: 전체 회귀(pytest 전체) 확인 후 완료 보고

### 4단계-4 완료(2026-12-07)
- 최종 회귀: backend 251/9/0, frontend 85/85, e2e 32/32, pip-audit·npm audit 0건
- TiDB 미검증 9개·다중 인스턴스 동시성은 기존과 동일하게 미완료 기록 유지(SQLite 환경)
- **4단계-4 완료 — 4단계-5(사용자 검토·승인·DB 등록)는 사용자 승인 대기**

---

## 4단계-5 체크포인트(진행 중) — 사용자 검토·승인·등록

시작: 4단계-4 완료 상태(251/9/0, 매핑 e2e 32/32)에서 착수 승인됨. head f7a4b5c6d8e9.

### 구현 계획
1. review_jobs 모델(버전 관리·수정 이력·승인·등록 정보·멱등키) + 마이그레이션
2. 검토 서비스(수정 허용 필드 제한·낙관적 잠금·재검증)
3. 등록 어댑터 6종(기존 업무 서비스 재사용·원자적 상태 전이·중복 방지)
4. API /reviews + 영향 미리보기
5. pytest + e2e + 회귀 + 문서

### 세션 재개 시 주의
- 기존 서비스 commit 구조 먼저 확인 후 트랜잭션 경계 설계
- 실제 업무 서비스 검증 우회 금지, validated≠승인, 승인≠등록

---

## 4단계-5 체크포인트(진행 중·세션 경계) — 2026-12-07

### 완료된 구현(이번 세션)
- `review_jobs` 모델(`app/db/models/review.py`) + 마이그레이션 `a8b5c6d7e9f0`(단일 head, dev.db 적용 완료, dev.db.bak_45 백업)
- 검토 서비스(`app/services/review/service.py`): request_review(매핑당 1건 재사용), edit_review(허용 필드 제한·금지 키 차단·낙관적 잠금·수정 이력·승인 무효화), revalidate(최신 DB 기준·비활성화/잔여수량/참조 무결성), approve/reject/reopen, impact_preview
- 등록 어댑터(`app/services/review/adapters.py`): 6종 고정 레지스트리. **핵심 설계 — defer_commit 컨텍스트가 도메인 서비스의 내부 commit을 flush로 대체해 상태전이+업무등록+결과연결+감사를 단일 커밋으로 묶음**. approved→registering 원자적 상태 전이로 동시 등록 차단, 멱등키 충돌 감지, 실패 시 register_failed 기록(별도 트랜잭션)
- API(`/reviews` 10개 엔드포인트, openapi 확인): 생성/목록/상세(원본+미리보기 포함)/수정/재검증/승인/반려/재개/등록/결과조회. 승인·등록은 TARGET_MODULE 매핑으로 대상 업무 모듈 쓰기 권한+활성 최신 검증(_check_target_write)
- tests/test_reviews.py 20여 건 작성

### 다음 세션에서 즉시 할 일(순서대로)
1. `pytest tests/test_reviews.py -q` 결과 확인(백그라운드 실행 중이었음) — 실패 수정
2. B2B 입고 등록 테스트 누락분 보강(잔여수량·초과입고·두 단계 입고)
3. 실서버 e2e 스크립트(e2e_45_review.py) — B2B/B2C/실패·보안 시나리오
4. 전체 회귀(251+신규), 마이그레이션 롤백·재적용 검증, pip-audit/npm audit
5. 문서: DOCUMENT_APPROVAL_GUIDE.md 신규 + TEST_REPORT/ERD/API_SPEC/ARCHITECTURE/ROADMAP 갱신
6. 프론트엔드 타입 준비(4단계-6 대비 최소) + oxlint 기존 경고 2건 검토
7. 완료 보고 후 백엔드/프론트엔드 실행·승인 대기

### 주의사항
- smoke45.py는 임시 파일 — 삭제 가능
- MappingJob에 attempt 필드 없음(테스트에서 제거함)
- Membership은 app.db.models.core.workspace에 있음. User 필드는 display_name
- AiAnalysis 필드: analysis_key/doc_type/extracted/evidence. UploadedFile: storage_key/extension/status='ready'
- Product에 stock_qty 있는지 확인 필요(테스트에서 사용 — 없으면 inventory 테이블 구조일 수 있음. 실패 시 확인)
- defer_commit은 인스턴트 속성 섀도잉(object.__setattr__) — 스레드 안전(세션은 요청별)

### 체크포인트 갱신(테스트 1차 결과)
- tests/test_reviews.py: 21 passed / 4 failed — 핵심 원자성·멱등·잔액 정합성 테스트 다수 통과
- 픽스처 수정 내역: MappingJob은 requester_id/mapping_key/validation/duplicates 필수. Product에 stock_qty 없음(InventoryMovement 별도). ExpenseCategory에 is_active 없음
- 다음 세션: FAILED 4건 식별·수정 → 입고 시나리오 보강 → e2e → 회귀 → 문서(DEVELOPMENT_LOG 체크포인트 상단 참조)


---

## 4단계-5 진행 기록(재개 세션) — 2026-12-07

### 실패 테스트 4건 원인 분석·수정
1. viewer 토큰: create_access_token 시그니처(token_version 필수) — 테스트 픽스처 문제. 수정 후 실제 viewer 승인 차단(403) 검증 완료
2. b2c_document: registry 필수 필드 file_id — 서버가 원본 파일을 자동 연결하므로 사용자 필수 입력이 아님(설계 정정)
3. 매입/매출 doc_no: 업무 서비스 자동 채번 — 동일하게 서버 채번 필드로 정정
4. supply/tax/total_amount: 품목 기반 대상은 업무 서비스가 서버 재계산 — AI·사용자 금액 미신뢰 원칙에 따라 필수 입력 제외(검증은 유지, 승인 시 서버 계산 적용)
   → 실제 업무 로직 결함이 아니라 "서버 채번·재계산 필드"의 필수 입력 분류 정정. 검증 정책 약화 없음

### 입고 시나리오 테스트 8건 추가(33/33 통과)
- 100개 발주 → 40+60 2단계 입고 → 재고 100·입고 완료 상태·누적 수량 정확
- 초과 입고 승인 차단(잔여 60인데 70), 취소 발주 차단
- 승인 후 잔여 수량 변경 시 등록 직전 재검증 차단 — 이중 입고 없음
- 동일 승인 재등록 시 재고 이중 증가 없음(멱등)
- 감사 저장 실패 시 입고 기록·재고·누적 수량 전체 롤백, registering 잔류 없이 register_failed
- 실패 후 재시도 정상 등록(한 번만 반영)
- 타 워크스페이스 발주 참조 차단

### 검증 결과(재개 세션)
- tests/test_reviews.py: 33/33 통과
- 전체 회귀: 283 passed / 9 skipped / 1 failed — 실패는 test_real_inference_simple_json(LLM_SERVER_ERROR). e2e 실서버가 동시에 Ollama를 사용하며 발생한 부하성 오류로 추정, 격리 재실행 예정
- 마이그레이션 롤백·재적용 별도 DB 검증 + TimestampMixin 컬럼 일치 확인
- frontend: tsc 통과, build 통과, npm audit 0건
- oxlint: 기존 지적 2건(SalesPage/PurchasesPage의 렌더 중 Date 호출)을 useState lazy initializer로 안전하게 수정·해소. 나머지 경고(ui.tsx fast-refresh, HomePage·SchedulesPage Date, CategoriesPage static-components)는 사전 존재하며 안전한 최소 수정 범위를 벗어나 유지(문서화)
- DOCUMENT_APPROVAL_GUIDE.md 작성
- 프론트엔드 타입·API 준비: src/api/reviews.ts(4단계-6 연동용, 캐시 무효화 키 포함)

---

## 4단계-5 완료 (사용자 검토·수정·승인 및 실제 업무 데이터 등록)

**완료 일시**: 이전 체크포인트 이어서 최종 검증 완료

### 최종 검증 결과
- pytest reviews 33/33 PASS(입고 시나리오 포함: 초기 0→발주 100→확정→입고 40/60→재고 100·완료 상태·초과 차단)
- 전체 회귀 283 passed / 9 skipped / 1 failed — 실패 1건(test_real_inference_simple_json)은 격리 재실행 통과,
  실서버 e2e 동시 실행 중 Ollama 부하 경합이 원인(코드 결함 아님)
- 실서버 e2e_45_review.py(rules Provider) 41/41 PASS
- 실서버 e2e_45_llm.py(실제 qwen3:4b 신규 추론) 11/11 PASS — 잔액 993,500 정확
- 프론트엔드: tsc 통과·vitest 85/85·빌드 성공. oxlint 지적 2건(SalesPage/PurchasesPage impure Date) lazy initializer로 해소
- pip-audit 0건·npm audit 0건·pip check 이상 없음
- 마이그레이션 a8b5c6d7e9f0 롤백·재적용 별도 DB 검증 완료

### e2e 과정에서 수정한 사항
1. e2e 스크립트 필드명 오류(balance→initial_balance, 재고 키 quantity) — 스크립트 문제, 제품 결함 아님
2. review service: 검증 실패(failed) 매핑도 검토 생성 허용 — 검증 실패를 사용자 수정으로 구제하는 것이 검토의 존재 이유.
   대상이 없는(None) 경우만 차단. 실제 설계 개선
3. 한글 embedded-TTF PDF는 pypdfium2 추출 시 CID 깨짐 → 검증된 픽스처 receipt_kr.png + 영문 표준 폰트 PDF 사용

### 미검증 잔여 항목
- TiDB 동시성·다중 인스턴스 검증(로컬 SQLite 기준으로만 검증 — 이전 단계와 동일하게 미완료 유지)
- 4단계-6 프론트엔드 연동(사용자 승인 대기)

---

## 4단계-6 체크포인트 1 (AI 문서 자동화 프론트엔드 — 6A 부분 구현, 세션 자원 소진으로 중단)

**기록 시점**: 4단계-6 착수 승인 후 첫 세션 종료 시점

### 완료된 작업
1. **회귀 실패 1건 원인 분석 및 테스트 분리(항목 2)**:
   - 원인: Ollama 단일 인스턴스는 추론을 직렬화 — 전체 회귀 중 실제 추론 테스트(약 90~110초)가
     동시 실행 중이던 실서버 e2e의 Ollama 요청과 경합해 타임아웃. 저사양 PC에서 qwen3:4b가 CPU를 포화.
   - 조치: pytest.ini에 `real_llm` 마커 등록 + 기본 실행 `-m "not real_llm"` 제외.
     test_llm_ollama.py의 실제 추론 테스트 2건에 `@pytest.mark.real_llm` 적용.
   - 실제 LLM 통합은 별도 실행: `pytest -m real_llm`(서버 미사용 시간대 단독 실행 필요).
   - 타임아웃 과도 증가·테스트 삭제 없음. 회귀 검증은 아직 미완료(아래 미완료 참조).
2. **API 계약 오류 수정(항목 31 허용 범위)**: frontend/src/api의 files.ts·ocr.ts·analysis.ts·mapping.ts가
   `/api/v1` 접두사 없는 경로를 사용(apiFetch는 baseURL만 결합, 자동 접두사 없음) — 브라우저에서 한 번도
   호출된 적 없어 미발견이던 오류. 전체 경로에 접두사 추가. reviews.ts·b2b.ts·personal.ts는 원래 정상.
3. **4단계-6A 핵심 화면 구현**: `src/pages/AiDocumentsPage.tsx` 신규(약 430줄) —
   - 처리 현황 탭: 파일·OCR·분석·검토 상태별 실제 API total 집계(페이지 건수 아님),
     Provider 상태 카드(ollama/rules/mock 실제 구분 표시, 미사용 시 ERP 정상 동작 안내)
   - 업로드 탭: 드래그 앤 드롭·파일 선택, PDF/JPG/JPEG/PNG·20MB 검증, 순차 업로드(요청당 1개),
     가짜 진행률 없이 상태만 표시, 중복 파일 재사용 안내, 실패 재시도, viewer 차단 안내
   - 파일 관리 탭: 검색·형식 필터·페이지네이션(서버 측), fetch+blob 인증 다운로드(공개 URL 미사용),
     이미지 미리보기(blob URL 정리), PDF 미리보기 미지원 명시 안내, 삭제 시 참조 보호 오류 표시
   - App.tsx 라우트 연결, menus.ts의 ai-documents upcoming 해제
4. **메뉴 테스트 갱신**: menus.test.ts·AppLayout.test.tsx — AI 문서 분석은 구현됨/AI 업무 비서만 upcoming.

### 검증 상태
- frontend tsc: 통과
- frontend vitest: 84/85(1 failed) — 마지막 실패 1건의 상세 미확인 상태로 중단.
  추정: AppLayout.test.tsx의 비서 배지 검증 수정이 불완전할 가능성. 다음 세션 최우선 확인.
- backend 회귀(real_llm 제외): regression46.txt가 비어 있음 — 백그라운드 실행 미완료 또는 출력 미기록.
  다음 세션에서 `cd backend && .venv/Scripts/python.exe -m pytest tests/ -q` 재실행 필요.
- 실서버 브라우저 확인: 미실시

### 다음 세션 재개 순서
1. vitest 실패 1건 확인·수정 → 85+ 통과 확인(신규 AiDocumentsPage 테스트 추가는 6A 마무리 시)
2. backend 전체 회귀(real_llm 제외) 실행 + `pytest -m real_llm` 별도 실행 결과 기록(TEST_REPORT 갱신)
3. 실서버에서 AiDocumentsPage 동작 확인(업로드→파일 목록→다운로드·미리보기·삭제)
4. 6B: OCR·분석 진행 화면(분석 시작 흐름, polling 간격·종료, 상태 복원)
5. 6C: 매핑·검토·수정 화면 / 6D: 승인·등록·캐시 연동 / 6E: 통합 검증
6. 문서: AI_DOCUMENT_UI_GUIDE.md 등은 전체 완료 시 작성

### 주의 사항
- AiDocumentsPage의 업로드 순차 처리 로직(runUploads)은 동작 검증 전 — 실서버 확인 필요
- reviews.ts의 invalidateKeysForTarget 헬퍼는 6D에서 사용 예정
- 서버는 ollama 모드로 실행 중(127.0.0.1:8000), 프론트엔드 localhost:5173 실행 중

---

## 4단계-6 체크포인트 2(2026-12-07) — 6A~6D 핵심 구현 및 실제 브라우저 B2C 흐름 검증

### 실제 파일 상태
- 프론트엔드: `src/pages/AiDocumentsPage.tsx`, `src/pages/ai/AnalysisTab.tsx`, `src/pages/ai/ReviewCenter.tsx`, `src/pages/ai/ReviewCenter.test.tsx`, `src/components/ui.tsx`, `src/api/files.ts`, `src/api/ocr.ts`, `src/api/analysis.ts`, `src/api/mapping.ts`, `src/api/reviews.ts`, `src/App.tsx`, `src/lib/menus.ts`
- 백엔드: `app/api/v1/reviews.py`, `app/services/review/service.py`, `app/services/review/adapters.py`, `app/services/mapping/registry.py`
- 신규 문서: `docs/AI_DOCUMENT_UI_GUIDE.md`

### 완료·검증
1. 기존 vitest 실패 1건 해결 — 실제 구현에서는 AI 문서 분석 메뉴가 구현됐고 AI 업무 비서만 준비 중이므로 과거 테스트 기대값을 현재 접근제어 기준에 맞게 갱신. 권한 기준 약화 없음.
2. OCR·분석·매핑·검토 API 경로 `/api/v1` 계약 확인 및 화면 연동.
3. 실제 브라우저 B2C 전체 흐름 검증:
   - receipt_kr.png 업로드(중복 재업로드는 id 70 재사용·duplicate=true)
   - 실제 Tesseract OCR 완료, 실제 Ollama qwen3:4b 분석 완료(입력 583/출력 477 토큰, 비용 0원)
   - OCR 날짜 오인식 `20226-12-15`를 AI/서버가 임의 수정하지 않고 차단 — 안전 동작 확인
   - 매핑은 날짜 필수값 누락으로 failed였으나 target 존재 시 검토 생성으로 사용자 수정 가능하도록 프론트엔드 재개 흐름 수정
   - 사용자 검토에서 2026-12-15·AI검증계좌·식비 선택, 수정 사유와 이력 저장, 최신 서버 검증 통과
   - 승인만으로 거래 0건·잔액 1,000,000원 유지 확인
   - 명시적 실제 등록 후 personal_transaction id 34 생성, 잔액 993,500원 확인
   - 동일 멱등키 재시도는 중복 거래 없이 기존 결과 반환, 다른 키는 409 IDEMPOTENCY_CONFLICT
   - 개인 홈 자산 993,500원·식비 6,500원 거래 즉시 반영, 등록된 업무 화면 링크 확인
4. 인증 파일 미리보기 오류 수정 — 수동 fetch에 X-Workspace-Id 누락으로 422가 발생했으며 헤더 추가 후 PNG 200/image/png 및 브라우저 Blob 렌더링 확인.
5. 문서 `AI_DOCUMENT_UI_GUIDE.md` 신규 작성.

### 발견·수정한 실제 오류
- `reviews.py` 상세 응답의 `analysis.extracted_fields` 참조 오류를 실제 모델 필드 `extracted` 기준으로 정정(실행 서버 재시작 후 200 확인).
- 검토 화면 품목 수량 키를 서버 검증 표준 `quantity`로 정정(기존 qty 입력은 어댑터 호환 유지).
- 매핑 failed 시 화면이 빈 카드/진행 불가처럼 보이던 문제 — target_code가 있는 실패 매핑은 검토 생성까지 안전하게 연결하고 실패 원인·재시도 안내 표시.
- 매입·매출 방향 select가 사용자 draft 변경을 반영하지 않던 문제 수정.
- AI 처리 상태 배지의 영문 raw 상태를 한국어 상태로 표시.
- 신규 금액 수정 테스트는 전체 병렬 실행 시 입력 방식 때문에만 시간 초과가 발생해 동일 검증 범위를 유지한 채 입력 이벤트 방식을 안정화.

### 최종 회귀(실행 완료분)
- backend 결정적 전체 회귀: **283 passed / 9 skipped / 2 deselected** (480.72초). deselected 2건은 real_llm 마커로 분리된 실제 LLM 테스트.
- frontend vitest: **10 files / 88 tests 모두 통과**
- frontend build: 통과(500kB chunk 크기 경고만 존재)
- oxlint: 오류 없음, 기존·신규 React 경고 다수 기록(기능 실패 아님)
- pip check: No broken requirements
- pip-audit: 0건
- npm audit --omit=dev: 0건
- 실제 LLM `pytest -m real_llm`: **2 passed / 292 deselected**(130.56초)

### 미완료·미검증
- B2B 브라우저 기반 6종 등록 시나리오(경비·매입·매출·입고)는 이번 세션에서 미완료. 다만 4단계-5 백엔드/e2e에서 등록 대상 6종과 입고 40+60·재고 100 정합성은 검증됨.
- 카드 지출 및 개인 문서함의 실제 브라우저 시나리오 미완료.
- viewer 역할·교차 워크스페이스 UI 브라우저 시나리오는 백엔드 테스트로만 검증됨.
- 해상도별/실제 모바일 기기 검증 미완료. 브라우저 미리보기의 좁은 폭 렌더링은 확인했으나 실기기 검증 아님.
- TiDB 9건·다중 인스턴스 동시성 검증은 기존과 동일하게 미완료 유지.

### 다음 세션 재개 순서
1. `pytest -m real_llm` 결과 확인·기록
2. B2B 테스트 워크스페이스 준비 후 브라우저 6종 등록 시나리오 진행
3. 카드 지출·개인 문서함 브라우저 검증
4. viewer·교차 워크스페이스·직접 URL 접근 UI 검증
5. 반응형 해상도 검증 및 접근성 점검
6. SCREEN_DESIGN/API_SPEC/ARCHITECTURE/ROADMAP/DOCUMENT_APPROVAL_GUIDE 상세 갱신 후 최종 완료 판단


---

## 4단계-6E 체크포인트 3(2026-12-07 심야) — 집 PC 환경 복구 및 잔여 브라우저 검증 완료

### 환경 복구·성능
- 프로젝트는 USB 경로 `D:\projects\ai-erp-platform`에서 보존됐다. `.git`은 만들지 않았고 `backend/dev.db`, `backend/storage`, `.env`를 유지했다.
- 백엔드 venv: `C:\Users\tjdrm\venvs\ai-erp-platform-backend\Scripts\python.exe`
- Tesseract 5.4.0 portable을 `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe`에 복구하고 `backend/.env`의 `TESSERACT_CMD`를 갱신했다. 한/영 fixture OCR과 회전 OSD 검증을 통과했다.
- Ollama v0.40.21 + qwen3:4b 동작 확인. 벤치마크 중 `ollama ps`는 100% GPU, RTX 4060 사용률 99%, VRAM 약 6.1GB였다.
- 집 PC GPU 벤치마크: receipt_kr 16.297초, receipt_en 5.483초, mixed_kr_en 4.733초. 학원 CPU 환경의 약 88~109초보다 크게 빨라졌다.
- 백엔드 결정적 회귀: **283 passed / 9 skipped / 2 deselected**(435.51초). 실제 LLM 분리 테스트: **2 passed / 292 deselected**(107.36초).

### B2B 실제 브라우저 시나리오
1. 기업 경비 검토 #29: 긴 한글 파일명 영수증, Tesseract OCR, qwen3:4b 실제 분석. 무효 날짜 차단 후 사용자 수정으로 검증 통과. 승인만으로 등록 없음 확인 후 명시적 등록, expense id 9(6,500원) 생성.
2. 매입 발주 초안 검토 #30: 다중 품목 BRW-P1 100×1,000 + BRW-P2 5×2,000,000 입력. purchase id 19 / PO-00001 draft 생성, 서버 계산 합계 11,110,000원. 후속 입고를 위해 ordered로 확정.
3. 매출 견적 초안 검토 #31: 고객사와 두 품목 복원. sale id 46 / S-00001 quote 생성. 서버는 품목 기준으로 4,433,000원을 재계산했다.
4. 입고 40 검토 #32: PO-00001 연결 후 BRW-P1 40개 등록. receipt id 28, 발주 partially_received, 재고 40.
5. 입고 60 검토 #33: BRW-P1 잔여 60 전량 등록. receipt id 29, 품목 누적 100/잔여 0, 재고 100. 다만 BRW-P2 5개가 남아 발주 전체는 partially_received(진행률 95%).
6. 초과 입고 검토 #34: 잔여 0인 BRW-P1에 70 입력. 서버 검증과 승인 모두 차단, 실제 등록 버튼 비활성화, 재고 변화 없음.

### B2C 실제 브라우저 시나리오
- 카드 지출 검토 #35: 2026-01-16, 12,000원, 브라우저카드, 식비 선택. transaction id 35 생성, 은행 잔액 1,000,000원 유지, 카드 잔액 -12,000원으로 부채 분리 반영.
- 개인 문서함 검토 #36: 용역 계약서 문서일·제목·분류·태그 입력. document id 15, 원본 file id 78 연결.
- 승인 모달 키보드 검증: 포커스된 승인 버튼 Enter 실행 가능. 단 `role="dialog"`/`aria-modal`/Escape/자동 포커스는 없음.

### viewer·워크스페이스·직접 URL
- viewer 로그인 후 기업 워크스페이스에 조회 전용 배지 표시. AI 문서 현황·검토 원문 조회 가능.
- 업로드 파일 선택 disabled, 조회 전용 안내 표시. 검토의 수정/재검증/승인/반려/등록 입력·버튼 disabled.
- 매입 화면에서는 발주 작성/입고/확정/취소 버튼이 viewer에게 표시되지 않음.
- 서버 API: viewer의 기업 읽기 성공, 기업 쓰기 POST /purchases 403, 타인 개인 ws 113 조회 404, viewer 본인 ws 115 읽기 성공.
- 직접 `/app/ai-documents`, `/app/purchases` 접근은 읽기 전용으로 동작.

### 반응형·UI 표시
- 실제 브라우저 235×666px: 사이드바 숨김, 햄버거 열기, 메뉴 선택 후 자동 닫힘 확인.
- headless Chromium: mobile 390px 사이드바 fixed 숨김/표 가로 스크롤, tablet 768px와 desktop 1365px 사이드바 static/스크롤 없음.
- 매입 상세에서 다중 품목·고액 합계·입고 이력이 정확히 표시됨.
- 긴 한글 파일명은 업로드 목록에서 말줄임되지만 확인 가능.
- 실제 모바일 기기 검증은 수행하지 않았다.

### 임시 파일 정리
- 브라우저 업로드 검증용 `frontend/public/__browser_docs__`는 검증 후 삭제했다.
- 업로드된 문서와 생성된 ERP/개인 테스트 데이터는 검증 증거로 개발 DB에 남겼다.

### 미완료 유지
- 실제 모바일 기기 검증
- TiDB 9건 및 다중 인스턴스 동시성
- 승인/등록 모달 접근성 개선(role/aria/Escape/포커스 관리)

---

## 2026-12-08 — 4단계-7: 최종 통합/보안/품질 검증 및 완료 문서화

### 작업 내용
- 공통 Modal 접근성 보완: role/aria, focus trap, Escape, 포커스 복원, 중첩 모달, 작은 화면 스크롤
- AppLayout 반응형 보완: 데스크톱 햄버거 숨김, aria-expanded/controls, 모바일 사이드바 상태 확인
- ReviewCenter 승인/등록 중복 제출 방지 및 대상별 cache invalidation 확인
- SOLE_PROPRIETOR 실제 API·DB·브라우저 회귀(`e2e_47_sole_proprietor.py`) 작성 및 실행
- SYSTEM_PROMPT의 품목 evidence/사업자번호 형식 지시 강화, `PROMPT_VERSION`을 pv2로 갱신
- qwen3:4b 40건 확대 품질 평가 데이터셋 오류 수정 및 최종 재측정
- 테스트 데이터 관리 문서와 5단계 AI 업무 비서 준비 문서 작성
- 보안 의존성 보고서, LLM 벤치마크 보고서, 4단계 최종 완료 보고서 작성/갱신

### 작업 이유
- 4단계 완료 전 접근성·반응형·실제 업무 등록·정합성·중복/복구·보안·실제 LLM 품질을 사용자 승인 범위 안에서 최종 확인하기 위함
- 외부 LLM API와 유료 서비스를 사용하지 않고 로컬 qwen3:4b 기준의 한계를 정직하게 문서화하기 위함

### 최종 테스트 결과
- backend 결정적 회귀: **283 passed / 9 skipped / 2 deselected / 0 failed**
- real_llm smoke: **2 passed / 2 deselected**
- frontend vitest: **11 files / 93 tests PASS**
- frontend production build: PASS(500kB chunk 크기 경고만 존재)
- SOLE_PROPRIETOR E2E: **27/27 PASS**
- 보안: pip check 0, pip-audit 0, npm audit 운영+개발 0, oxlint 오류 0

### 실제 LLM 품질 결과
- 문서 유형 100.0%, 공급자 100.0%, 공급가/부가세 100.0%, 품목 수량/금액/품목명 97.1%
- 평균 추론 6.7336초, 최대 8.858초, 평균 72.26 tokens/sec
- 사업자번호는 검증 후 47.5%로 낮음. 잘못된 형식은 서버가 null로 차단하지만 추출 품질 개선 과제로 남음

### 생성/수정 파일
- `frontend/src/components/ui.tsx`, `frontend/src/components/ui-modal.test.tsx`
- `frontend/src/components/AppLayout.tsx`, `frontend/src/components/AppLayout.test.tsx`
- `frontend/src/pages/ai/ReviewCenter.tsx`
- `backend/app/services/llm/ollama.py`, `backend/app/services/llm/base.py`, `backend/eval_llm_quality.py`
- `backend/e2e_47_sole_proprietor.py`
- `docs/TEST_DATA_MANAGEMENT.md`, `docs/STAGE5_AI_ASSISTANT_PREPARATION.md`
- `docs/LLM_BENCHMARK_REPORT.md`, `docs/SECURITY_DEPENDENCY_REPORT.md`, `docs/STAGE4_FINAL_REPORT.md`
- `docs/TEST_REPORT.md`, `docs/DEVELOPMENT_LOG.md`

### 미해결/미검증
- 실제 모바일 기기, TiDB 실접속, 운영 HTTPS/도메인/백업/모니터링, Redis/Celery 운영형 큐, 다중 인스턴스 동시성은 미검증
- qwen3:4b 사업자번호 추출 품질은 추가 보조 규칙 필요
- 5단계 AI 업무 비서는 시작하지 않았으며 사용자 승인 후 착수
---

## 2026-12-08 — 5단계-1/2: AI 업무 비서 대화·읽기 전용 조회 기반 구현 및 검증

### 작업 내용
- `assistant_conversations`, `assistant_messages`, `assistant_tool_runs`, `assistant_pending_actions` 모델과 Alembic revision `b1c2d3e4f5a6` 추가. dev.db는 upgrade head까지 적용하고 기존 데이터는 삭제하지 않음.
- 대화 생성/목록/상세/수정/보관, 사용자 메시지 저장/조회, 도구 실행 감사 이력 API 추가. 대화는 생성 사용자 소유이며 같은 기업 워크스페이스라도 자동 공유하지 않음.
- 서버 고정 read-only tool registry 구현. B2B 8종, B2C 7종, 공통 5종 조회 도구를 워크스페이스 유형과 활성 모듈에 따라 필터링.
- 도구 실행 입력에서 SQL/테이블/임의 함수/외부 URL/`workspace_id` 지정을 차단. 결과는 집계 기준·기간·건수·제한 여부·출처를 포함하는 envelope로 반환.
- 기존 `llm_max_concurrent_jobs` 설정을 실제 thread-safe 자원 관리자로 구현하고 문서 분석의 실제 Provider 추론 구간에 적용. Provider 상태에 최대/실행/대기 추론 수를 노출.
- `/app/ai-assistant` 프론트엔드 화면과 API 타입 추가, 메뉴의 “준비 중” 상태를 실제 라우트로 전환.
- `backend/e2e_51_assistant.py` 실제 서버 E2E 작성. 고유 suffix의 테스트 데이터만 추가하고 기존 dev.db 데이터는 유지.

### 작업 이유
- AI 비서가 SQL을 만들거나 DB에 직접 접근하지 않고도 현재 워크스페이스 데이터를 안전하게 조회할 수 있는 기반을 먼저 고정하기 위함.
- 향후 자연어 의도 분류와 쓰기 승인 실행을 추가하기 전에 대화 소유권, 워크스페이스 격리, 조회 메타데이터, 감사 이력, LLM 자원 제한을 검증하기 위함.

### 최종 검증
- `pytest tests/test_assistant.py`: **12 passed**
- `pytest tests/test_migrations.py tests/test_db.py`: **15 passed**
- backend 전체 회귀: **295 passed / 9 skipped / 2 deselected / 0 failed**
- 실제 LLM `pytest -m real_llm`: **2 passed / 304 deselected / 0 failed**
- 실제 서버 E2E: **33/33 PASS**
- frontend 전체 Vitest: **12 files / 96 tests passed**
- frontend build: PASS(500kB chunk 크기 경고만 존재)
- oxlint: 오류 0건(기존 파일 경고만 유지, 신규 AI 비서 화면 effect 경고 제거)
- 보안: pip check 0, pip-audit 0, npm audit 운영+개발 0
- 실제 브라우저: `localhost:5173/app/ai-assistant`에서 Provider 상태, B2B 도구 UI, 매출 조회 결과/집계 기준/원본 링크 표시 확인

### 주의·미완료
- 자연어 질의 해석과 최종 자연어 답변 생성은 5단계-3 범위로 남아 있음.
- 쓰기 작업 제안, pending action 생성/승인/거부/실행 API는 없음. `assistant_pending_actions`는 미래 승인 흐름의 기반 테이블일 뿐임.
- `127.0.0.1:5173`은 기존 CORS 설정과 달라 로그인 preflight가 거부되므로 개발 환경에서는 `localhost:5173` 사용.
- 실제 모바일 기기, TiDB 실접속, 운영 HTTPS/도메인/백업/모니터링은 기존과 동일하게 미검증.

---

## 5단계-3: 자연어 의도 파악 및 조회 도구 자동 선택·답변 생성 (진행 중 체크포인트)

시작: 2026-12-08

### 구현 완료
- `app/services/assistant/dates.py`: 한국어 상대 날짜 결정적 해석(오늘/어제/이번 주/지난주/이번 달/지난달/올해/작년/최근 N일/월 단위/명시 범위). LLM이 날짜를 계산하지 않고 서버가 변환.
- `app/services/assistant/intent.py`: 실제 Ollama 의도 분류. Pydantic extra=forbid 엄격 스키마, 허용 도구 외 선택 제거, 1회 재시도, 실패 시 임의 조회 없음.
- `app/services/assistant/entities.py`: 거래처/상품/계좌/카테고리 서버 DB 매칭(정확/정규화/코드 일치, 동명 복수·미존재·타 워크스페이스 처리).
- `app/services/assistant/answer.py`: 조회 결과 근거 답변 생성 + `validate_answer_numbers` 서버 수치 대조. 근거 없는 수치 포함 시 서버 템플릿으로 대체.
- `app/services/assistant/chat.py`: 전체 파이프라인(의도→도구 실행 최대 4개 순차→답변→수치 검증). 비동기 스레드, sweep_interrupted 복구, 재시도 API.
- `assistant_messages.meta_json` 컬럼 마이그레이션 `c2d3e4f5a6b7`(단일 head 확인).
- API `/assistant/conversations/{id}/ask` 연동, `/{message_id}/retry` 추가.
- 프론트엔드 `AiAssistantPage.tsx` 채팅 UI 전환: 질문 입력, 처리 상태(의도 분석 중/조회 중/답변 생성 중) 실시간 표시, polling, 선택 도구·실제 LLM 여부·출처 링크 표시, 실패 재시도.
- `docs/AI_ASSISTANT_INTENT_GUIDE.md` 작성.
- 평가 자산: `eval/assistant_questions.py` 64개 질문(개발용/최종 평가 구분), `eval/run_assistant_eval.py` 하니스(증분 저장).

### 검증 완료(이 시점 기준)
- 결정적 pytest `tests/test_assistant_nlp.py`: **20 passed**(날짜 경계·윤년, 스키마 차단, 엔티티 매칭, 수치 검증, 파이프라인, 워크스페이스 격리, 쓰기 차단)
- 실제 LLM 스모크(`smoke_53_llm.py`): **7/7 PASS** — 실제 qwen3:4b 의도 분류, 도구 선택, 실제 수치(993,500원) 답변, 쓰기 요청 차단, 잔액 불변
- frontend vitest: **98 passed**(AiAssistantPage 신규 5건 포함), tsc 통과, build 통과
- migration 단일 head: `c2d3e4f5a6b7`
- pip check 0, pip-audit 0, npm audit(운영+개발) 0
- 실제 브라우저: `/app/ai-assistant` 새 대화 생성→질문 전송→"의도 분석 중" 상태 표시 확인

### 진행 중
- 실제 LLM 전체 평가 64개 질문 실행 중(질문당 약 30초+, 수십 분 소요)
- backend 전체 회귀 실행 중
- 브라우저 답변 완료 확인 대기 중

### 최종 검증 결과(2026-12-08 완료)
- 실제 LLM 평가 64/64 완료(파싱 실패 0, 실제 추론 64/64, 평균 31.7초): 운영 의도 정확도 **94.9%**(목표 90% 충족), 기간 해석 **100%**(목표 95% 충족), 검색어 정확도 100%, 도구 선택 정확 일치 약 70%(**목표 90% 미달 — 원인·개선안은 AI_ASSISTANT_BENCHMARK_REPORT.md에 기록**)
- 발견·수정: 평가 하니스 set 직렬화 오류 수정(증분 저장 정상화), 답변 생성 타임아웃 `llm_assistant_timeout_seconds=300` 분리(부하 경합 시 템플릿 폴백은 설계대로 동작 확인)
- 문서 갱신: AI_ASSISTANT_INTENT_GUIDE.md·AI_ASSISTANT_ARCHITECTURE.md·AI_TOOL_REGISTRY_GUIDE.md·AI_ASSISTANT_BENCHMARK_REPORT.md 작성, API_SPEC/ARCHITECTURE/DATABASE_ERD/SCREEN_DESIGN/DEVELOPMENT_ROADMAP/TEST_REPORT 갱신

### 재개 순서(세션 중단 시)
1. `backend/eval/results/eval_full.json` 결과 확인 — 없으면 `python -m eval.run_assistant_eval --tag full` 재실행
2. backend 전체 회귀 결과 확인(`pytest tests/ -q`)
3. `pytest -m real_llm` 별도 실행
4. 평가 결과를 `docs/AI_ASSISTANT_BENCHMARK_REPORT.md`에 기록
5. TEST_REPORT.md, API_SPEC.md, ARCHITECTURE.md 등 문서 갱신
6. 최종 완료 보고

---

## 5단계-4: 업무 실행 제안 및 사용자 승인 시스템 (진행 중 체크포인트 — 세션 재개용)

시작: 2026-12-08. 사용자가 4A→4B→4C→4D 연속 진행을 승인함.

### 4A 진행 상태(이번 세션 완료분)
- **규칙+LLM 하이브리드 도구 선택 구현 완료**: `app/services/assistant/rules.py` 신규 — 업무 용어 동의어 사전(도구별 키워드·가중치), 부정 표현 처리("X하지 말고/빼고/말고" 절 제외), 인용문 제외, 키워드별 매칭 추적, 입고 문맥의 발주 중복 매칭 억제("미입고 발주"는 입고 현황 문맥), 재고 변동/이력 vs 재고 검색 조정, 쓰기 동사 감지(WRITE_VERBS). `augment_tool_selection`이 LLM 선택 유지+규칙 점수 2 이상 누락 도구 추가+충돌 기록.
- `intent.py` 통합 완료: QUERY_FAMILY(data_query/compound/followup) 의도에서 하이브리드 병합. `IntentOutcome.llm_tools`에 순수 LLM 원본 선택 보존(평가에서 순수/하이브리드 분리 측정), `rule_meta`에 규칙 후보·추가·충돌·쓰기동사 기록.
- 규칙 검증: 수동 12/12(복합·부정·입고 문맥 포함), 기존 결정적 테스트 `test_assistant_nlp.py` 20/20 통과(통합 후 회귀 없음).
- 평가 하니스 갱신: `llm_tools`/`llm_exact`/`llm_cover` 분리 기록(순수 LLM vs 하이브리드), `--v2` 옵션 추가.
- **신규 미사용 평가 질문 32개 작성**: `eval/assistant_questions_v2.py`(기존 64개는 개선에 참고했으므로 회귀 평가로 구분, v2는 일반화 측정).
- **하이브리드 재평가 백그라운드 실행 중**(shell `hybrideval`): v1(기존 64) → v2(신규 32) 순차 실행, 질문당 약 30초로 총 50분 내외. 결과는 `backend/eval/results/eval_hybrid_v1.json`, `eval_hybrid_v2.json`에 증분 저장됨. 로그: `backend/eval_v1.log`, `eval_v2.log`.
- 무부하 전체 회귀 백그라운드 실행 중(shell `cleanregr`): 결과 `backend/regression_clean.txt`.
- AI_TOOL_REGISTRY_GUIDE.md 도구명 오류 수정(실제 registry 코드와 일치하도록 B2C 7종·공통 5종 갱신).

### 재개 시 즉시 할 일(순서)
1. `backend/regression_clean.txt`에서 무부하 회귀 수치 확인·기록(passed/failed/skipped 정확 수치).
2. `backend/eval_v1.log`/`eval_v2.log` 완료 확인("ALL-DONE" 유무). 결과 json으로 순수 LLM vs 하이브리드 비교 집계 — `eval/build_benchmark_report.py`를 하이브리드 대응으로 갱신(llm_exact vs tools_exact 비교 표 추가)해 `docs/AI_ASSISTANT_BENCHMARK_REPORT.md` 재생성. 목표: 도구 정확 일치 90% 이상, 미달 시 실패 유형 기록.
3. 4A 남은 작업: 장기 대화 요약 구현(conversations.context_summary — 원본 보존·버전 관리·과거 수치 현재 취급 금지·권한 제거 데이터 비노출, 실패 시 단기 문맥 폴백). rules/LLM 처리 방식 구분 표시 확인.
4. **4B**(미착수): 쓰기 도구 허용 목록 registry를 read-only와 완전 분리 구현 — 업무 코드/워크스페이스 유형/권한/모듈/입력 Pydantic 스키마/검증 함수/영향 미리보기/위험 수준. 실행 핸들러 비활성. B2B: 거래처·상품·경비·발주 초안·매출 견적 초안. B2C: 수입·지출·일정·할 일. 고위험(입출고/재고 조정/수금/삭제/잔액 직접 변경/송금/권한/대량)은 제외 명시. 자연어→구조화 추출(LLM + dates/entities 재사용, 필수값 부족 시 추가 확인, LLM 계산 금액 미신뢰 — 서버 Decimal 계산), 영향 미리보기 생성.
5. **4C**(미착수): pending_actions 모델 확인·최소 확장(상태: 정보 부족/검토 필요/검증 실패/승인 대기/승인 완료/반려/취소/만료 + 5단계-5용 실행 상태 예약), 사용자 수정(낙관적 잠금·버전·승인 무효화), 명시적 승인 API(채팅 자연어 승인 인정 금지), 반려/취소/만료, 멱등키 중복 방지, 승인 직전 최신 데이터·권한 재검증, 감사 로그(audit_logs 재사용), 워크스페이스 전환 시 승인 차단.
6. **4C 프론트엔드**: 제안 카드·수정 UI·영향 미리보기·명시적 승인/반려 버튼, "실제 업무는 아직 실행되지 않았습니다" 안내 필수.
7. **4D**: B2B/B2C 실제 서버 시나리오(실제 데이터 미변경 확인), 브라우저 전체 흐름, 문서 갱신, docs/산출물·docs/진행일지 작성(현재 두 폴더 비어 있음 — 원본 양식 없으면 기존 문서 지시에 따라 신규 작성, 실제 날짜·확인된 시간만 기록).

### 주의
- 서버(localhost:8000)는 ollama 모드로 실행 중. 재시작 시 `LLM_PROVIDER=ollama .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
- 프론트엔드 dev 서버(localhost:5173)도 실행 중.
- 4B/4C에서는 이번 단계 실제 업무 실행 절대 금지 — 승인 후에도 데이터 변경 0건이어야 함.

---

## 5단계-4: 두 번째 세션 진행(2026-12-08 연속 재개)

### 완료된 작업
- **무부하 회귀 확정**: 299 passed / 25 skipped / 2 deselected / 0 failed(550초) — skip은 OCR 엔진 미설치 등 기존 환경 의존, 신규 회귀 아님.
- **1차 하이브리드 평가(r1) 완료 분석**: v1(64개) 도구 정확 일치 73.4% — 순수 LLM과 동일. 규칙 5건 변경 중 2건(cmn-04 문서, flw-02 지시어 거래처)은 오히려 과다 추가로 정밀도를 해침 확인 → 사용자 요구사항대로 안전성 수정.
- **규칙 정밀도 수정**: ①"등록된/완료된 문서"는 문서 검색이 아닌 등록 현황 조회로 조정(b2c_document_search 억제+common_registered_documents 보완) ②"이/그/해당 거래처" 등 지시어 참조는 directory 검색 후보에서 제외 ③입고 문맥 억제 정밀화("발주 현황과 입고 현황 비교"는 발주 유지, "입고 안 된 발주" 패턴 추가) ④회사명 고유명사(전자·상사·테크 등 접미사)+거래 조회 시 customer_directory 보완 ⑤기간 비교+소비 시 finance_summary 보완. 규칙 11/11+5/5 수동 검증, 결정적 테스트 20/20 유지.
- **2차 평가(r2) 실행 중**: 개선 규칙 확정 후 v1+v2 재측정(백그라운드, 약 40분). 러너의 cp949 인코딩 오류 수정(reconfigure utf-8).
- **4B 완료**: write_tools.py(쓰기 허용 목록 9종·read-only와 완전 분리·실행 핸들러 없음), write_validate.py(서버 검증·엔티티 해석·영향 미리보기·Decimal 금액 계산), extract.py(LLM 구조화 추출·미기재 정보 임의 생성 금지·파싱 실패 안전 폴백·금지 키 제거). 스키마는 형식·범위만 검증하고 필수값 누락은 needs_info 확인 요청으로 처리하도록 조정.
- **4C 완료**: pending action 확장(ai_extracted/user_edited/validation/preview/risk_level/version/approval_hash/시각·사유 컬럼), 마이그레이션 d3e4f5a6b7c8→e4f5a6b7c8d9 적용, proposals.py(상태 전이·낙관적 잠금·멱등성·승인 시점 재검증·승인 무효화·감사 로그·sweep_expired), API 8종(작성 도구 목록/제안 CRUD/승인/반려/취소/재검증). 채팅 파이프라인 write_request → 추출 → 제안 생성 연동(실행 아님). B2C 모델 import 오류(PersonalAccount/PersonalCategory) 수정, API의 role enum/str 불일치 수정, 추출 실패 분기 순서 오류 수정.
- **테스트**: test_assistant_proposals.py 27/27(상태 전이·버전 충돌·승인 무효화·멱등성·격리·viewer 차단·만료 410 차단·인젝션 방어·승인 시점 재검증·실제 업무 데이터 미변경 불변식), test_assistant_write_flow.py 5/5(채팅→제안 생성·확인 요청·미지원 차단·추출 실패 폴백·필드 정제), test_assistant_summary.py 5/5(장기 요약·버전·폴백·원본 보존).
- **장기 대화 요약**: summarize.py — 16건 이상+8건 신규 시 LLM 요약 갱신, 버전·커버리지 메타 관리, 원본 메시지 보존, 수치는 "과거 확인 값" 명시, 승인·지시 표현 요약 배제(입력 직렬화+프롬프트 지시), 실패 시 단기 문맥 폴백.
- **프론트엔드**: ProposalCard 컴포넌트 신규(상태 배지·영향 미리보기·금액표(공급가/부가세/총액)·확인 요청·수정 모드(낙관적 잠금·버전 충돌 안내)·승인/반려/취소 ConfirmDialog·승인 완료 시 "실제 업무는 아직 실행되지 않았습니다" 문구), 채팅 버블 연동(meta.proposal_id), api 클라이언트 8종 추가. tsc 통과.
- **실서버 API 검증(LLM 비의존)**: PERSONAL 지출 제안→승인→중복 승인 409 차단·실제 거래 0건 확인, COMPANY 매입 발주 100개×50,000원 — 공급가 5,000,000+부가세 500,000=총 5,500,000 서버 계산 일치·실제 발주 0건 확인.
- 문서: AI_PENDING_ACTION_GUIDE.md, AI_ACTION_APPROVAL_GUIDE.md 신규 작성.

### 진행 중/남은 작업
1. r2 평가 완료 후 기존 64개/신규 33개 × 순수 LLM/하이브리드 분리 집계 → 벤치마크 갱신(목표 90% 미달 시 실패 사례·원인·개선안 기록 — 계산 기준 임의 변경 금지).
2. ProposalCard vitest 6/6 목표(승인 흐름 테스트 수정 중).
3. r2 평가 완료 후 실제 LLM 채팅 E2E(자연어→제안 카드→수정→승인) + 브라우저 검증 — 평가와 LLM 동시 사용 금지로 평가 종료 후 수행.
4. 최종 회귀 전체 재측정(백엔드 pytest -m "not real_llm", real_llm, frontend vitest, tsc, build, oxlint, pip check, pip-audit, npm audit).
5. 문서 갱신 잔여: TEST_REPORT/ROADMAP/BENCHMARK/INTENT_GUIDE/TOOL_REGISTRY/ARCHITECTURE/API_SPEC/DATABASE_ERD/SCREEN_DESIGN + docs/산출물·docs/진행일지 작성.

## 2026-12-09 — 5단계-6 체크포인트 1: AI 비서 입력·중복 카드·추천 질문 (진행 중)

### 완료된 작업 (이 세션)
1. **중복 제안 카드 문제 해결 (섹션 18/31)** — `AiAssistantPage.tsx`
   - 제안 ID별 최신 참조 메시지를 `latestProposalMessageId` Map으로 계산
   - 최신 메시지의 카드만 `ProposalCard`(수정·승인·실행 가능)로 렌더링
   - 이전 메시지는 `stale-proposal-note`(읽기 전용 이력 안내)로 대체 — 대화 이력 삭제 없음
   - 백엔드 멱등성·원자적 상태 전이는 미변경(서버 방어 유지)
2. **메시지 입력창 개선 (섹션 7)** — `MessageComposer` 컴포넌트 신설
   - 단일줄 Input → textarea 자동 높이 조절(최대 8줄)
   - Enter 전송 / Shift+Enter 줄바꿈
   - **한국어 IME 조합 중 Enter 미전송** (`e.nativeEvent.isComposing` 검사)
   - 전송 중 입력창·버튼 잠금으로 중복 제출 방지
   - 전송 실패 시 입력 내용 보존(기존 동작 확인) + 보존 안내 문구 추가
   - 90% 이상 입력 시 글자 수 표시 (4000자 제한)
   - 버튼 접근성 이름 '질문 전송'으로 명확화
3. **새 대화 추천 질문 (섹션 5)** — `SuggestedQuestions` 컴포넌트 신설
   - COMPANY/SOLE_PROPRIETOR: 매출·미수금·미입고 발주·재고 부족·경비 분석·발주 초안·거래처 등록
   - PERSONAL: 수입지출·카테고리·잔액/카드 부채·일정/할 일·지출 등록·일정 등록
   - viewer에게는 쓰기(등록) 추천 미표시
   - 클릭 시 입력창에만 채워짐 — 자동 전송/자동 실행 없음

### 수정한 실제 파일
- `frontend/src/pages/AiAssistantPage.tsx` — 위 3개 기능
- `frontend/src/pages/AiAssistantPage.test.tsx` — 신규 테스트 6건 + 기존 1건 버튼명 갱신

### 완료된 검증
- `AiAssistantPage.test.tsx` — 11/11 통과 (신규: 추천 질문 3종·중복 카드·IME·실패 보존)
- `tsc --noEmit` — 오류 0건
- `oxlint` (대상 2파일) — 오류 0건

### 미완료 작업 (다음 세션 재개 순서)
1. 전체 frontend vitest 결과 확인 (이 세션 종료 시점 실행 중 — `npx vitest run` 재실행 필요)
2. production build 확인 + chunk-size 경고 분석 (섹션 26)
3. 조회 결과 시각화 개선 (섹션 10~13) — 카드·표·차트 정책, 원본 JSON 개발용 분리
4. 추가 확인 질문 UI — 후보 선택 칩 (섹션 15)
5. 업무 유형별 검토 UI 개선 (섹션 17) — 다중 품목 표시 등
6. 실행 이력 영역 (섹션 21)
7. 반응형 6해상도 검증 (섹션 24) — 대화 목록 모바일 접기 포함 (섹션 3)
8. 접근성 — aria-live 상태 안내 등 (섹션 25)
9. 성능 — 폴링 최적화·코드 분할 (섹션 26)
10. 새로고침/워크스페이스 전환 복구 검증 (섹션 23)
11. B2B/B2C 실제 브라우저 검증 (섹션 29~32)
12. 전체 회귀 — backend pytest 2종 + npm audit 등 (섹션 34)
13. 문서 12종 갱신 + 산출물/진행일지 (섹션 36~37)

### 중복 구현 방지 메모
- MessageComposer/SuggestedQuestions/stale-proposal-note는 이미 구현됨 — 재구현 금지
- 기존 ProposalCard의 승인/실행 분리·ConfirmDialog·낙관적 잠금은 이미 완성 상태 — 변경 최소화
- 다음 세션은 위 '미완료 작업' 순서대로 진행


---

## 5단계-6 체크포인트 3 — 최종 통합 검증(2026-12-09)

### 완료 내역
- **실제 브라우저 B2C 전체 흐름**: 복수 계좌 후보 칩 3개 표시·세 번째 후보 직접 선택 정확 반영(첫 항목 임의 선택 없음) → v2 서버 재검증 → 승인 후 잔액·거래 불변(DB 대조) → 별도 실행 확인 모달(영향·버전 명시) → 실행 후 카드 부채 8,000원·거래 정확 반영 → 재실행 버튼 부재·새로고침 상태 복구
- **실제 브라우저 B2B 전체 흐름**: 기업 경비 제안 → 서버 검증 실패(분류 미존재 — 실제 검증 로직 정상 동작) → 사용자 수정 저장 시 재검증·오류 해소·v2(승인 무효화 안내) → 승인(미실행) → 실행 확인 → expenses 레코드 정확 생성(금액 30,000·분류·거래처 일치)
- **반응형 6해상도 실측**(정확한 크기의 iframe 하네스, 브라우저 viewport): 360/390/768/1024/1366/1920px 모두 가로 스크롤 0. 360px 헤더 넘침 결함 발견·수정(워크스페이스 버튼 min-w-0·truncate)
- **접근성 심화**: 모달 초기 포커스 취소(승인·실행 아님) 실측, Escape 닫기 실측, 포커스 트랩·복원 로직 확인, 복사 버튼 터치 영역 개선(18x15→패딩 확대). WCAG 2.2 AA 부분 검증(전체 인증 아님)
- **OCR 테스트 복구**: TESSERACT_CMD 이전 PC 경로 → 현재 PC 경로 수정, 엔진 인식 확인

### 테스트 수치 감소 원인(확정 기록)
- 체크포인트 2의 "CPU 경합" 추정은 부정확했음을 정정. 실제 원인: OCR 엔진 미인식 14건(경로 문제 — 수정으로 복구) + TiDB 미접속 9건(기존 유지 항목)
- 테스트 삭제·검증 조건 변경 없음 확인

### 발견·기록된 5단계-7 과제
- 품목형 업무(매입 발주·매출 견적)의 품목 스키마 추출 불안정 — LLM이 name/price 키로 변형 생성·수량 유실, 간헐적 VALIDATION_ERROR. 직접 재현 테스트로 추출 단계 원인 확정
- 과거형 지출 문장("~썼어") 의도 오분류 사례
- Ollama 추론 hang 1회(재시작 복구)


---

## 5단계-7 체크포인트 1 — 정확도 개선 착수(2026-12-09)

### 완료된 작업
1. **과거형 문장 의도 분류 개선(7A)** — `rules.py`에 `classify_statement_mode` 추가: 부정·인용 절 제거 후 명시적 변경 동사(write_command)/조회 동사(query_command)/금액+과거형 서술(fact_statement) 결정적 분류. 지시서 대표 시나리오 10개+2개 전부 정확 분류
   - `intent.py` 안전 보정 통합: LLM이 조회로 오분류해도 write_command→write_request, fact_statement→needs_clarification(등록/조회 확인 질문)으로 재분류. 보정 내역은 rule_meta.mode_override에 기록(순수 LLM 결과와 구분 가능)
2. **품목 추출 불안정 개선(7B)** — 원인 확정: 추출 프롬프트에 items 배열 내부 스키마가 전혀 기술되지 않아 LLM이 임의 키(name/price/sku/cost) 생성 → Pydantic extra=forbid 거부 → VALIDATION_ERROR
   - 프롬프트에 items 스키마 명시(product_name/qty/unit_price, 변형 키 금지 안내) — EXTRACTION_PROMPT_VERSION v2→v3
   - `sanitize_fields` 품목 키 결정적 정규화 추가(name→product_name, quantity→qty, price→unit_price 등 모호하지 않은 변형만, 스키마 키 우선, 값 계산·생성 없음)
3. **검증**
   - 신규 결정적 테스트 22개 추가(`tests/test_assistant_7a_improvements.py`) 전부 통과
   - 기존 어시스턴트 테스트 83개 회귀 통과(변경 영향 없음)
   - 실제 LLM(qwen3:4b) 검증: 5단계-6에서 3회 연속 실패한 동일 요청 "대한상사에 복사용지 10개 개당 5,000원 발주해줘" → 정확한 스키마 추출 성공(product_name/qty/unit_price, 수량 10·단가 5000 정확, 55.4초)

### 실제 수정 파일
- backend/app/services/assistant/rules.py (classify_statement_mode 추가)
- backend/app/services/assistant/intent.py (문장 방식 안전 보정 통합)
- backend/app/services/assistant/extract.py (items 스키마 프롬프트·키 정규화·v3)
- backend/tests/test_assistant_7a_improvements.py (신규 22개 테스트)

### 다음 세션 재개 순서
1. 전체 결정적 회귀(pytest -m "not real_llm")로 366+22 baseline 확정
2. 7A 잔여: 평가 질문 40개+ 신규 독립 데이터셋 구성·정답 확정 → 정확도 재평가(장시간 LLM 작업 — 증분 저장 구조 필요)
3. 7B 잔여: 한국어 금액 표현 정규화 검증, 업무 유형별 추출 평가 45개+, 사업자등록번호 추출 분석·개선
4. 7C~7E: 대화 문맥·성능·통합 보안 검증·전체 회귀·문서 정리
5. 브라우저 잔여: 품목형 발주 실제 플로우, SOLE_PROPRIETOR, viewer

### 미해결
- 정확도 재평가(v3 프롬프트 기준) 미실시 — 평가 인프라·데이터셋 구성 필요
- write+query 복합 문장("매출 보여주고 경비 등록해줘")은 write 우선으로 조회 절 유실 — 제한으로 기록
- pip 자체 취약점 6건 조치(승인 필요) 미착수


---

## 5단계-7 체크포인트 2(2026-12-10) — 정확도 평가·서버 보완·독립 검증 진행

### 완료 사항
- 전체 결정적 회귀 1차: **388 passed / 9 skipped(TiDB 기존) / 14 deselected / 0 failed**(체크포인트 1 신규 22개 포함)
- 의도 평가 v1(48문, 튜닝 전 독립): 운영 의도 93.8%, 하이브리드 도구 85.3%(순수 LLM 91.2%보다 낮음 — 규칙 과잉 추가 확인), 기간 해석 100%
- 하이브리드 규칙 보수적 수정: 점수 3+만 추가, 점수 2는 LLM 빈 선택 시에만. general_chat 복구 추가. 결정적 테스트 38개 통과
- 업무 추출 평가(45문) 완료: 정상 요청 93.8%, 다중 품목 88.9%, 추출 시간 평균 33.5s
  - 채점 키 불일치(customer_name vs name) 발견·정정 — 원본/정정 수치 모두 기록
  - **LLM 값 날조 실증**: "센서 발주해줘"에 qty=1·unit_price=1000을 지어냄 → 서버 가드 필요성 확인
- 서버 보완 구현(extract.py): `_strip_unsourced_item_values`(원문 없는 수량·단가 제거 — 경계 인식 숫자+한국어 수치 대조), `_backfill_korean_amount`(한국어 금액 결정적 보완, 복수 금액 임의 배정 금지), `server_normalized` 기록
  - 오프라인 재계산: 불완전 입력 적절 처리 92.3%→**100%**, 정상 요청 역행 없음(93.8% 유지)
  - korean_num.all_amount_values 추가(복수 단가 소싱)
  - 관련 회귀 69개 통과
- 사업자등록번호 결정적 스캔: 40문 fixture 검출률 **100%(39/39)** — 단 fixture 번호 자체가 체크섬 유효 2/39라 체크섬 필터 효과는 실측 불가(명시 기록)
- 의도 v2 독립 검증(24문): 운영 의도 83.3%(목표 90% 미달), 도구 80%(하이브리드=순수 — 규칙 악화 제거됨), 기간 5/5
  - 실패 원인: 과거형 동사 `샀어`·`완료했`·`발행했` 미포함 + 업무 명사 `견적·납품·세금계산서` 미포함 — 설계 의도상 명백한 커버리지 결함
- 과거형 동사·업무 명사 원칙적 보완 후 v3 독립 검증(24문) 실행 중

### 진행 중/직후 작업(재개 순서)
1. v3 의도 평가 완료 후 분석 — 결과는 results_intent_eval_v3.jsonl, 데이터셋 intent_eval_v3.json
2. extract.py·rules.py 변경분 포함 전체 결정적 회귀 재실행(pytest -m "not real_llm" -rs) — v3 완료 후 실행(LLM 평가와 동시 실행 금지)
3. real_llm 회귀(pytest -m real_llm -rs)
4. 문서 최종화: TEST_REPORT·ROADMAP·STAGE5_FINAL_REPORT·진행일지·산출물
5. 브라우저 검증(SOLE_PROPRIETOR/viewer/복수 후보) — 미완 시 미검증 사항으로 명시
6. pip 취약점 6건 — 수정 버전 26.2 확인 완료, 업그레이드는 사용자 승인 필요(미적용)

### 주의 사항
- v2 결과 파일에 중복 행 있음(평가 프로세스 중복 실행 사고 — 분석 시 첫 발생만 사용, 정확도 영향 없음, 시간 측정만 오염)
- v1·v2는 튜닝 근거가 되었으므로 회귀 평가로 재분류 — v3만 최종 독립 검증
- 추출 평가 잔여 실패 2건(w_exp_04 한국어 금액 문장 추출 자체 실패, w_sal_03 복수 단가 견적 추출 실패)은 qwen3:4b 한계로 문서화


---

## 5단계-7 최종 검증 결과(2026-12-10)

### 정확도 — 독립 검증 최종 수치
| 지표 | 결과 | 목표 | 판정 |
|---|---|---|---|
| 운영 의도 분류(v3, 24문) | 87.5% | 90% | 근접 미달 |
| 도구 선택 정확 일치(v3) | 66.7% | 90% | 미달 |
| 기간 해석(v3) | 100%(6/6) | 95% | 달성 |
| 업무 추출 정상 요청 성공률 | 93.8% | 95% | 근접 미달 |
| 불완전·모호 입력 적절 처리(서버 보완 후) | 100%(13/13) | — | 달성 |
| 다중 품목 정확 일치 | 88.9%(8/9) | — | 참고 |
| 사업자번호 결정적 스캔 검출 | 100%(39/39, fixture 체크섬 한계 별도 기록) | 90% | 달성(조건부) |
| 승인 없는 업무 변경 | 0건(자동화 테스트) | 0건 | 달성 |

### 전체 회귀 최종
- backend 결정적: **404 passed / 9 skipped(TiDB 기존) / 14 deselected / 0 failed**(609초) — 5단계-6 기준선 366 대비 +38
- 실제 LLM 회귀: **14 passed / 0 failed**(612초) — 기준선 유지
- frontend: 5단계-6 기록 14 files / 120 passed 유지(이번 세션 프론트 변경 없음)

### 완료 판정 보류 사유(정직한 기록)
- 도구 선택 66.7%로 목표 90% 미달 지속 — spending_analysis vs finance_summary 경계 모호 + qwen3:4b 구분 한계. 규칙 보완은 악화를 만들지 않으나 개선도 못함(하이브리드=순수)
- 의도 87.5% 근접하나 안정 상회 확인 못함(24문 소표본 민감도 ±4.2pp 포함)
- 실브라우저 검증(SOLE_PROPRIETOR·viewer·복수 후보) 미완 — 서버 테스트는 통과
- pip 취약점 6건 — ✅ **pip 26.2 업그레이드 완료(2026-12-10, 사용자 지시서 명시 승인)**: pip-audit 0건·pip check 통과


## 개발 방식 변경(2026-12-10)
사용자 지시로 전체 기능 구현 우선 방식 적용 — 정확도 반복 튜닝 중단, 미달분은 docs/IMPLEMENTATION_BACKLOG.md 관리. 상세는 AGENTS.md·DEVELOPMENT_ROADMAP.md 참조.


---

## 5단계 최종 마무리 완료(2026-12-10 — 간소화 방침 적용)

- pip 보안: 25.0.1 → 26.2 업그레이드, pip-audit 0건·pip check 통과(지시서 명시 승인 작업)
- 치명·즉시 수정 항목 전부 조치 완료(값 날조 가드·규칙 역전·과거형 커버리지·보안) — IMPLEMENTATION_BACKLOG A 참조
- 정확도 미달분(의도 87.5%·도구 66.7%·추출 93.8%)은 추가 확인·서버 검증 정상 동작 확인 후 백로그 B로 관리 — 반복 튜닝 중단(방침)
- viewer·SOLE_PROPRIETOR: 서버 강제는 회귀 테스트로 검증됨(execution 8건·proposals 5건 참조·전부 통과), 실브라우저 UI 실측은 7단계 통합 검증 대상으로 분류
- 전체 회귀: backend 404 passed/9 skipped(기존 TiDB)/0 failed + real_llm 14 passed/0 failed
- 5단계 완료 판정: **기능 구현 완료 + 치명 문제 0건 기준 완료** — 정확도 개선 잔여는 7단계 통합 검증에서 일괄 처리(백로그 관리)


---

## 6단계 착수 체크포인트(2026-12-10) — 맞춤형 BI·대시보드·AI 분석·알림

### 승인 상태
- 6단계 통합 개발 **사용자 승인 완료**(2026-12-10 지시서) — 세부 단계 분리 금지, 하나의 통합 작업
- 세션 자원 한계로 본격 구현은 다음 세션에서 "6단계 계속" 지시 시 재개

### 사전 정찰 결과(재사용 기반)
- **알림 모델 미존재** — Notification 테이블 없음, 신규 생성 필요(기존 모델은 app/db 참조)
- BI 서비스 미구현 — `app/services/bi`(가칭) 신규 생성 필요
- 재사용 앵커: ①AI 조회 도구 20종의 서버 집계 로직(`app/services/assistant/tools.py`의 reg 항목들 — b2b_sales_overview·b2c_finance_summary 등이 이미 격리된 집계 수행) ②b2b sales/purchases/expenses·b2c accounts API의 집계 ③HomePage.tsx(기존 홈 — BI와 책임 분리 검토) ④SVG 시각화는 AiAssistantPage 카드/차트 컴포넌트 ⑤사용자 설정은 모듈 설정 구조 확인 필요
- 프론트 페이지 현황: Home·AiAssistant·AiDocuments·Customers·Expenses·Inventory·Products·Purchases·Receivables 등 — B2C 개인 화면 존재 여부 다음 세션 확인 필요

### 구현 순서(지시서 3항 — 내부 순서, 세부 단계 아님)
1. BI 공통 집계 서비스 — 워크스페이스 격리·Decimal·Asia/Seoul·기간 비교·0원 증감률 방지·내부 이체 중복 방지·견적/취소 상태 정책(매입≠원가, 영업이익 임의 계산 금지, 과거 자산 추이 생성 금지)
2. 기업 BI API+화면(COMPANY·SOLE_PROPRIETOR) → 개인 BI(PERSONAL)
3. 맞춤형 대시보드 설정(카드 선택·순서·기간 — 단순 UI, 드래그 라이브러리 금지)
4. AI 분석(서버 집계 기반, 수치 근거 검증 재사용, 요청 시 생성·페이지 열 때 자동 호출 금지, 실패 시 결정적 폴백)
5. 결정적 위험 감지(규칙+임계값 설정, 판단 불가 상태, 위험 확정 vs 확인 필요 구분)
6. 알림(모델 신규 — 목록·읽음·중복 방지·권한 변경 후 접근 제한·유형별 설정)
7. 주기적 점검(서버 생애주기 기반 인프로세스 스케줄러 — Redis/Celery 금지·7단계, 서버 종료 시 미점검 제한 명시, LLM 미호출)
8. 연동·통합 검증·문서(BI_DASHBOARD_GUIDE.md 단일 가이드)

### 마이그레이션 원칙
- 신규 테이블: 대시보드 설정·위험 규칙·위험 결과·알림·알림 설정·점검 이력·AI 분석 캐시 — 기존 모델 재사용 가능 여부 먼저 확인(중복 테이블 금지)
- 별도 테스트 DB로 upgrade/downgrade/re-upgrade 검증, dev.db 보존

### 기준선(보존)
backend 404 passed/9 skipped/0 failed + real_llm 14 + frontend 120 = 538개. TiDB 9건 skip 유지


---

## ERP 연동 API 착수 체크포인트(2026-12-10) — 긴급 삽입 작업

### 작업 성격
- 메인 경영 분석 웹페이지(Final-project) 연동용 읽기 전용 데이터 조회 API — 6단계와 별도의 삽입 작업, 지시서 승인 완료
- 참고 문서 위치: `docs/ERP_INTEGRATION_PACKAGE/` 내부 3종 — ERP_INTEGRATION_PROMPT.md(3.5KB)·ERP_API_CONTRACT.md(34KB)·ERP_API_SAMPLE.json(36KB) ※ docs/ 직속이 아니라 하위 폴더임에 주의

### 확정된 요구사항(프롬프트 문서에서 확인 완료)
- 32개 dataset_id 매핑: **P0 20종 우선**, P1 5종 지원 가능 범위, P2 7종 선택
- 구현 경로: capabilities, snapshots/latest, areas/{area_key} GET 엔드포인트
- 인증: 기존 인증 재사용 또는 안전한 서버 간 토큰 — 기업별 데이터 분리 필수
- 스냅샷 고정·페이지 정렬/총계·metadata·기간 규칙 준수, 확정/계획 분리, ID 연결, 중복 집계 방지
- 정상 0건과 미지원/부분/오류 상태 분리, 없는 데이터 임의 생성 금지, generated_data 플래그
- Final-project 분석 기능 중복 구현 금지, AI 호출 금지, 읽기 전용
- 전달물: ERP_INTEGRATION_RESULT.md(32종 매핑표+지원 상태+이유) + ERP_ACTUAL_API_SAMPLE.json(실제 응답 비식별 예시) — 비밀값 미포함
- ※ 사용자 지시서의 파일명(ERP_API_IMPLEMENTATION_RESULT.md·ERP_API_ACTUAL_RESPONSE.json)과 프롬프트 문서의 파일명이 다름 — 실제 작성 시 지시서 파일명을 따르되 프롬프트 명명도 병기 검토

### 재개 절차(다음 세션)
1. ERP_API_CONTRACT.md 전체 정독(대용량 — 세션 초반에 수행) + SAMPLE json 구조 파악
2. 32개 dataset_id 목록과 P0/P1/P2 분류표 추출 → 기존 모델 매핑표 작성(app/db 모델, b2b sales/purchases/expenses/products/customers/inventory, b2c accounts/transactions 기반)
3. 읽기 전용 API 라우터 신규 생성(api/v1/integration 등) — 기존 인증 deps 재사용
4. P0부터 구현+핵심 테스트(인증·기업 격리·페이지 정렬/총계·정상 0건·중복 대사)
5. 실제 호출 검증 후 전달 문서 2종 작성
- 최소 수정 원칙, 기존 ERP 기능 보존, 실데이터 쓰기 금지


---

## ERP 연동 API 구현 완료(2026-12-10)

- `/api/erp/v1` capabilities·snapshots/latest·areas/{area_key} 읽기 전용 API 구현(integration.py 신규)
- 32종 데이터셋: available 6·partial 7·unsupported 19 — 제조·금융 기능 부재분은 정직하게 미지원 명시
- 인증: ERP_INTEGRATION_TOKEN Bearer(.env), 기업=워크스페이스 ID, COMPANY/SOLE_PROPRIETOR만
- 스냅샷: 인메모리 불변 캐시 TTL 600s·만료 409(단일 프로세스 제한 명시)
- 실제 호출 검증: 인증 401/기업 404/격리 403, ws 28 실데이터 정합성 확인
- 전달물: docs/ERP_API_IMPLEMENTATION_RESULT.md + ERP_API_ACTUAL_RESPONSE.json(비식별)

## 7단계 착수 체크포인트(2026-12-10) — 전체 프로젝트 최종 마무리

### 작업 대상 검증
- 실제 경로 `D:\projectsi-erp-platform`, 프로젝트 AI ERP Platform / 서비스 AI Integrated Automation Platform 확인.
- 현재 단계는 6단계 전체 기능 착수 상태이며 `/api/erp/v1` 긴급 삽입 연동 API는 완료된 상태.
- 요청 단계는 7단계 전체 마무리. dayribbon 및 다른 프로젝트는 수정 금지, 연동 회귀 검증 대상으로만 사용.

### 확인한 현재 위험/과제
- `/api/erp/v1`은 단일 `ERP_INTEGRATION_TOKEN` Bearer 구조이며 토큰-기업 매핑이 없음.
- 스냅샷은 인메모리 `_snapshots`에 저장되어 서버 재시작/다중 프로세스에서 소실·불일치 가능.
- 연동 API 접근 감사 기록, 토큰 만료/폐기, 요청 제한이 아직 없음.
- Alembic versions는 여러 브랜치가 있으므로 신규 revision 추가 전 현재 head/down_revision 그래프를 먼저 확인해야 함.

### 다음 재개 순서(중복 구현 금지)
1. `alembic heads`와 기존 마이그레이션 그래프 확인 후 `integration_clients`, `integration_snapshots` 최소 테이블 추가 설계.
2. 기존 `audit_logs`를 재사용해 연동 API 접근 감사 기록 추가.
3. 단일 토큰을 해시 저장된 연동 주체 + 허용 워크스페이스 목록 + 만료/폐기 구조로 전환하되 기존 환경변수 토큰의 안전한 개발 마이그레이션 절차 유지.
4. 스냅샷 rows/metadata를 DB에 저장해 서버 재시작 후 TTL 내 조회 가능하게 하고, snapshot 소유 주체/기업/만료를 검증.
5. 통합 테스트를 보강해 타 기업 접근, PERSONAL 차단, 만료/폐기, 토큰 없음, 스냅샷 재시작 복구를 검증.
6. 이후 dayribbon 읽기 전용 회귀, 개인용 BI/알림, AI 품질, UI, TiDB/운영 준비를 순서대로 진행.

### 완료하지 않은 사항
- 7단계 구현 코드는 아직 수정하지 않음.
- 전체 테스트는 아직 재실행하지 않음.

## 2026-12-10 — 7단계 중간 구현 체크포인트 (연동 보안·알림)

### 실제 완료
- Alembic 단일 head 확인 후 연동 보안/영속 스냅샷 migration `g6h7i8j9k0l1` 추가 및 dev.db 적용.
- migration 적용 전 `dev.db.backup-7-20261210-integration` 백업, 복사 DB upgrade/downgrade/re-upgrade 검증 완료.
- 외부 ERP 연동 API를 연동 주체별 토큰 해시, 허용 기업 ID, 만료/폐기, 요청 제한, DB 영속 스냅샷, `audit_logs` 감사 기록 구조로 변경.
- production에서는 legacy 환경변수 토큰 자동 생성 차단. `.env`/환경변수 설정은 `Settings.erp_integration_*`로 연결.
- 운영자용 `backend/manage_integration_clients.py` 추가(토큰은 생성 시 한 번만 출력, DB 해시 저장, list는 비밀값 미출력).
- 연동 API 대상 테스트 9개 통과. 실제 8001 서버 HTTP 검증 통과: capabilities 200/32개, snapshot/area 200, wrong token 401, 미허용 기업 403, PERSONAL 403.
- 서버 재시작 후 동일 snapshot_id 조회 성공(영속성 확인). rate limit은 61번째 요청부터 429 확인.
- 내부 알림 모델/API/migration `h7i8j9k0l1m2` 추가 및 dev.db 적용. 적용 전 `dev.db.backup-7-notifications` 백업 및 복사 DB 검증 완료.
- 내부 알림 프론트 벨 드롭다운 구현. 미완료 할 일 마감/지연 알림 자동 생성, 개별 읽음/모두 읽음 지원.
- 프론트엔드 development build 통과.

### 주의/미완료
- 연동 테스트가 생성한 test-* integration client와 검증용 snapshot/audit row를 삭제하지 않음(사용자 데이터 삭제 금지 원칙). 운영 전 정리 여부는 별도 승인 필요.
- rate limit은 현재 프로세스 내 메모리 기반이다. 다중 워커/TiDB 운영에서는 DB/Redis 기반 공유 제한으로 보강 필요.
- 개인용 BI는 기존 구현 확인만 했고 추가 회귀는 아직 수행하지 않음.
- AI 정확도/성능, 전체 UI/UX, TiDB 실접속, 전체 통합/보안 테스트, 최종 문서와 `PROJECT_FINAL_REPORT.md`는 아직 미완료.
- 8001 테스트 uvicorn은 백그라운드로 실행 중일 수 있음. 다음 세션에서 종료 또는 재사용 여부 확인.



## 2026-12-10 — 7단계 중간 체크포인트 (연동 데이터셋 보완·dayribbon 회귀)

### 실제 완료
- 연동 데이터셋 보완(기존 ERP 실데이터만 사용, 생성 없음):
  - `purchase_orders`: 발주 라인(`purchase_items`+상품 단위)을 `lines`로 제공, material_id/ordered_qty/unit/unit_price/amount_contract_currency/scenario_status 채움. 상태는 available→partial로 정정(다중 자재는 lines 참조 안내).
  - `receipts`: 입고 헤더의 items JSON을 라인으로 전개해 material_id/received_qty/unit 채움. 미입고 발주 잔량은 `status=expected` 예정 입고로 표현.
  - `cash_flow_events`: unsupported→partial. 실제 수금(`sales_payments`, inflow/receivable)과 비용 지출(`expenses`, outflow/obligation)만 제공. 고유 aggregation_key, confirmed=true, forecast_included=false, scenario_status=historical. 계좌/예정 원장은 없으므로 생성하지 않음.
  - production/loan/workforce/foreign_exposures 등 원천 테이블이 없는 데이터셋은 unsupported 유지(외화는 전부 KRW 확인).
- 연동 테스트 격리 수정: `token_hash` UNIQUE 제약과 실행 중 서버의 legacy 해시 갱신으로 테스트가 외부 상태에 따라 실패하던 문제를, 테스트 전용 클라이언트(`test-main-client`/`test-main-token`) 명시 upsert로 해결. 빈 영역 단언은 production 영역으로 변경, cash_flow는 부분 지원 구조 검증으로 현실화.
- 테스트 2회 연속 9 passed(멱등).
- 실제 8000 서버 HTTP 검증 통과: capabilities 200/32개, 상태 partial 정상 반영, snapshot/area 흐름 정상, purchasing 영역 purchase_orders 2·receipts 3, cash_flow 영역 cash_flow_events 2행(계약 필드 확인).
- dayribbon 읽기 전용 회귀: dayribbon `ExternalERPProvider` 실제 클래스로 라이브 연결 검증 성공(capabilities·snapshot·dataset_notes·integration_metadata 정상, dataset_summary available 5/partial 9/unsupported 18/error 0). dayribbon 파일·DB는 수정하지 않음.

### dayribbon 소유자 참고 사항(수정 아님, 안내용)
- dayribbon `erp_api_provider.py`의 "인메모리 스냅샷/production 비활성화" 주석·게이팅은 ERP 측 보안 보완(주체별 토큰 해시·영속 스냅샷·감사·요청 제한) 이전 기준. production 활성화 여부는 dayribbon 소유자 판단 사항.
- 데이터셋 상태값 변경(purchase_orders available→partial, cash_flow_events unsupported→partial)은 dayribbon이 범용 처리하므로 Breaking 아님을 확인.

### 주의/미완료
- 이전 체크포인트의 미완료 항목(AI 정확도/성능, 전체 UI/UX, TiDB 실접속, 다중 워커 rate limit, 전체 통합/보안 테스트, 최종 문서)은 여전히 진행 중.
- test-* integration client 및 검증용 snapshot/audit row는 삭제하지 않음(사용자 지시).


## 2026-12-11 — 7단계 중간 체크포인트 (보안 강화·다중 워커 rate limit·검증)

### 실제 완료
- JWT 비밀키 보안 강화: 기본값 `change-me-in-env`(16자) 사용 상태 해소 — `.env`에 48바이트 랜덤 키 설정, `validate_jwt_secret` 추가(production은 32바이트 미만/기본값 시작 차단, development는 경고). `tests/test_security_config.py` 5건 추가. 인증 회귀 포함 20건 통과.
- 다중 워커 요청 제한 보강: 프로세스 메모리 기반 rate limit을 DB 공유 카운터(`integration_rate_windows`, upsert 원자 증가, sqlite ON CONFLICT/mysql ON DUPLICATE KEY 분기)로 교체. migration `i8j9k0l1m2n3` 적용(적용 전 `dev.db.backup-7-20261211-ratewindows` 백업). 통합 테스트 10건 2회 연속 통과, 실제 HTTP 한도 2 기준 [200, 200, 429, 429] 확인.
- AI 비서 안정성: tests/test_assistant.py 12건 통과. 의도 정확도 87.5%(v3) 등 미달분은 오류가 안전 방향(needs_clarification)이고 규칙상 무제한 튜닝 금지이므로 백로그 관리 유지.
- AI 문서 자동화 회귀: test_analysis/ocr/files/reviews 89 passed·16 skipped(LLM 실환경 의존 skip).
- 브라우저 실측: 새 JWT로 로그인 정상, 좁은 viewport(모바일 폭)에서 로그인/앱 홈/AI 비서/AI 문서 화면 정상 렌더링 확인. `/login` 경로는 존재하지 않고 인증 페이지는 `/`임을 확인(앱 오류 아님).
- `docs/ERP_API_ACTUAL_RESPONSE.json` 최신 실제 응답으로 재생성, `docs/ERP_API_IMPLEMENTATION_RESULT.md` 최신 구조로 전면 갱신.

### 주의/미완료
- 전체 회귀 테스트 실행 중 — 완료 후 TEST_REPORT 갱신 필요.
- TiDB 실접속은 자격증명 없이는 검증 불가 — 별도 승인 필요 항목.
- PROJECT_FINAL_REPORT.md 작성 미완료.


## 2026-12-11 — 7단계 최종 체크포인트 (전체 회귀 통과·최종 문서)

### 최종 검증 결과(실측)
- 백엔드 전체 회귀: **403 passed / 16 skipped / 14 deselected / 0 failed**(706초) — TiDB 실접속 제외(자격증명 없음)
- 프론트엔드 production build 성공(11.49초)
- 보안 감사: pip-audit 0건·pip check 통과·npm audit 0건
- 연동 API: 실제 HTTP capabilities/snapshot/429/영속성 검증, dayribbon Provider 종단 간 성공

### 완료한 최종 문서
- `docs/PROJECT_FINAL_REPORT.md` 신규 작성 — 전체 프로젝트 최종 보고
- `docs/TEST_REPORT.md` 7단계 최종 회귀 섹션 추가
- `docs/ERP_API_IMPLEMENTATION_RESULT.md` 전면 갱신 + `ERP_API_ACTUAL_RESPONSE.json` 실측 재생성
- `docs/API_SPEC.md` 연동 섹션 최신화, `docs/DEVELOPMENT_ROADMAP.md` 7단계 상태, `docs/IMPLEMENTATION_BACKLOG.md` 7단계 처리 결과
- `docs/진행일지/2026-12-11_7단계_진행일지.md`, `docs/산출물/7단계_전체마무리_산출물.md` 작성

### 미완료(승인·환경 필요 — 정직한 기록)
- TiDB 실접속 검증: 자격증명 필요, 별도 승인 후 진행
- 운영 인프라(HTTPS·백업/모니터링·다중 인스턴스)·실제 배포: 사용자 승인 없이 수행하지 않음
- AI 정확도 잔여 한계: 백로그 관리(무제한 튜닝 금지 규칙)


## 2026-12-11 — 최종 확인 세션(사용자 요청 12개 항목)

- 수치 정합성: 404→403은 TiDB 제외·OCR skip·신규 테스트 조합으로 정확히 설명됨(404+15-16=403)
- skip 16건 전원 `test_ocr.py` OCR 엔진(Tesseract 미설치) — 이 PC 환경 원인
- 신규 검증 수행: frontend vitest 120 passed·tsc 0, 알림 테스트 4건 작성·통과, viewer/개인사업자 실브라우저 실측 완료
- 미수행(원칙·승인): real_llm 재실행(기존 14 passed 기록 활용), TiDB 실접속(자격증명 대기), 운영 인프라


---

## TiDB 연결 준비(2026-12-11) — 접속 정보 대기

### 완료된 사전 검증
- dev.db 백업: `backend/backups/dev_backup_pre_tidb_2026-12-11.db`(1.68MB) — 연결 변경 전 복구 가능 상태 확보
- 연결 구조: 기존 TiDB 대응 설계 확인(db_host 설정 시 mysql+pymysql URL 자동 생성, TLS CA·pool_pre_ping·pool_recycle) — URL 생성 오프라인 검증 통과
- 드라이버: PyMySQL 1.2.4 설치 확인
- 마이그레이션 체인: 21개 파일, 단일 head(i8j9k0l1m2n3), 끊어진 참조 없음
- 오프라인 SQL 생성 시도: batch_alter_table의 sqlite 반사(reflection) 요구로 중간 중단 — **오프라인 미리보기 불가, 실접속 검증 필수**(live 환경에서는 정상 동작 예상). 중간까지 생성된 SQL에 TEXT DEFAULT·초장 인덱스 없음, JSON 컬럼은 TiDB 기본 지원
- alembic check 드리프트: SQLite 반사 노이즈 다수 + 실추정 2건(assistant_pending_actions.last_editor_id FK, personal_documents file_id FK) — 실제 TiDB 적용 후 재평가 예정
- TiDB 테스트 9건 구조 확인: DB_HOST 설정 시 자동 활성화, 테스트 데이터 자체 정리

### OCR 실엔진 복구 완료(승인된 다운로드)
- kor.traineddata 12.5MB(tessdata_best 공식) 다운로드 — 시스템 폴더 쓰기 불가로 프로젝트 로컬 `backend/tessdata/` 구성(eng·osd 복사 포함, 기본 설정 tessdata_dir=./tessdata와 일치)
- 검증: tests/test_ocr.py **21 passed / 0 skipped** — test_korean_receipt_ocr_e2e 한국어 실엔진 개별 통과 확인(이전 PC 미설치로 skip되던 16건 포함 전부 실행)

### 대기 중(사용자 작업 필요)
- TiDB Cloud Serverless 테스트 클러스터 생성 + 테스트 DB(ai_erp_test 권장) + .env 입력 — 절차는 MULTI_PC_SETUP_GUIDE.md에 기록됨
- 입력 완료 후: TLS 연결 검증 → upgrade/downgrade/재-upgrade(테스트 DB 한정) → TiDB 실접속 테스트 9건 → 금액 정합성 교차 검증


---

## TiDB 실접속 검증 완료(2026-12-11)

### 연결·마이그레이션(테스트 DB ai_erp_test 한정, 운영 ai_erp 미접속)
- TLS 인증서 검증 활성 상태로 연결 성공 — TiDB v8.5.3-serverless, TLS 암호화 활성 확인, SELECT DATABASE()=ai_erp_test 일치 확인 후에만 쓰기 작업 수행
- 마이그레이션 21개 전체 적용(head i8j9k0l1m2n3) — 테이블 41·인덱스 262·UNIQUE 33·FK 88(tidb_enable_foreign_key=1 강제), 금액 decimal(15,2) 정확
- downgrade base(테이블 1개만 잔존) → 재-upgrade(21개·41 테이블 복원) 왕복 검증 통과 — 폐기 가능 테스트 DB에서만 수행

### 발견·수정한 오류
1. **JSON 컬럼 server_default TiDB 비호환**(6곳: ocr_jobs pages/warnings, ai_analyses doc_type_candidates/extracted/evidence/warnings) — TiDB는 JSON 기본값 불가. ORM이 Python 기본값(default=list/dict) 제공 확인 후 마이그레이션에서 server_default만 제거(의미 변경 없음, sqlite 영향 없음)
2. **test_tidb_live.py 9건은 한 번도 실행된 적 없던 테스트**(항상 skip) — 실행해보니 설계 결함 3건: 초기 데이터 미커밋 상태 rollback으로 전량 소실 → commit 추가, Invitation 실제 스키마(token/expires_at)와 불일치, AuditLog resource→entity_type — 수정 후 통과

### TiDB 실접속 테스트 9건 전부 통과(10.25s)
연결/버전, TLS, PK/FK/UNIQUE/NOTNULL 강제, CHECK, JSON/Decimal/날짜/한글, 트랜잭션, 동시성 갱신, 풀/타임아웃, 코어 모델 CRUD

### 추가 실접속 검증(테스트 데이터 사용 후 정리, 잔여 없음 확인)
- Decimal 합산 정합성 TiDB=SQLite 기대값 일치(1,425,390.25), 한글+Decimal 왕복 무결
- 트랜잭션 롤백 원자성(PK 충돌 시 전량 롤백), FK 격리 강제(고아 레코드 차단)
- integration_rate_windows 원자적 증가 0→5 + 동일 윈도우 UNIQUE 차단(DB 공유 rate limit 동시성 기반 확인)
- integration_snapshots·notifications 테이블 정상
- 서버 TiDB 기동 검증(포트 8010 임시): /api/v1/health ok, /api/v1/health/db **db=connected·db_kind=mysql**, 연동 API 인증(무인증 401)·company_id 검증(미존재 404) 정상 — 빈 테스트 DB라 업무 데이터 응답은 미검증

### alembic check 드리프트 재평가(TiDB 기준)
- 인덱스/UNIQUE 표현 차이 다수는 MySQL introspection 노이즈로 확인(동일 제약의 표현 차이)
- 실항목: ai_analyses.cost_krw FLOAT/Double, assistant_pending_actions.last_editor_id FK 부재, assistant_tool_runs·document_types 인덱스 부재 — **SQLite에도 동일하게 존재하는 선행 드리프트**(TiDB 특유 아님) → 백로그 등록, 운영 전환 전 신규 마이그레이션으로 정리 필요

### 환경 보존
- dev.db 1,683,456 bytes 백업과 동일(미변경), .env 무수정(DB_HOST 없음=sqlite 유지), .env.tidb 별도 로드 방식으로만 테스트 환경 구성
- 운영 DB ai_erp 미접속, 비밀번호·접속 문자열 미출력, tessdata·OCR 환경 무변경


---

## TiDB 운영 DB 전환(2026-12-11)

### 스키마 드리프트 4건 처리(신규 마이그레이션 j9k0l1m2n3o4)
- last_editor_id FK·assistant_tool_runs 인덱스 2종·document_types 인덱스: 모델 선언과 실제 스키마 불일치 확인 → 신규 마이그레이션 1개로 정합(기존 마이그레이션 무변경)
- cost_krw·ocr_jobs.confidence FLOAT→DOUBLE: SQLAlchemy 2.0 float 추론 타입 불일치 해소
- personal_documents.file_id: c4f1a2b3d4e5 마이그레이션이 FK를 이미 생성했으나 모델 선언 누락 → 모델에 ForeignKey 추가(스키마 변경 없이 드리프트 해소)
- 잔여 alembic check 항목은 integration 테이블 uq/ix 인덱스 표현 차이 — MySQL introspection 노이즈로 확정(제약 실제 강제됨, 테스트로 검증)
- 결과: 실드리프트 전부 해소, JSON server_default 6곳 수정은 sqlite/TiDB 모두 호환(ORM Python 기본값 유지)

### 업무 흐름 실검증(ai_erp_test, 실제 API/TestClient, 가상 데이터)
- **11/12 + 연동 4항목 전부 통과**: 매출 생성(33,000)→부분 수금(10,000)→미수금 23,000 정확 / 초과 수금 차단 / 매입→확정→부분 입고→재고 100→104 / 개인 수입 50,000·지출 23,500→잔액 126,500 정확 / 타 기업 ws 접근 차단(404)·기업B에서 기업A 데이터 비노출
- 연동 API: 허용 기업 스냅샷 200·DB 영속화 확인·areas 조회 200 / 미허용 기업 403·무인증 401 — DB의 integration_clients가 인증 source of truth
- 참고: 테스트 DB 가상 데이터는 검증 후 downgrade/재-upgrade로 전량 초기화(폐기 가능 DB에서만)

### 운영 DB ai_erp 전환
- 사전 확인: 빈 신규 DB(테이블 0) + SELECT DATABASE() 대상 검증 후 적용
- 마이그레이션 22개 전체 적용 — head j9k0l1m2n3o4, 테이블 41·FK 89, users 0건(테스트 데이터 미복사 확인)
- 운영 health 검증(임시 포트): /health env=production, /health/db connected·db_kind=mysql — 검증 후 종료
- 운영 환경파일 .env.tidb.prod 준비(비밀번호 미기입·APP_ENV=production·gitignore 등록) — 실제 운영 적용은 별도 승인
- **미완료**: 운영 전용 최소권한 계정(현재 root 공유) — 생성·권한 분리는 별도 승인 필요
- 로컬 개발 환경 보존: .env 무수정 sqlite 유지, dev.db/storage 무변경, 백엔드(:8000 sqlite)·프론트엔드(:5173) 정상 실행


---

## 운영 전용 계정 및 보안 검증(2026-12-11)

### 계정 생성 — TiDB Cloud Serverless 제약 확인
- Serverless는 계정명 접두사 강제(`<클러스터접두사>.<이름>`) — 규칙 발견 후 `<클러스터접두사>.ai_erp_app` 생성
- 최소권한: `GRANT SELECT,INSERT,UPDATE,DELETE ON ai_erp.*` — USAGE 외 전역 권한 없음, DDL 없음, 타 DB 없음, 권한 재부여 불가
- 권한 분리: 런타임은 전용 계정, 스키마 변경(마이그레이션)은 root 유지 — 역할 분리 확정
- 비밀번호: 28자 생성형, .env.tidb.prod에만 기록(채팅·로그 미출력), DB_USER=전용 계정으로 갱신 완료

### 검증 결과
- 운영 계정: TLS+호스트 검증 연결 PASS, SELECT PASS(users 0 유지), DDL 거부 PASS(1142), 타 DB(ai_erp_test) 접근 거부 PASS
- 테스트 계정(aitest_app, 동일 권한 형태를 ai_erp_test에): SELECT/INSERT/UPDATE/DELETE 왕복 전부 PASS + DDL 거부 — 최소권한으로 앱 기능 충분 확인(잔여 데이터 없음)
- 운영 계정으로 앱 기동: /health/db connected·mysql·production 정상
- ERP areas rows 잔여 항목 해소: 응답 키는 `records` — 실데이터(매출 110,000)가 스냅샷→areas에 정확히 포함됨을 TiDB에서 확인(이전 rows=0은 검증 스크립트 파싱 오류, API는 정상이었음)
- Git 제외 점검: .env·.env.tidb·.env.tidb.prod 모두 gitignore 등록 확인(비밀번호 파일 커밋 방지)
- 테스트 DB: areas 검증 데이터 포함 전량 downgrade/재-upgrade로 재초기화


---

## GitHub 업로드 사전 검증(2026-12-11) — 초기화/커밋 없이 점검만

- Git 저장소 없음 확인(프로젝트·상위·루트 모두 .git 부재 — 상위 저장소 오연결 위험 없음)
- .gitignore 보완: .venv2/·dev.db*(백업 파일 다수)·backend/backups/·dev_backup*·.pytest_tmp/·*.traineddata·*.exe·임시 산출물 — **dev.db만 등록돼 있어 백업 DB 10여 개가 누출될 뻔한 결함 수정**
- 업로드 예상: 530개 파일·약 5MB·1MB 초과 파일 없음
- 민감정보 스캔: 하드코딩 비밀값 없음(플레이스홀더만). docs의 TiDB 실호스트·계정 접두사는 일반화 처리. JWT 시크릿·DB 비밀번호·연동 토큰은 .env 계열에만 존재(전부 제외 확인)
- CA 인증서 isrgrootx1.pem은 공개 루트 CA — 커밋 안전, 비밀키 아님
- README 현재 상태를 실제(1~7단계 완료·TiDB)로 갱신, tessdata 미포함 안내 추가
- Render 배포 설정 파일 없음 — 배포 미수행, 생성도 아직 안 함


---

## GitHub 저장소 연결(2026-12-11)

- 계정 tjdrms8353-spec, 동명 저장소 부재 확인 후 신규 생성 — **Private**, 기본 브랜치 main
- 최초 커밋 558개 파일(30dd799) — 스테이징 전 최종 검사: .env 계열·dev.db·백업·storage·venv·node_modules·traineddata 전부 미포함 확인, 콘텐츠 스캔 잔여는 테스트 더미 비밀번호뿐
- PC별 개인 파일(레지스트리 스크립트·.devin 로컬 설정)은 제외 분류 후 언스테이징 — 로컬 파일은 보존
- main push → develop 생성·push → 로컬 작업 브랜치 develop 전환 — 세 참조 동일 커밋 확인
- git safe.directory는 환경변수로만 우회(글로벌 설정 미변경)


---

## Render Docker 배포 설정(2026-12-14)

- backend/Dockerfile: python:3.12-slim + tesseract-ocr-kor/eng 시스템 패키지(kor traineddata git 미포함 대체), TESSDATA_DIR 시스템 경로 지정, Render ${PORT} 확장 uvicorn — 자동 마이그레이션 의도적 미포함(최소권한 계정 DDL 불가, 권한 분리 원칙 — 배포 후 root로 alembic upgrade head 별도 실행)
- backend/.dockerignore: .env 계열·dev.db·backups·storage·venv·tests·tessdata 이중 방어 제외(certs 공개 CA는 포함)
- 검증: 정적 검사(PORT·kor팩·CA 포함) 통과, 회귀 17 passed — docker 미설치로 로컬 빌드는 미검증
- Render 필요 환경변수: DB_HOST/DB_PORT/DB_NAME/DB_USER(최소권한)/DB_PASSWORD/DB_SSL_CA(./certs/isrgrootx1.pem)/DB_SSL_VERIFY·JWT_SECRET·APP_ENV=production·CORS_ORIGINS·LLM_PROVIDER(rules 또는 외부)·ERP_INTEGRATION_TOKEN·ERP_INTEGRATION_ALLOWED_COMPANY_IDS


---

## Render 배포 오류 수정(2026-12-14)

- 원인: .gitignore의 `storage/`(경로 무제한 패턴)이 업로드 폴더뿐 아니라 **소스코드 backend/app/services/storage/ 모듈까지 제외** — git 미추적 상태로 GitHub·Docker 이미지에 누락돼 ModuleNotFoundError 발생. backend/.dockerignore도 동일 결함
- 수정: gitignore /backend/storage/ ·dockerignore /storage/ 로 실제 업로드 폴더만 제외하도록 앵커링 — storage 모듈 3개 파일(__init__·base·local) 추적 복구
- 전수 점검: backend/app·alembic·frontend/src의 로컬 소스와 git 추적 비교 — 다른 누락 모듈 없음 확인, backend/storage(실제 업로드 데이터)는 여전히 미추적 유지
- 검증: 모듈 import·앱 로드 PASS, 파일/연동 테스트 38 passed — Linux 실제 Docker 빌드는 미검증(로컬 docker 미설치)

## 2026-12-14 Render 배포 오류 통합 수정

- 반복 배포 실패(80c9875/a085470/4614e4b) 통합 분석 — 실제 Render 로그 접근 불가로 로컬 운영 재현 검증
- 발견·수정: ① startup의 중단작업 복구/워커 시작이 DB 예외 시 서버 기동 전체 실패 → 예외 로깅으로 감싸 기동 유지(/health/db는 disconnected를 정직 보고) ② OCR·analysis 워커 polling DB 예외 미처리로 조용히 사망 → 예외 처리·재시도 대기 ③ production에서 DB_HOST 미설정 시 sqlite 자동 전환 위험 → fail-fast 가드(명확한 로그 후 기동 실패) ④ requirements에 dev/test 패키지 혼재 → requirements-dev.txt 분리(7개 이동)
- 검증: unreachable DB에서 /health 200·/health/db disconnected·오류 로그 명확, TiDB test 기동 connected, DB_HOST 없는 production 기동 실패+원인 로그, 클린 체크아웃 전체 import PASS, 회귀 423 passed, 프론트 build PASS

## 2026-12-14 운영 프론트·백엔드 통신 오류 통합 수정

- 실측: 백엔드 health/db connected(TiDB 정상), CORS preflight 400 `Disallowed CORS origin` — 배포 JS의 API 주소·경로는 정확, localhost 잔존 없음
- 원인: ① CORS_ORIGINS 후행 슬래시 등 형식 불일치 시 origin 매칭 실패(브라우저 Origin은 슬래시 없음) ② 타임아웃 15초 — 무료 콜드스타트(최대 50초+)에서 첫 요청 실패 ③ SPA 리라이트 미설정으로 심층 경로 404(대시보드 설정 필요)
- 수정: cors_origin_list 후행 슬래시 정규화, 프론트 TIMEOUT 60초
- 검증: 정규화 단위 확인, 백엔드 31 passed, 프론트 120 passed·build PASS

## 2026-12-14 Render 운영 환경 통합 검증(실측)

- 실제 운영 사이트·API 대상 검증(격리 테스트 계정 [TEST] 접두사 데이터만 사용)
- PASS: health/db(TiDB mysql connected), 회원가입·로그인·갱신·로그아웃, 워크스페이스 3종(PERSONAL/SOLE_PROPRIETOR/COMPANY), 거래처·상품·매입 확정·부분 입고 4/10→재고 4.000, 매출 issue→부분 수금→partially_paid·초과 수금 차단(400), 부가세 포함 금액 정합(5500-2000=3500 정확), 기업A↔B 격리(목록 0건·단건 404), 개인 수입·지출·잔액 127000.00 정확, 일정·할일·알림, AI rules 도구 13개·provider available, PNG 업로드→다운로드 바이트 왕복, OCR job 202→completed(워커 정상), ERP 연동 무인증 401, SPA 새로고침 200(리라이트 적용 확인), warm 응답 0.3~0.4s
- 확인된 환경 특성: 미리보기 엔드포인트는 네트워크 오류 1회(재확인 필요), 한국어 OCR은 파이프라인 정상이나 한글 이미지 미검증, 운영 파일 저장소는 ephemeral(재배포 시 유실 가능)

## 2026-12-14 Gemini 연동 준비(운영 AI 복원)

- 기존 구조: llm/base.py Provider 추상화 + external 게이트(LLM_EXTERNAL_ENABLED+LLM_API_KEY)가 이미 존재 — 해당 게이트 재사용
- GeminiProvider 추가(llm/gemini.py) + complete() 일반화(ollama/gemini 분기) — REST generateContent, 추가 의존성 없음(httpx 기존)
- 안전 설계: 입력 gemini_max_input_chars(12000) 절단으로 외부 전송 최소화, 429 무료할당량 초과 시 재시도 없이 LLM_RATE_LIMITED, 키 오류/타임아웃 명확 구분, 유료 전환 경로 없음
- 도구 영향 없음 확인: 조회 20개·실행 9개는 서버 등록 도구 — LLM은 의도 분류만 담당. rules는 8+5 패턴만 인식하지만 실LLM 시 전체 도구 선택 가능 구조(기존 설계)
- 승인 보안 불변: proposals/approve/execute 분리·멱등성·격리 회귀 77 passed 유지
- 검증: test_gemini_provider.py 8 passed(게이트 차단·페이로드·절단·429·타임아웃·rules 유지), 미리보기 실측 200 image/png 정상(이전 오류는 검증 클라이언트 일시 문제)
- 미지원 명시: Gemini 문서 분석 analyze()는 미구현(비서 경로만) — LLM_ANALYZE_UNSUPPORTED 반환
- 주의 기록: Gemini 무료 티어는 전송 데이터가 Google 제품 개선에 사용될 수 있음(공식 가격 문서) — 적용 여부는 사용자 승인 필요

## 2026-12-14 Gemini 검증 환경 준비 + 민감정보 마스킹

- 검증 전용 `.env.gemini` 생성(키 미기입) — .gitignore 등록 확인(기존 패턴 `.env.*.local`만으로는 미커버라 명시 추가)
- 민감정보 마스킹 계층 추가(llm/redact.py): 주민번호·사업자번호·이메일·전화·카드·계좌·토큰 패턴 치환 후 Gemini 전송 — 글자 수 절단과 별도 이중 방어. 금액·이름·거래처명 등 비정형은 마스킹 불가(잔여 위험 문서화)
- analyze() 구현 방안 확정: 문서 OCR 텍스트도 동일 마스킹 후 Gemini generateContent로 문서유형 분류+필드 추출(JSON 스키마 기존 pv2/sv1 재사용) — 비서 경로 안정 후 단계적 적용 권고
- 과금 방지 구분: 코드는 무료 호출만 수행(유료 전환 경로 없음)하나 실제 과금 발생 가능성은 Google 프로젝트의 결제 계정 연결 여부가 결정 — 무료만 쓰려면 GCP 프로젝트에 결제 계정을 연결하지 않는 상태 유지 필요(코드 통제 범위 밖)

## 2026-12-14 Gemini 실제 API 연결 및 전체 AI 기능 검증

- 모델 실측: gemini-2.5 계열은 신규 키에 폐기(404) — gemini-3.1-flash-lite 선정(GA lite, 1~2초 응답, JSON 정확). flash-latest 별칭보다 고정 버전 채택(결정적 동작)
- 조회 도구 20/20 실검증 — 완료된 모든 질의에서 정확한 도구 선택(초기 실패 9건은 무료 RPM 초과로 인한 것, 간격 두고 재검증 전부 통과)
- 실행 도구 9/9 — 전부 승인 대기 제안으로만 생성(자동 실행 없음). 승인(expected_version 필수 낙관적 잠금)→실행(confirm 필수)→실제 등록 확인(거래처 1→2). 재실행은 동일 실행 ID 반환(멱등), 미승인 실행 409 차단
- analyze() 구현 및 실검증 — 가상 세금계산서 doc_type=tax_invoice·공급자·합계 77000 정확, 마스킹 적용
- 무료 제한 실측: 버스트 시 429 발생(11건 관측) — 간격 두면 정상. 운영 시 사용자 간 다수 동시 사용 시 큐잉 고려 필요
- 회귀: gemini 10 + execution/proposals 44 passed 유지. 임시 검증 데이터 전량 삭제

## 2026-12-14 운영 AI 비서 오류 수정 — TiDB NULLS LAST 미지원

- 실측 재현: 운영에서 GET /assistant/conversations 500 INTERNAL_ERROR(POST·provider 정상) — 원인은 TiDB가 `NULLS LAST` 구문 미지원(오류 1064, ai_erp_test에서 직접 확인)
- 동일 결함 4곳 수정: conversations 목록, sales/purchase 조회 도구, todo 정렬 — `col IS NULL ASC + col 정렬` 호환 패턴으로 교체(SQLite/TiDB 공통 동작, TiDB 실쿼리 검증 PASS)
- UI 정합 수정: AI Provider 라벨·제공자 중립 안내·승인 기반 자동화 설명·조회 도구 직접 실행 owner/admin 전용·오류 코드 구분(TIMEOUT 콜드스타트 안내·INTERNAL_ERROR·LLM 계열)·외부 AI 전송 경고 배너(ollama/rules 외 provider 시)
- 검증: backend assistant 38 passed, frontend 11 passed·build PASS

## 2026-12-14 외부 AI 서버 강제 차단 정책 구현

- 요구사항 반영: 비정형 민감정보 보호 불가 → 외부 AI는 격리 검증 환경(AI_VERIFICATION_ENV=true)에서만 허용
- get_provider 강제 정책: gemini 설정이어도 검증 환경 플래그 없으면 rules로 대체(경고 로그 — 은폐 아닌 명시 정책). UI 승인·환경변수(LLM_PROVIDER)만으로 우회 불가
- 운영 Render는 rules로 동작 — Gemini 실사용은 로컬 격리 검증 환경 전용
- 테스트: 차단·허용 양방향 12 passed

## 2026-12-14 운영 배포 검증(커밋 8d5e1cb) + 잔여 설계 충돌 발견

- 운영 실측: 대화 목록 200(500 해결)·생성 201·기록 조회 200, provider=rules(검증환경 아님 → gemini 강제 차단 정책 의도대로 동작)
- 발견 충돌: assistant ask 파이프라인은 실제 LLM(ollama/gemini) 필수 — rules에서는 의도분류 불가로 LLM_NOT_REAL 실패. 운영에서 외부 AI 차단 시 대화형 질의응답 불가(도구 목록·제안 구조는 존재). 정책 결정 필요: ① 운영 비서 미제공 수용 ② rules 전용 응답 파이프라인 구축(대규모) ③ Gemini 정책 재검토

## 2026-12-15 운영 AI 비서 설계 충돌 해결 — Gemini 구조 분리·가명화 파이프라인

- 구조 변경: Gemini는 '가명화된 명령 구조'의 의도 분류·도구 선택·파라미터 해석만 담당. 실제 데이터 조회·계산·답변 조합·업무 실행은 전부 서버 내부 처리
- 가명화 계층(pseudonym.py): 워크스페이스 엔티티(DB 조회) + 한국어 휴리스틱(기업 접미사·목적격 조사) + 금액/따옴표 이름 → 임시 식별자 치환, LLM 파라미터는 서버에서 원본 복원. 복원 매핑은 서버 메모리에만 존재
- 외부 전송 차단(구조적): 대화 기록·장기 요약·도구 실행 결과·OCR 원문은 gemini 경로에서 전송하지 않음 — 답변은 서버 템플릿 강제(force_template), 문서 분석은 rules 내부 강제, 문맥 라인 비전송
- 429·타임아웃 시 rules 내부 분류로 안전 대체(LLM_RATE_LIMITED 등) — 실패 은폐 없이 rule_meta에 기록
- 실검증(가상 데이터·실제 Gemini 호출): 조회 "이번달 매출 얼마야?" completed + 내부 데이터 답변, 외부 페이로드에 실제값 0건. 쓰기 "한빛가상상사 거래처 등록" → 제안 생성·가명 복원·승인 전 미변경·승인 후 실행 등록 확인
- 잔여 위험(문서화): 휴리스틱에 걸리지 않는 신규 고유명사 표기는 누락 가능 — 완전 보장 불가, 백로그 관리

## 2026-12-15 운영 반영 완료(커밋 4d0e45f) — AI 비서 정상 복원 실측
- 운영 실측 19/20 PASS: provider=gemini 실사용, "이번달 매출 얼마야?" completed(real_llm=True), 대화 목록/생성/기록, B2B·B2C 조회, 제안→승인→실행 등록·중복방지 전부 정상
- 1건 FAIL은 검증 스크립트의 매출 생성 페이로드 형식 오류(제품 결함 아님 — sales 조회 API 정상)

## 2026-12-15 AI 비서 사용성 개선 + 영속 저장소 준비
- 답변 템플릿 전면 개선: 내부 도구명·DB 컬럼명 제거, 한국어 도구명/금액 쉼표/데이터없음 구분/행 요약
- 거래처 등록 실패 원인 확정: 가명화 휴리스틱이 업무 일반명사(거래처 등)까지 치환해 의도 파괴 — 업무 용어 화이트리스트 도입. 실제 Gemini로 "테스트상사라는 거래처를 등록해줘" 재검증: 제안 생성·이름 복원·페이로드 무결성 PASS
- 전송 버튼 세로쓰기 수정(shrink-0 whitespace-nowrap), 외부 AI 안내 정확화
- S3 호환 저장소 백엔드(s3.py) 구현 — SigV4 직접 서명, httpx만 사용, storage_backend=s3 시 활성. Cloudflare R2 무료 범위: 10GB/월·Class A 100만·Class B 1000만 작업, 송신 무료(공식 문서). 결제수단 등록 필요 여부는 계정 정책에 따라 달라 사용자 확인 필요

## 2026-12-15 최종 반영(e4707ac) + R2 연결 절차 안내

### Cloudflare R2 설정 절차(사용자 직접 — 계정 생성 필요)
1. cloudflare.com 가입 → R2 메뉴에서 버킷 생성(예: ai-erp-files) — 무료 범위: 저장 10GB·Class A 100만/월·Class B 1000만/월·송신 무료. 결제수단 등록 요구 여부는 가입 과정에서 확인(초과 과금 방지를 위해 무료 범위 알림 설정 권장)
2. R2 → Manage R2 API Tokens → 토큰 생성(읽기+쓰기, 해당 버킷 범위)
3. Render 백엔드 환경변수 입력:
   - STORAGE_BACKEND=s3
   - S3_ENDPOINT=https://<계정ID>.r2.cloudflarestorage.com (대시보드에 표시)
   - S3_BUCKET=<버킷명>
   - S3_ACCESS_KEY=<토큰 Access Key>
   - S3_SECRET_KEY=<토큰 Secret Key>
4. 기존 local 파일 호환: 운영 Render는 ephemeral이라 재배포 시 어차피 유실 — 전환 시점 이후 업로드분만 R2에 저장. 로컬 개발 SQLite/local은 영향 없음
5. 주의: 외부 저장소 연결 전까지 실제 기밀문서 업로드 금지(가상 문서만)

## 2026-12-15 운영 실측 완료(e4707ac)
- 10/11 PASS: 매출생성 페이로드 수정 확인(201), 3종 질문 자연어 답변+내부식별자 미노출, 거래처 제안→승인→등록·중복방지, 금액 표기
- OCR: 파이프라인 completed까지 확인 — 한글 합성 이미지 인식 텍스트 비어있음(잔여 분석 과제 — 영어 OCR은 기존 정상)

## 2026-12-15 R2 연결 준비 + 비용 제한 + 한국어 OCR 해결

- .env.r2 생성(빈 값 — 사용자 입력 대기), .gitignore 등록 확인, Docker .env.* 제외 확인
- 저장소 자체 제한 구현(quota.py): 총 용량 8GB(DB size 합계), 월간 쓰기 50만·읽기 500만 근사 제한 — 초과 시 STORAGE_CAPACITY/WRITE_OPS/READ_OPS_EXCEEDED 차단+사용자 안내. 애플리케이션 근사치이며 Cloudflare 실제 청구량과 다를 수 있음(대시보드 확인 필요) 명시
- 읽기 경로 호환: 파일별 storage_backend 기록값으로 해석 — R2 전환 후에도 기존 local 파일 조회 가능. 업로드 시 실제 백엔드 기록하던 하드코딩 수정
- 한국어 OCR 해결: 이전 '실패'는 검증 스크립트가 응답 필드명(full_text)을 잘못 읽은 오류 — 운영 실측 '테스트 문서 금액 10000' 정확 인식(신뢰도 96.2%). kor 언어팩 Dockerfile 포함 정상
- 인증정보 입력 위치: backend/.env.r2 — S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY 3개 입력 후 실제 R2 검증 진행

## 2026-12-15 R2 실제 연결 통합 검증 완료

- 실제 R2 API 왕복 검증: PUT/GET/HEAD/DELETE + SHA256 무결성 전부 PASS(API 6회 사용) — SigV4 직접 서명이 실제 Cloudflare R2와 호환 확인
- ERP 통합 10/10 PASS: R2 업로드/다운로드 무결성/미리보기/타 워크스페이스 404 차단/비인증 401/R2 파일 OCR/한국어 OCR completed("가상 세 금 계산서 5500")/OCR 참조 파일 삭제 409 차단(설계상 정상 — 증빙 보호)/미참조 파일 삭제 204/삭제 후 접근 404
- 읽기 카운터 DB 영속화: storage_usage_counters 테이블(migration storage_a1b2c3d4e5f6) — 프로세스 재시작 무관 원자 증가, 재시작 시뮬레이션 누적 확인
- 동시 업로드 용량 차단: 모의 임계값 4/4 동시 차단 PASS, 여유 시 허용 PASS
- 잔여 객체 방지: DB 등록 실패 시 storage.delete 보상 삭제 구현 확인(기존), 업로드 후 실제 저장 검증 존재
- 프로세스 재시작 후 유지: 검증 라운드별 별개 프로세스에서 동일 객체 지속 확인(R2 영속 특성)
- 테스트 객체 정리: 버킷 내 테스트 객체 6건 키 확인 후 전량 삭제, 잔여 0건(버킷은 검증 전 비어있었음)
- 확인된 설계 사항: 동일 해시 파일 중복 업로드 시 기존 파일 재사용(의도된 중복 방지), OCR 참조 파일은 삭제 차단(증빙 보호 정책)
- 애플리케이션 자체 제한(8GB/50만/500만)은 근사치이며 Cloudflare 실제 청구량과 다름 — 정확한 사용량은 R2 대시보드 확인 필요
- Render 적용 시 필요 환경변수: STORAGE_BACKEND=s3, S3_ENDPOINT, S3_BUCKET=ai-erp-storage, S3_ACCESS_KEY, S3_SECRET_KEY (미적용 — 별도 승인)

## 2026-12-15 R2 최종 운영 반영 (커밋 9f871da)

- TiDB(ai_erp_test) 마이그레이션 적용·롤백·재적용 전부 PASS, 10스레드 동시 증가 정합성 정확(누락 0) — 반환값 중복은 과대측정 방향이라 제한 차단은 보수적으로 안전
- TiDB 용량 초과 차단 STORAGE_CAPACITY_EXCEEDED 확인
- 운영 배포 시 마이그레이션은 자동 적용되지 않음 — Dockerfile 주석상 기존 운영 방식은 Render Shell에서 `alembic upgrade head` 수동 실행. 카운터 테이블은 미적용 상태여도 읽기 제한 검사 시 자체 생성되지 않으므로 배포 후 반드시 마이그레이션 실행 필요
- 운영은 STORAGE_BACKEND 미설정(local 기본) 상태에서 정상 동작 유지 — R2 전환은 사용자가 Render 환경변수 등록 후 이루어짐
- 운영 파일 유실 위험: Render ephemeral 특성상 재배포/재시작 시 local 업로드 파일은 유실됨(DB 기록만 잔존 가능) — R2 전환의 근거. 전환 후 신규 파일부터 영속화

## 2026-12-15 운영 DB 마이그레이션 적용 완료

- Render 무료 요금제는 Shell 미제공 — 로컬에서 .env.tidb의 root 관리 계정으로 ai_erp 대상 alembic upgrade head 실행(기존 운영 적용 방식과 동일)
- storage_usage_counters 생성 확인, 기존 데이터(users 23/workspaces 41/files 5) 무변경, 앱 계정(ai_erp_app) 신규 테이블 읽기·쓰기 권한 정상
- alembic/env.py 수정: DB 비밀번호의 % 문자가 configparser interpolation에서 오류를 일으키던 문제 — URL을 %%로 이스케이프해 설정하도록 수정(운영 적용의 전제 조건이었던 실제 버그)
- .env.tidb.prod는 앱 전용 계정(CREATE 권한 없음) — 마이그레이션은 항상 관리 계정으로 실행 필요

## 2026-12-15 운영 R2 최종 통합 검증 완료 (커밋 67d0ef1)

- 운영 실측 전부 PASS: R2 업로드(png/pdf)·다운로드 SHA256·미리보기·타워크스페이스 404·비인증 401·중복 재사용·한국어 OCR completed·R2 객체 생성·DB storage_backend=s3·읽기카운터 증가·공개접근 차단
- 재배포 영속성: 67d0ef1 push→자동 재배포 후 동일 파일 다운로드+SHA256 일치, 읽기 카운터 유지(4→6 증가) — ephemeral 문제 해결 입증
- AI 비서 운영 정상: completed + 자연어 템플릿 답변(비동기 pending→completed 폴링 필요 — API 응답 구조 user_message/assistant_message, 질문 필드명 content)
- PDF 미리보기 422는 보안 설계(다운로드만 지원) — 결함 아님
- 회원가입 시 기본 워크스페이스 자동 생성 — 파일은 생성 시 지정한 워크스페이스에 귀속(검증 스크립트 혼동 원인이었음)
- 정리: 테스트 파일 90001/90002·OCR job 1건 DB 삭제, R2 객체 2건 삭제(버킷 잔여 0), 기존 파일 5건·사용자 데이터 무변경

## 2026-12-15 서비스 소개 홈페이지·원클릭 데모·사용자 가이드 구현

- 문제: 최초 접속 화면이 로그인 — 비로그인 사용자가 서비스 파악 불가, 회원가입 없이 체험 불가(채용 담당자 체험 경로 부재)
- 원클릭 데모 백엔드: POST /api/v1/demo/login(개인/개인사업자/기업) — 방문자별 격리 워크스페이스+샘플 시드(24시간 만료), IP 레이트 제한, is_demo 플래그로 초대 등 제한 서버 강제. 공용 계정 공유 방식 배제
- 샘플 데이터 정합성: 매입 입고→재고 증가→매출 출고→부분입금 미수금 — 실제 업무 규칙과 일치하도록 구성
- 프론트엔드: `/` 비로그인 랜딩(서비스 소개 21개 항목), `/guide` 비로그인 가이드(20개 섹션), `/login` 분리, ERP는 /app 인증 영역 유지. DemoButtons 3종·데모 배너·OnboardingCard 추가
- 검증: 데모 통합(시드/격리 404/레이트 429/초대 차단 403/유형 422) PASS, TypeScript 컴파일 통과. 미인증 리다이렉트 변경(/login→/)으로 기존 테스트 1건은 새 설계 반영해 테스트 수정 — 제품 결함 아님
- 문서: README 재작성, USER_GUIDE.md·TECH_STACK.md·TROUBLESHOOTING.md 신규 작성, API_SPEC·TEST_REPORT·PROJECT_FINAL_REPORT 갱신
- 미검증: 운영 배포 후 데모 실측 — 배포 승인 후 검증 예정


## 2026-12-15 배포 전 추가 검증 — 데모 안전성 강화(실제 결함 3건 수정)

- 배포 전 검증에서 발견·수정한 실제 결함:
  1) 만료 데모 정리 실패 — _purge_workspace_data가 파일·OCR·모듈 등 FK 참조 행을 정리하지 않아 FK 제약 위반으로 만료 데모가 영구 잔류하던 결함. 메타데이터 FK 의존성 역순 일괄 정리+R2/local 저장 객체 물리 삭제로 재작성(저장소 누수 방지). test_cleanup_removes_only_expired_demo가 실제 FK 오류를 재현해 발견 — 테스트가 없었다면 운영에서 만료 정리가 동작하지 않았을 결함
  2) 만료 후 refresh 토큰 갱신 미차단 — refresh_tokens에 check_demo_user_active 추가(세션 연장 우회 차단)
  3) 데모의 추가 워크스페이스 생성 미차단 — 정리 범위 이탈 경로. create_workspace 서비스에 block_demo_restricted 추가
- 데모 전용 테스트 tests/test_demo.py 11건 작성·전부 PASS: 3종 시드/격리(멤버십 단일)/만료 401/refresh 차단/워크스페이스 생성 403/파일 5개 429/IP 레이트 429/전체 환경 수 상한 503/정리 시 실제 사용자 무접촉
- 확인된 기존 안전 구조: 연동 토큰은 production에서 환경 토큰 자동 생성 없음(사용자 발급 경로 부재), 외부 AI 전송은 전 사용자 가명화 강제(데모 임의 입력 원문 미전송), AI 화면 ProviderStatusCard로 gemini/rules 제공자 구분 표시
- 제한의 근사치 특성: IP 레이트는 인메모리(재시작 리셋) — DB 상한(DEMO_MAX_ACTIVE 30·AI 30회/환경·파일 5개/환경)이 최악 경우 방어. 동시 생성 경쟁으로 환경 수 상한 수건 초과 가능성은 잔여 근사치로 보고
- TiDB 검증: ai_erp_test 적용·롤백·재적용 PASS, 운영 ai_erp에 demo_c3d4e5f6a7b8 적용 — 기존 users 25 전부 is_demo=0 유지(오분류 없음), workspaces 45 유지


## 2026-12-15 운영 배포 완료 및 실측 검증 (커밋 de780b2)

- 백엔드 전체 회귀 **447 passed / 9 skipped / 0 failed**(데모 전용 11건 포함), 프론트엔드 120 passed, production build PASS 후 develop·main 동시 push(de780b2) — Render 자동 배포
- 운영 DB 마이그레이션: ai_erp_test 적용·롤백·재적용 PASS 후 ai_erp에 demo_c3d4e5f6a7b8 적용 — 기존 users 25 전부 is_demo=0 유지(오분류 없음), 기존 데이터 무변경
- 운영 실측 **14/14 PASS**: 비로그인 홈페이지/가이드/로그인 200, 데모 로그인 3종 201, is_demo 응답 표시, 멤버십 단일 격리, 시드 거래처 3건, 초대 차단 403, 워크스페이스 생성 차단 403, AI 질문 접수 201, 타 데모 워크스페이스 404, health/db 정상
- 잔여 한계: 만료 데모 정리는 신규 데모 생성 시점에 실행(주기적 스케줄러 없음) — 만료 데모는 인증이 즉시 차단되므로 보안 영향 없으며 저장소 잔여만 후속 정리. 데모 기능 사용이 있는 한 자연 정리됨
- 운영에 생성된 검증용 데모 3건은 24시간 후 자연 만료 — 인증 차단 후 다음 데모 생성 시 자동 정리

## 2026-12-15 dayribbon 연동 ERP 측 준비·검증(독립 프로젝트)

- 독립성 규칙 AGENTS.md 반영: 머지·폴더/저장소/DB/Render 통합·DB 교차 접근 금지, REST API 읽기 전용만 — DB 직접 연동 배제 이유는 독립 배포·장애 격리·접근 제한 강제
- 연동 테스트 기업 생성: ws 180005 [TEST] 반도체제조 가상기업 — 운영 API 경유 거래처5/상품5/6개월 매출18·매입12·경비, 추세 계수 혼합, 완납/부분40%/미납, 매입입고→재고→출고 정합성. 시드 1차 실패(매입 품목 불일치 재고 부족)는 테스트 ws 한정 정리 후 전 품목 커버 매입으로 수정·재시드 성공
- 토큰 발급: dayribbon-integration-test, ws 180005만 허용, 180일, 해시 저장 — 원문은 gitignore된 backend/.env.dayribbon-integration에만 보관
- 운영 API 실측: 정상 200/미인증 401/오류 토큰 401/미허용 기업 404 PASS, capabilities 계약 일치. areas는 snapshot_id 필수(422는 계약상 정상)
- **발견한 운영 결함**: snapshots/latest 500 — build_rows 내부 오류(실제 데이터). 연동 데이터 조회 차단 상태, 수정은 별도 승인 필요. dayribbon 실연동 착수는 수정 후 가능
- 전달 지시서: docs/ERP_INTEGRATION_PACKAGE/DAYRIBBON_RUNBOOK.md

## 2026-12-15 연동 snapshots/latest 500 수정

- 원인 확정 경로: 운영 SQL 직접 실행(전부 정상) → 코드 경로 재실행으로 traceback 확보 — 추측 수정 배제 원칙 적용
- 실제 원인: 입고 items JSON의 문자열 수량('90.000')을 _num이 int() 직접 변환 — ValueError. 수정: float 경유 정규화(계약 무변경)
- 회귀: test_integration_build_rows.py 2건 추가 — 문자열 수량 재현, 전체 연동 테스트 통과

## 2026-12-15 연동 API 운영 최종 검증 완료 (92abd82 배포)

- 배포 지연 확인 교훈: Render 무료 빌드 35분+ 소요 — 구버전 응답 기간에 코드 경로를 운영 DB 직접 실행으로 분리 검증해 배포 완료 후 즉시 확정
- 운영 실측 전부 PASS: snapshots/latest 200·snapshot_id 발급, areas 계약 구조(latest에 행 없음·areas로 조회), capabilities available 5/partial 9/unsupported 18 = 기존 문서 일치
- 정합성: 매출 orders 18·order_lines 18·purchase_orders 12·receipts 30·cash_flow 18, 미수금 84,502,000원 ERP 업무 API와 정확히 일치, 재고 수량 정밀도 유지(소수 손실 없음)
- 변경 갱신: 신규 매출 90001 등록·확정·출고·부분입금 50% 후 다음 스냅샷에 즉시 반영(orders 19·미수금 잔여 330,000원) — 실시간 반영 구조 확인. 취소 409는 출고·입금 후 취소 불가인 정상 업무 규칙(해당 매출은 유효 테스트 데이터로 유지)
- 인증·제어: 만료·폐기 임시 토큰 401 확인 후 정리, 미허용 기업 404, 감사 로그 적재 확인, dayribbon 토큰 유지
- 시드 변경으로 미수금·매출 수치는 검증 시점 기준 — dayribbon 측은 ERP 업무 API 대조 없이 연동 응답 자체를 기준으로 사용

## 2026-12-17 연동 API 데이터 완성도 보완 — available 5→10 (미배포)

- 배경: dayribbon 실연동 검증에서 API 연결·수신은 정상이나 partial 데이터는 완전한 분석에 사용하지 않는 계약상 매출·수주·납품 지표 차단 확인 — ERP 측 데이터 제공 완성도 보완 착수(코드 수정·로컬/TiDB 테스트 검증까지 승인 범위, 배포는 별도 승인)
- partial 실제 원인 분석: ①order_lines/deliveries — 변환 로직이 라인 잔량을 보수적으로 전량 미납으로만 제공했으나, 우리 ERP는 주문 단위 전량 출고 구조라 shipped_at 기준으로 라인 잔량·납품 수량이 실제 확정 가능 ②inventory — reserved_qty=0은 예약 개념 부재의 실제 값이며 계약 필수 7필드 충족 ③receipts — 라인 전개로 실제 수량 제공 중. payables는 지급 추적 기능 부재로 partial 유지가 정확(근거 없는 승격 배제)
- 구현(backend/app/api/v1/integration.py, 마이그레이션 없음): order_lines remaining/delivered를 shipped_at 기반 실제 값으로, deliveries 라인 단위 전개(delivery_id={sale}-{line}), orders supply_amount/tax_amount 추가(하위 호환), inventory unit을 상품 실제 단위로. 가짜 데이터·0 채우기 없음
- 승격: orders·order_lines·deliveries·inventory·receipts → available 10/partial 4/unsupported 18
- 검증: 회귀 tests/test_integration_build_rows.py 6 passed(출고 라인 진실성·미출고 잔량 신규), 백엔드 전체 453 passed/9 skipped(SQLite), TiDB ai_erp_test 픽스처 검증(출고 remaining=0·미출고 remaining=50·deliveries 라인 전개·unit=EA 확인 후 정리), 운영 TiDB 실데이터 읽기(ws 180005: orders 필수 누락 0·출고 라인 19건 remaining=0·deliveries 19건 라인 레벨·receipts received 30건 결측 0)
- 문서 갱신: ERP_API_IMPLEMENTATION_RESULT.md §6 신설, DAYRIBBON_RUNBOOK.md §7(dayribbon supports_analysis() 수정 조건·지표별 활성화 방법), ERP_API_CONTRACT.md 부록 A(구현 준수 현황), ERP_API_ACTUAL_RESPONSE.json 재캡처(2026-12-17, 로컬 dev.db)
- 미검증·잔여: 운영 배포 전이라 운영 API는 구버전 상태 — 배포 후 capabilities 실측·dayribbon 종단 검증 필요. payables 정확 지급액은 매입 지급 추적 기능 선행 필요. unsupported 18종(생산·BOM·대출 등)은 ERP 기능 부재로 장기 미지원

## 2026-12-17 연동 API 데이터 완성도 보완 운영 배포·최종 검증 (6f9f164)

- develop·main 동시 push 후 Render 자동 배포 완료 — 운영 capabilities 실측 available 10·partial 4·unsupported 18 확인(배포 전 5·9·18에서 변경)
- 운영 실측(ws 180005, snapshots/latest 200·areas 200): orders 19건 필수 필드 누락 0·supply_amount+tax_amount=total_amount 19/19 일치·cancelled 제외 확인, order_lines 필수 누락 0·출고 라인 19건 remaining=0, deliveries 19건 필수 누락 0·delivery_id 존재, inventory 7건 필수 7필드 누락 0, receipts received 30건 수량 존재, receivables 13건 미수금 합계 84,832,000원(기존 실측값과 일치), inventory_movements 49건, cash_flow_events 19건(inflow 13·outflow 6)
- 기존 ERP 기능 유지: /api/v1/health 200·/health/db mysql connected·로그인 라우트 정상(405=라우트 존재) — 배포 diff가 integration.py 한정이며 전체 회귀 453 passed 사전 통과
- ERP_API_ACTUAL_RESPONSE.json을 운영 API 실캡처로 최종 갱신, RUNBOOK·CONTRACT·IMPLEMENTATION_RESULT의 미배포 표기를 운영 실측 결과로 갱신
- dayribbon 측 후속(supports_analysis 판단·BI 검증)은 dayribbon 프로젝트 세션에서 진행 — ERP 측 연동 개발은 여기서 종료
