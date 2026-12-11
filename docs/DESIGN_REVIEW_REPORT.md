# DESIGN_REVIEW_REPORT — 1단계-2 설계 교차 검증 결과

> 작성일: 2026-11-24
> 대상: `docs/` 설계 문서 10개 (PROJECT_OVERVIEW, REQUIREMENTS, ARCHITECTURE, DATABASE_ERD, API_SPEC, SCREEN_DESIGN, DEVELOPMENT_ROADMAP, TASK_ASSIGNMENT, DEVELOPMENT_LOG, TEST_REPORT)
> 성격: 검토 전용 보고서 — 설계 문서 자체는 수정하지 않음

---

## 1. 현재 작업 경로 검증 결과

| 항목 | 결과 |
|---|---|
| 작업 경로 | `D:\projects\ai-erp-platform` — 지정 경로와 일치 |
| 설계 문서 10개 | `docs/`에 모두 존재 (확인 완료) |
| Git 저장소 | **초기화되지 않음** (`not a git repository`) — 지시서상 이번 단계에서 초기화 금지이므로 정상 |
| 원격 저장소 | 없음 — 2단계에서 GitHub 연결 예정 |
| 프로젝트 루트 파일 | 문서 외 파일 없음 (`docs/`만 존재) — 아직 코드 미생성 상태로 정상 |

기존 프로젝트(ONFIT, dayribbon, 게임 등)와의 독립성 확인: 이 경로에는 docs 외 파일이 없어 완전히 독립된 신규 프로젝트입니다.

---

## 2. 설계 문서 10개 교차 검증 결과

### 2.1 요구사항 ↔ 기능 목록 일치 여부
- `REQUIREMENTS.md`의 A-1~A-10(문서 분석), B-1~B-7(AI 비서), C-1~C-8(맞춤형 시스템)이 `PROJECT_OVERVIEW.md` MVP 범위, `ARCHITECTURE.md` 파이프라인, `API_SPEC.md` 엔드포인트와 대체로 일치합니다.
- **불일치 1건**: A-10 "이력 관리"는 `documents.status`로 처리되나, API_SPEC에 "문서별 처리 이력 타임라인" 전용 엔드포인트가 없습니다(`ai_runs` 조회는 있으나 문서-실행 연결이 약함). 권장: `GET /documents/{id}/history` 추가 또는 `ai_runs.document_id` FK 명시.

### 2.2 요구사항 ↔ ERD 일치 여부
- 전반적으로 양호하나 **누락/불일치 발견**:
  - **미수금/외상 관리 부재**: B-5 위험 탐지에 "미수금"이 있으나 `sales`에 `paid_amount`/`receivable` 필드가 없고 미수 추적 테이블도 없음. 매출 `status`에 `paid`가 있으나 부분 입금 개념이 없음 → 미수금 탐지가 불가능.
  - **견적서 발행 흐름**: `sales.status(quote/issued/paid/cancelled)`와 `purchases`가 한 방향 흐름으로 정의되어 있으나, 견적→매출 전환(quote 확정 시 sales 생성 또는 상태 전이)의 규칙이 문서에 없음.
  - **`sales`/`purchases`의 `customer_id` 공용**: 거래처가 매출 고객과 매입 공급처를 겸하는 구조. 공급처 전용 필드(사업자번호 검증 등)가 `customers.type`에만 의존 → 혼동 가능.
  - **`personal_transactions`에 계좌 잔액 연동 규칙 없음**: 거래 등록 시 `personal_accounts.balance` 자동 갱신 여부, 음수 잔액 허용 여부가 정의되지 않음.
  - **B2C "개인 문서 관리" 요구사항**은 `personal_documents`로 커버되나, 문서 검색(태그/기간) 요구가 API_SPEC에 명시되지 않음.

### 2.3 ERD ↔ API 설계 일치 여부
- CRUD 리소스 매핑은 양호. **누락 엔드포인트**:
  - `document_types` 관리 API 없음 (마스터지만 설정 UI에서 조회 필요 → `GET /document-types` 권장)
  - `expense_categories`, `personal_categories`는 CRUD 패턴에 포함되어 있으나 `/categories`가 B2C만 명시됨 — B2B `expense-categories`는 명시되어 있으나 라우팅 일관성 확인 필요
  - `inventory/movements`는 조회만 가능하나, 수동 재고 조정(adjust) API가 `/inventory` PATCH에 포함되는지 불명확 → `POST /inventory/adjustments` 명시 권장
  - `pending_actions` 실행 결과 조회/재시도 API 없음

### 2.4 API 설계 ↔ 화면 설계 일치 여부
- 대체로 일치. **누락 화면/API**:
  - 화면: "회원가입 유형 선택"은 있으나 **온보딩 플로우**(업종·목적 입력 단계)가 SCREEN_DESIGN에 별도 화면으로 없음 → C-2 요구사항과 연결 필요
  - 화면: `viewer` 권한의 대시보드/문서 검토 "읽기 전용" 상세가 목록 수준으로만 정의됨
  - API: 대시보드 위젯 커스터마이징(C-5)이 `workspaces.settings` JSON에 저장되는지, 별도 `dashboard_widgets` 테이블이 필요한지 불명확 → ERD에 전용 테이블 없음. Phase 6 축소 대상으로 명시되어 있어 MVP에서는 settings JSON으로 충분하나 문서 명시 필요

### 2.5 로드맵 ↔ 역할 분담 일치 여부
- Phase별 A/B 분담이 TASK_ASSIGNMENT와 일치. **불일치/리스크**:
  - 로드맵은 "Phase 1~7"(총 약 9~10주)인데 제목이 "6~8주" — 실제 합산 주차가 **약 9~10주**입니다(Phase 2: 1.5주 + Phase 3: 2주 + Phase 4: 1.5주 + Phase 5: 1주 + Phase 6: 1주 + Phase 7: 0.5~1주 ≈ 7.5~8주 + Phase 1 1주 = **8.5~9주**). 마일스톤 표도 9~10주차 배포로 표기. **"8주 목표"와 실제 계획이 1~2주 차이** → 일정 재산정 또는 범위 조정 필요.
  - Phase 3이 B2B+B2C 전체 CRUD를 2주에 배정 — 작업량이 가장 큰 구간으로 리스크 최고.

### 2.6 누락/중복 기능
- **누락**:
  - 알림 시스템(재고 부족 알림이 대시보드에 있으나 알림 채널/테이블 없음 — MVP에서는 대시보드 배지로 충분하나 명시 필요)
  - 파일 다운로드/미리보기 API (`GET /files/{id}/download`)
  - 비밀번호 찾기/재설정 플로우
  - 이메일 발송 인프라(초대 메일 발송 방식 — 실제 SMTP 필요 여부 미정)
  - 세션/토큰 폐기, 비밀번호 변경 API
- **중복 위험**: `expenses`(B2B 경비)와 `personal_transactions`(B2C 지출)는 설계상 의도적 분리이나, 개인사업자(SOLE_PROPRIETOR)가 B2B `expenses`와 B2C `personal_transactions`를 동시에 쓸 경우 이중 기록 혼란 가능 → 워크스페이스 유형별 사용 가이드 필요.

### 2.7 불필요하게 복잡한 부분
- 전반적으로 적절. 다만 `document_types.extraction_schema` + `documents.extracted_data` 이중 구조는 초기에는 단순화 가능하나 확장성 목적으로 타당.
- `pending_actions`와 `documents.approve`의 이중 승인 경로는 의도된 설계(AI 쓰기 제안 vs 문서 검토)로 보이나, 문서 승인도 내부적으로 pending_action과 유사 구조 → 구현 시 공통 승인 서비스로 통합하면 중복 감소 가능.

### 2.8 B2B/B2C 공통 기능 재사용 구조
- **우수**: 개인도 워크스페이스를 가지므로 멀티테넌트 격리 모델이 통일됨. 문서/파일/AI 계층 완전 공유. B2B/B2C 테이블 분리 근거(설계 메모)가 명확.

### 2.9 개인사업자 지원 구조
- `workspaces.type=SOLE_PROPRIETOR`로 표현되나, **개인사업자가 B2B 기능 전체를 쓰는지, 축소 버전인지, B2C 기능도 함께 쓰는지**가 REQUIREMENTS 4항 미확정 사항으로 남아있음. ERD상 PERSONAL 전용 테이블(B2C)은 `workspace.type=PERSONAL`에서만 활성화(API_SPEC 명시) → SOLE_PROPRIETOR는 B2C 테이블 접근 불가로 해석되나 명시적 확인 필요.

### 2.10 워크스페이스별 데이터 격리
- `workspace_id` 일관 적용 + `get_current_workspace` 의존성 강제로 설계됨. **보완 권장**:
  - DB 레벨에서도 `workspace_id` NOT NULL + FK 제약 명시(ERD 공통 규칙에 있으나 NULL 허용 가능성 검토)
  - 교차 워크스페이스 FK 방지(예: 다른 워크스페이스의 customer_id 참조) → 애플리케이션 계층 검증 + DB 복합 FK 검토 권장

### 2.11 인증 및 역할별 권한
- JWT + RBAC + `require_role` 설계 양호. **누락**:
  - 역할 목록이 문서마다 다름: ERD `admin/member/viewer/accountant` vs REQUIREMENTS C-7 `owner/admin/member/viewer` — **`owner`가 memberships.role에 없고 `workspaces.owner_id`로만 존재**. owner를 role로 둘지 owner_id로만 처리할지 명시 필요.
  - 역할별 권한 매트릭스(누가 무엇을 할 수 있는지) 문서 없음 → Phase 2에서 정의 필요.

### 2.12 AI 문서 분석 및 승인 프로세스
- 파이프라인(업로드→검증→큐→추출→검증→검토→승인→반영)이 완결됨. **보완 필요**:
  - "승인 시 도메인 테이블 반영"의 구체 매핑이 없음: 문서 유형별로 어느 테이블(sales/expenses/personal_transactions/inventory)에 어떻게 INSERT 되는지 매핑 테이블/규칙 필요 → `document_types.target_module_code`는 있으나 상세 매핑 규칙 문서화 필요.
  - `documents.status` 흐름(draft→review→approved→registered)에 "review"와 "approved"의 구분 기준 불명확.

### 2.13 AI 업무 비서 무단 변경 방지
- **우수한 설계**: 읽기 전용 도구 + `pending_actions` 승인 경유. `ai_runs`로 비용 추적. 구현 시 도구 화이트리스트 강제 필요.

### 2.14 재고/금액 무결성
- **양호하나 보완 필요**:
  - 음수 재고 방지 정책이 문서에 **명시되지 않음** → `inventory.quantity >= 0` CHECK 제약 또는 서비스 계층 검증 필요(MySQL 8은 CHECK 지원, TiDB 호환성 확인 필요)
  - `inventory_movements`로 이력 추적하나, movements 합계와 `inventory.quantity`의 정합성 검증 배치/트랜잭션 규칙 없음
  - 금액 DECIMAL(15,2) 명시됨. 통화(currency) 필드 부재 → 다통화 필요 여부 미정(국내 MVP면 KRW 고정 명시 권장)
  - `received_qty` 누적과 재고 증가 타이밍(부분 입고 지원 여부) 불명확

### 2.15 8주 일정 실현 가능성
- **판정: 8주는 빠듯하며, 계획상 실제 8.5~9주 소요 예상.** 상세는 10항 참조.

---

## 3. 발견된 문제점 요약

| # | 심각도 | 문서 | 내용 |
|---|---|---|---|
| 1 | 높음 | ROADMAP | "6~8주/8주 목표" vs 실제 주차 합산 약 9~10주 — 일정 재산정 필요 |
| 2 | 높음 | REQUIREMENTS/ERD | 미수금 관리 부재 — B-5 위험 탐지 요구와 ERD 불일치 |
| 3 | 중간 | ERD/API | 역할 체계 불일치(owner 역할 vs owner_id, accountant 포함 여부) |
| 4 | 중간 | ERD/API | 문서 승인→도메인 반영 매핑 규칙 부재 |
| 5 | 중간 | ERD | 음수 재고 방지, 통화 필드, 재고 정합성 규칙 미명시 |
| 6 | 중간 | API_SPEC | 누락 엔드포인트 다수(파일 다운로드, categories 통합, 재고 조정, 문서 이력, 비밀번호 재설정 등) |
| 7 | 낮음 | SCREEN_DESIGN | 온보딩 플로우 화면, viewer 상세 동작 미정의 |
| 8 | 낮음 | REQUIREMENTS | 알림 시스템, 이메일 발송 방식, 통화 미확정 |

---

## 4. 누락되거나 중복된 기능

- **누락**: 비밀번호 재설정, 파일 다운로드, 알림, 통화(currency), 부분 입고/부분 결제, 문서-도메인 매핑 규칙, 역할-권한 매트릭스, 온보딩 화면
- **중복/모호**: `documents.approve`와 `pending_actions.approve`의 관계, B2B expenses vs B2C personal_transactions 경계(개인사업자 사용 시)

---

## 5. 설계 수정 권장 사항

1. ROADMAP 주차를 실제 합산(약 9주)에 맞게 수정하거나 MVP 범위를 줄여 8주로 맞춤 — **사용자 결정 필요**
2. `sales`에 `paid_amount`/`receivable_amount` 추가 또는 미수금 추적 테이블 추가 (B-5 요구 충족)
3. 역할 체계를 `owner/admin/member/viewer` 4종으로 통일 (accountant는 커스텀 역할로 보류)
4. `document_types`에 `target_table`/`field_mapping` 추가하여 승인 시 자동 반영 규칙 명시
5. 재고 음수 방지 정책(서비스 계층 + DB 제약)과 movements 정합성 검증 명시
6. API_SPEC에 누락 엔드포인트 보완 (파일 다운로드, `/documents/{id}/history`, `/inventory/adjustments`, `/auth/password-reset` 등)
7. REQUIREMENTS 미확정 사항 4건(LLM, OCR, TiDB, 배포, 개인사업자 유형)을 사용자와 확정

---

## 6. 최종 권장 기술 스택

기존 문서 스택을 **대체로 승인**하되 다음 조정을 권장합니다.

| 영역 | 권장 | 이유 |
|---|---|---|
| Frontend | React + Vite + TS + Tailwind + Zustand + **React Query** + RHF+Zod + Recharts | 문서와 일치. React Query는 서버 상태 표준 |
| Backend | Python 3.11+ + FastAPI + SQLAlchemy 2.x + Alembic | 문서와 일치. Pydantic v2 |
| DB | **개발: MySQL 8 (Docker) / 프로덕션 후보: TiDB Cloud Serverless** | TiDB Serverless 무료 티어 존재하나 MySQL 완전 호환 아님 → CHECK 제약, JSON 함수 등 사전 검증 필요. SQLite는 FK/트랜잭션 차이로 비추천(문서의 "SQLite 대체 가능" 표현은 권장하지 않음) |
| OCR | **1순위 Tesseract(무료·한국어 모델 존재) + LLM 폴백**, PaddleOCR는 한국어 정확도 비교 후 결정 | PaddleOCR 설치가 무겁고(모델 다운로드, 의존성), Tesseract+kor traineddata로 MVP 충분할 수 있음. 문서의 "PaddleOCR 우선"은 비용·설치 복잡도상 재검토 권장 |
| PDF | PyMuPDF | 유지 |
| Excel | openpyxl(읽기/쓰기) + pandas(집계) | 유지 |
| LLM | **공통 인터페이스(LiteLLM 또는 자체 프로바이더 추상화) + 기본 Gemini Flash 무료 티어 또는 Groq 무료 티어 검증** | 교체 가능 구조 필수. 비용 상한 사용자 확정 필요 |
| 비동기 | **초기: FastAPI BackgroundTasks → 부하 시 Celery+Redis** | 문서와 일치. MVP에서 Redis 도입은 과할 수 있음 |
| 파일 저장 | **로컬 디스크(개발) → 추후 S3 호환(R2 무료 티어)** | Render 배포 시 로컬 디스크 휘발성 문제 → R2/외부 스토리지 권장 |
| 배포 | Render 웹서비스 + TiDB Cloud + Cloudflare R2 | Render 무료 티어는 슬립 모드(콜드스타트) 있음 → MVP 데모용으론 허용, 운영은 유료 검토 |
| 타입 공유 | FastAPI OpenAPI → `openapi-typescript`로 프론트 타입 생성 | 문서와 일치, 유지 |

**비용 위험**: LLM API 비용이 가장 큰 변수. ai_runs 토큰 추적 + 일일 한도 + 캐싱 설계 필수. Render 유료 전환 시 월 ~$7~25, TiDB Serverless 무료 범위 내 시작 가능.

---

## 7. 최종 권장 프로젝트 폴더 구조

```
ai-erp-platform/
├── frontend/
│   ├── src/
│   │   ├── api/               # API 클라이언트, 엔드포인트별 모듈, openapi 타입
│   │   ├── components/        # 공통 UI (Button, Table, Form, Modal, Card...)
│   │   │   ├── layout/        # AppLayout, Sidebar, Header
│   │   │   └── ui/            # 프리미티브 컴포넌트
│   │   ├── features/          # 기능별 독립 모듈 (화면+로직+api 함께)
│   │   │   ├── auth/          # 로그인, 회원가입, 초대 수락
│   │   │   ├── workspace/     # 워크스페이스 선택/생성/전환
│   │   │   ├── dashboard/     # B2B/B2C 대시보드
│   │   │   ├── b2b/           # customers, products, inventory, sales,
│   │   │   │                  # purchases, expenses 하위 모듈
│   │   │   ├── b2c/           # accounts, transactions, documents,
│   │   │   │                  # schedules, todos
│   │   │   ├── documents/     # 문서 검토함 (업로드→승인 UI)
│   │   │   ├── ai-assistant/  # 채팅, 승인 카드, 보고서
│   │   │   └── settings/      # 멤버/권한/모듈/감사로그
│   │   ├── hooks/             # 공통 훅 (useWorkspace, useAuth...)
│   │   ├── stores/            # Zustand (auth, workspace, ui)
│   │   ├── types/             # 공통 타입 (openapi 생성물 + 수동)
│   │   ├── lib/               # 유틸, 상수, 테마
│   │   ├── routes/            # 라우터 설정, 모듈 기반 동적 라우트
│   │   └── test/              # 테스트 설정, 목 데이터(MSW)
│   ├── public/
│   ├── package.json, vite.config.ts, tailwind.config.ts, tsconfig.json
│
├── backend/
│   ├── app/
│   │   ├── main.py            # 앱 진입점
│   │   ├── core/              # config, security(JWT), deps(workspace ctx),
│   │   │                      #       rbac, audit, exceptions
│   │   ├── db/                # session, base, 엔진
│   │   │   └── models/        # SQLAlchemy 모델 (core/b2b/b2c/ai 분리)
│   │   ├── schemas/           # Pydantic 요청/응답 (리소스별)
│   │   ├── api/               # 라우터 (v1 하위, 리소스별 파일)
│   │   │   └── v1/
│   │   │       ├── auth.py, workspaces.py, members.py
│   │   │       ├── b2b/       # customers, products, inventory, sales...
│   │   │       ├── b2c/       # accounts, transactions, documents...
│   │   │       ├── documents.py, files.py, ai.py, dashboard.py
│   │   ├── services/          # 비즈니스 로직
│   │   │   ├── core/          # workspace, membership, module, audit
│   │   │   ├── b2b/           # 도메인 서비스
│   │   │   ├── b2c/
│   │   │   └── ai/            # LLM provider, tools registry,
│   │   │                      #       document pipeline, pending actions
│   │   ├── workers/           # 문서 분석 백그라운드 작업
│   │   └── utils/
│   ├── alembic/               # migrations: env.py + versions/{core,b2b,b2c,ai}/
│   ├── tests/                 # backend/app 외부 (지시 준수)
│   │   ├── unit/              # 서비스/검증 로직 단위 테스트
│   │   ├── integration/       # API 통합 테스트 (격리·권한·상태전이)
│   │   ├── conftest.py        # 픽스처 (테스트 DB, 클라이언트, 워크스페이스)
│   │   └── fixtures/          # 가상 샘플 문서(개인정보 없음)
│   ├── pyproject.toml         # 또는 requirements.txt + pytest.ini
│   └── .env.example
│
├── docs/                      # 기존 10개 문서 + 추후 상세 스펙
├── scripts/                   # seed, 타입 생성, 배포 스크립트
├── docker-compose.yml         # MySQL 8 + (선택) Redis + 선택적 앱
├── .gitignore
├── .env.example
└── README.md
```

**2인 충돌 최소화 설계 원칙**:
- `api/`와 `services/`는 리소스별 파일로 분리 → A/B 작업 영역이 파일 단위로 분리됨
- `models/`도 `core/b2b/b2c/ai` 패키지로 분리 → 동시 수정 충돌 감소
- `alembic/versions/{영역}/` 분리로 마이그레이션 충돌 방지
- `frontend/src/features/`가 화면 단위 독립 → B는 프론트만, A는 백엔드만 수정
- 공유 파일(`main.py` 라우터 등록, `types.ts`)은 초기 스캐폴드 시 확정 후 변경 최소화

---

## 8. 보안 및 데이터 무결성 검토

| 항목 | 판정 | 보완 권장 |
|---|---|---|
| 워크스페이스별 완전 분리 | 양호 | 모든 쿼리에 workspace 컨텍스트 강제 + 교차 WS FK 검증 테스트 추가 |
| 개인/기업 데이터 분리 | 양호 | PERSONAL 전용 테이블 + API 레벨 type 검증 명시됨 |
| 직원 초대 | 양호 | invitations 테이블+토큰+만료 설계 존재. 이메일 발송 방식 미정 |
| 역할별 권한 | 부분 | 역할 매트릭스 문서 없음, owner 처리 방식 불명확 |
| 권한 없는 API 차단 | 양호 | require_role + 403 설계 |
| 타 워크스페이스 접근 차단 | 양호 | workspace_id 필터 강제. 통합 테스트 시나리오 필수 |
| AI 무단 DB 수정 방지 | 양호 | 읽기 전용 도구 + pending_actions 승인. 도구 화이트리스트 강제 필요 |
| 문서 중복 등록 방지 | 양호 | sha256 + duplicate_of_id + 검토 단계 이중 방어 |
| 중복 재고 차감 방지 | 부분 | movements 기반이지만 멱등키/idempotency와 movements 중복 체크 규칙 명시 필요 |
| 음수 재고 방지 | **미명시** | 서비스 계층 + DB CHECK/제약 추가 권장(TiDB 호환 확인) |
| 금액 계산 정확성 | 양호 | DECIMAL(15,2), 서버 측 계산 원칙 명시 권장 |
| 트랜잭션 처리 | 부분 | 입고→재고 반영 등 다중 테이블 변경의 트랜잭션 경계 명시 필요 |
| 감사 로그 | 양호 | audit_logs 설계 존재. AI 실행도 ai_runs로 추적 |
| 파일 업로드 안전 | 양호 | 유형·크기·경로·sha256 검증 명시. MIME 스푸핑 검증 추가 권장 |
| 민감정보 보호 | 양호 | .env 분리, 로그 금지 명시. 시크릿 스캔(gitleaks 등) CI 추가 권장 |

---

## 9. 기술적 위험 및 해결 방안

| 위험 | 영향 | 해결 방안 |
|---|---|---|
| TiDB ↔ MySQL 차이 (CHECK, JSON, FK 제약) | 마이그레이션 실패 | 개발은 MySQL 8, 초기부터 TiDB 호환 기능만 사용, Phase 2 말 TiDB 검증 |
| OCR 한국어 정확도 | 문서 자동등록 실패율 | Tesseract kor 우선 검증 → 부족 시 PaddleOCR/LLM 비전 폴백. 규칙 기반 파서 보조 |
| LLM 비용·품질 | 운영 비용 초과 | 공통 인터페이스 + 모델 교체 가능, 토큰 상한, ai_runs 모니터링, 캐싱 |
| 2인 일정 초과 | MVP 지연 | 로드맵 축소 우선순위 적용, Phase별 승인 게이트로 조기 감지 |
| 멀티테넌트 격리 버그 | 데이터 유출(최악) | workspace 의존성 단일 진입점, 통합 테스트에 교차 접근 차단 시나리오 필수 |
| Render 무료 티어 슬립/디스크 휘발 | 배포 데모 실패 | 정적 파일 외부 스토리지(R2), 슬립 감안 또는 유료 전환 |
| OpenAPI 타입 드리프트 | 프론트/백엔드 불일치 | CI에서 스키마 생성 + 프론트 타입 재생성 자동화 |

---

## 10. 8주 개발 일정 실현 가능성

**판정: 현재 계획(합산 약 9주) 기준으로는 8주 초과 가능성이 높습니다.**

- 로드맵 합산: Phase 2(1.5) + Phase 3(2) + Phase 4(1.5) + Phase 5(1) + Phase 6(1) + Phase 7(0.5~1) ≈ **7.5~8주** (Phase 1 완료 가정 시). 여기에 Phase 1 잔여 + 설계 수정 반영 시 **8~9주**가 현실적.
- **병목**: Phase 3(B2B+B2C 전체 CRUD 2주)가 최대 작업량. Phase 4 OCR 파이프라인도 불확실성 높음.

**축소 가능 기능** (ROADMAP에 이미 명시된 우선순위와 일치):
1. 대시보드 위젯 커스터마이징 → 고정 레이아웃
2. 발주서/견적서 초안 → 템플릿 수준
3. AI 위험 탐지 → 규칙 기반만
4. 일정 반복 규칙 → 단순 CRUD
5. 문서 유형 → 영수증·거래명세서 2종 우선
6. 개인↔기업 데이터 자동 이관 → 멤버십만

**병렬/순차 구분**:
- **병렬 가능**: Phase 2 이후 A(백엔드)와 B(프론트엔드)는 API 계약 확정 후 거의 전 Phase에서 병렬 진행 가능. 문서 파이프라인(Phase 4)은 B가 검토 화면을 먼저 목업으로 진행 가능.
- **순차 필수**: 인증/워크스페이스(모든 기능의 기반) → 도메인 CRUD → 문서 파이프라인(도메인 테이블 필요) → AI 비서(도구가 CRUD API 필요) → 대시보드(데이터 필요). AI 비서의 쓰기 제안은 Phase 3 CRUD 완료 후에만 의미 있음.

---

## 11. 2인 개발 역할 분담

TASK_ASSIGNMENT의 A(백엔드/AI)/B(프론트엔드/인프라) 분담을 **승인**합니다. 보완 권장:
- Phase 2-3 경계에서 B의 프론트 작업이 A의 API 완료에 의존 → MSW 목 데이터 활용(문서에 이미 명시됨, 유지)
- Alembic 마이그레이션은 A 단독, OpenAPI 타입 생성은 B가 스크립트화
- 문서 검토 화면(Phase 4)은 양쪽 협업도가 높으므로 API 스펙 조기 확정 필수

---

## 12. 2단계 세부 작업 계획

| 세부 작업 | 목적 | 구현 방식 | 주요 파일(예정) | 선행 | 예상 시간 | 테스트 | 완료 조건 | 분담 |
|---|---|---|---|---|---|---|---|---|
| 2-1 폴더/환경 초기화 | 개발 기반 구축 | Vite+FastAPI 스캐폴드, Docker Compose, .env 분리 | 루트 구조 전체, docker-compose.yml, .gitignore | 설계 승인 | 2~3일 | `npm run dev`/`uvicorn` 기동 확인 | 양쪽 앱 로컬 기동 + 헬스체크 | A: backend 골격 / B: frontend 골격+Docker |
| 2-2 DB 연결/마이그레이션 | 스키마 기반 마련 | SQLAlchemy 모델(core 영역 우선), Alembic 초기 마이그레이션, MySQL 8 | `db/models/core/*`, `alembic/versions/core/*` | 2-1 | 2~3일 | 마이그레이션 up/down, 모델 임포트 | 전체 ERD core 테이블 생성 | A 단독 |
| 2-3 회원가입/로그인 | 인증 기반 | JWT, 비밀번호 해시, 회원가입(유형 선택) | `api/v1/auth.py`, `services/core/auth.py`, auth 화면 | 2-1, 2-2 | 3~4일 | pytest 인증 플로우, 중복 이메일, 토큰 검증 | 가입→로그인→JWT 발급 동작 | A: API / B: UI |
| 2-4 워크스페이스 생성/관리 | 멀티테넌트 기반 | workspaces+memberships, 개인 WS 자동 생성, 전환 | `workspaces.py`, workspace 스토어/화면 | 2-3 | 3~4일 | pytest WS 생성/목록/전환 | 유형별 WS 생성 + 목록 조회 | A: API / B: UI |
| 2-5 역할/권한 관리 | RBAC | role 의존성, 멤버 역할 변경, 모듈 설정 | `core/rbac.py`, `members.py`, settings UI | 2-4 | 2~3일 | pytest 권한 매트릭스, 403 케이스 | 역할별 API 접근 차이 확인 | A: API / B: UI |
| 2-6 데이터 격리/보안 테스트 | 격리 검증 | 교차 WS 접근 차단 테스트, 파일 업로드 검증 기반 | `tests/integration/isolation*` | 2-5 | 2~3일 | 통합 테스트(WS A가 WS B 데이터 접근 시도) | 모든 엔드포인트 격리 검증 통과 | A 단독(테스트) |
| 2-7 프론트-백 통합 검증 | E2E 확인 | OpenAPI 타입 생성, 실 API 연동, 핵심 플로우 E2E | `api/` 클라이언트, `types/` 생성물 | 2-3~2-6 | 2~3일 | 가입→WS→모듈설정 플로우 E2E | 프론트가 실 API로 전체 플로우 동작 | 공동 |

**순서 조정 권장**: 2-6(격리 테스트)은 2-5 이후가 아니라 **2-3부터 점진적으로** 각 API 완료 시마다 작성하는 것이 안전(마지막에 몰아치면 버그 발견이 늦음). 또한 2-2에서 core 외 b2b/b2c/ai 모델 골격도 함께 생성해두면 Phase 3 충돌이 줄어듭니다.

---

## 13. 아직 결정되지 않은 사항

1. LLM 공급자 및 월 예산 상한 (REQUIREMENTS 4항)
2. OCR 엔진 최종 선택 (Tesseract vs PaddleOCR — 정확도 비교 테스트 필요)
3. TiDB 환경 (자체 서버 / TiDB Cloud Serverless / 개발은 MySQL 8)
4. 배포 타깃 및 도메인 (Render 확정 여부)
5. 개인사업자(SOLE_PROPRIETOR)의 기능 범위 — B2B 전체? B2C 병행?
6. 미수금/부분 입금 관리 범위 (MVP 포함 여부)
7. 통화 (KRW 단일 vs 다통화)
8. 이메일 발송 방식 (실제 SMTP 서비스 vs 로그 출력 MVP)
9. 역할 체계 확정 (owner를 role로 포함할지)
10. 파일 저장소 (로컬 vs S3 호환)

---

## 14. 사용자 승인 필요 사항

1. **일정 재확인**: 현재 계획이 약 9주 — 8주로 맞추려면 MVP 범위 축소(위 10항 목록) 승인 필요. 아니면 9주 목표로 로드맵 수정 승인 필요.
2. **미확정 사항 10건**에 대한 결정 (특히 LLM, TiDB, 배포, 개인사업자 범위)
3. **설계 문서 수정 승인**: 발견된 문제점(미수금, 역할 체계, 누락 API, 음수 재고 정책 등)을 문서에 반영할지 여부 — 반영 시 어떤 항목을 이번 단계에서 수정할지 지정 필요
4. **기술 스택 조정 승인**: OCR Tesseract 우선 권장, SQLite 비추천, Redis 후순위 등 제안 수용 여부
5. **2단계 착수 승인**: 위 검토 완료 후 2단계-1(프로젝트 초기화) 진행 여부
