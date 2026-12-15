# PROJECT FINAL REPORT — AI ERP Platform

작성일: 2026-12-11 | 프로젝트: AI ERP Platform (AI Integrated Automation Platform)
환경: 로컬 개발(Windows, SQLite dev.db), 로컬 LLM(Ollama qwen3:4b) — 외부 유료 서비스 미사용

## 1. 프로젝트 개요

중소기업·개인사업자·개인을 하나의 플랫폼에서 지원하는 AI 기반 ERP.
수동 입력 중심 ERP를 넘어, 문서 자동화(OCR+LLM 추출)와 대화형 AI 비서(조회·제안·승인·실행)로 업무를 보조한다.
외부 BI 시스템(dayribbon)에는 읽기 전용 연동 API를 제공한다.

## 2. 단계별 최종 구현 범위

| 단계 | 범위 | 상태 |
|---|---|---|
| 1단계 | 설계·문서 기반(요구사항·아키텍처·DB ERD·화면 설계) | 완료 |
| 2단계 | 인증·워크스페이스·RBAC(개인/개인사업자/기업, owner/admin/member/viewer) | 완료 |
| 3단계 | ERP/B2C CRUD·상태 전이·수금/입고/재고 트랜잭션 무결성 | 완료 |
| 4단계 | 문서 파이프라인(업로드 검증·OCR·LLM 추출·검토·승인·도메인 반영) | 완료(로컬 기준) |
| 5단계 | AI 업무 비서(조회 20종 도구·제안 9종·승인·실행·시각화 UI) | 완료(정확도 잔여 한계는 §6) |
| 6단계 | 대시보드·개인용 BI·알림·AI 분석 연결 | 완료(로컬 기준) |
| 7단계 | 통합 검증·보안 강화·연동 안정화·최종 문서 | 본 보고서 시점 완료(미완료는 §6 명시) |

## 3. 아키텍처·기술 스택

- Backend: Python FastAPI + SQLAlchemy + Alembic(단일 head 유지), pydantic-settings 환경 분리
- Frontend: React + Vite + TypeScript + TanStack Query, 라우트 단위 코드 분할
- DB: 개발 SQLite / 운영 TiDB(MySQL 호환) 대비 URL 생성 분기 — 실접속은 미검증(§6)
- LLM: 로컬 Ollama qwen3:4b만 사용 — 외부 LLM API·비용 0원, 예산 상한으로 외부 호출 구조적 차단
- 안전 설계: AI는 제안만 생성하고 최종 결정은 사용자 — 승인과 실행 분리, 서버 재검증, 멱등 실행, 감사 로그

## 4. 최종 검증 결과(2026-12-11 실측)

| 검증 | 결과 |
|---|---|
| 백엔드 전체 회귀 | **403 passed / 16 skipped / 0 failed**(11분 46초, TiDB 실접속 제외) |
| 프론트엔드 production build | 성공(11.49초) — index 332kB gzip 100.7kB + 페이지 지연 청크 |
| pip-audit / pip check / npm audit | 취약점 0건 / broken 0건 / 0건 |
| 연동 API 테스트 | 10건 2회 연속 멱등 통과(인증·격리·스냅샷·감사·rate limit) |
| 실제 HTTP 연동 검증 | capabilities 32종·스냅샷 영속성·429 제한·dayribbon Provider 종단 간 성공 |
| 실브라우저 | 로그인·앱 홈·AI 비서·AI 문서·소비 분석·알림 벨 렌더링 정상(좁은 viewport 포함) |
| 문서 자동화 회귀 | 89 passed / 16 skipped(LLM 실환경 의존) |

## 5. 외부 연동(dayribbon) — 읽기 전용

- `/api/erp/v1`: capabilities·snapshots/latest·areas/{area_key} — 32종 데이터셋(available 5·partial 9·unsupported 18)
- 보안: 클라이언트별 토큰 해시 저장·허용 기업 매핑·만료/폐기·감사 로그·DB 공유 rate limit(다중 워커 합산)
- 스냅샷: DB 영속(TTL 600초) — 재시작 후에도 TTL 내 동일 ID 조회, 만료 409
- 정직한 지원 표시: 원천 데이터가 없는 생산·BOM·대출·외화·인사 영역은 생성하지 않고 unsupported 유지
- 상세: docs/ERP_API_IMPLEMENTATION_RESULT.md + ERP_API_ACTUAL_RESPONSE.json(비식별 실측)

## 6. 알려진 한계·미완료(정직한 기록)

1. **TiDB 실접속 미검증** — 자격증명이 없어 test_tidb_live.py 9건 skip 유지. 연결 검증은 별도 승인·자격증명 필요
2. **AI 정확도 잔여 한계** — 의도 분류 87.5%(v3, 목표 90% 근접 미달)·도구 선택 66.7% — 오류는 안전 방향(needs_clarification/읽기 전용)이며 잘못된 데이터 반영 위험은 서버 검증이 차단. 무제한 튜닝 금지 규칙에 따라 docs/IMPLEMENTATION_BACKLOG.md에서 관리
3. **OCR 사업자번호** — LLM 단독 정확도 47.5%를 결정적 스캔으로 보완(검출률 39/39)하나 체크섬 필터 실효는 실제 문서 검증 필요
4. **추출 처리 시간** — CPU 환경 평균 33.5s·P95 52.1s — 운영 GPU 재측정 필요
5. **운영 미검증 항목** — 다중 인스턴스 동시성·운영 작업 큐·HTTPS·백업/복구·모니터링·실제 모바일 기기(로컬 개발 범위 밖)
6. **배포 미수행** — Render 등 외부 배포는 사용자 지시 없이 수행하지 않음

## 7. 운영 전환 시 필요 작업(가이드)

1. TiDB 자격증명 설정(DB_HOST 등) 후 `alembic upgrade head` + test_tidb_live 실행
2. production용 강력 JWT_SECRET 필수(32바이트 미만이면 시작 차단됨), `generated_data=false` 전환
3. 연동 클라이언트를 `manage_integration_clients.py`로 발급하고 레거시 환경 토큰 제거(production 자동 차단되지만 정리 권장)
4. HTTPS·역프록시·백업/모니터링은 인프라 승인 후 구성

## 8. 주요 산출물

- 코드: backend(FastAPI)·frontend(React) — 실행 방법은 README.md
- 설계/검증: ARCHITECTURE·DATABASE_ERD·API_SPEC·TEST_REPORT·SECURITY_DEPENDENCY_REPORT
- AI: AI_ASSISTANT_ARCHITECTURE·AI_ASSISTANT_BENCHMARK_REPORT·LLM_BENCHMARK_REPORT·AI_ACTION_APPROVAL_GUIDE
- 연동: ERP_INTEGRATION_PACKAGE/(계약) + ERP_API_IMPLEMENTATION_RESULT·ERP_API_ACTUAL_RESPONSE.json(결과)
- 이력: DEVELOPMENT_LOG(전 과정)·DEVELOPMENT_ROADMAP·IMPLEMENTATION_BACKLOG·docs/진행일지·docs/산출물

---
본 보고서의 모든 수치는 실제 실행 결과이며, 미완료·미검증 항목을 완료로 기록하지 않았다.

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


## TiDB 연결 검증(2026-12-11)
- 테스트 DB ai_erp_test(TiDB Serverless v8.5.3) TLS 연결·마이그레이션 21개 왕복·실접속 테스트 9건 전부 통과. JSON server_default 비호환 6곳 수정. SQLite 개발 환경 보존, 운영 DB 미접속(별도 승인 필요).


## 운영 DB 전환(2026-12-11)
- 운영 ai_erp: 마이그레이션 22개 적용(head j9k0l1m2n3o4)·빈 운영 DB 확인 후 스키마만 적용, users 0건. health/db production 모드 mysql connected 검증. 스키마 드리프트 4건 신규 마이그레이션으로 정합. 로컬 sqlite 개발 환경 보존. 운영 전용 계정은 별도 승인 대기.

## 2026-12-14 Gemini 운영 AI 연동 확정

- 확정 모델 gemini-3.1-flash-lite — 실API 검증: 조회 20/20·실행 9/9 도구 도달, 승인 게이트·멱등성·미승인 차단 실측, 문서 분석 analyze() 구현·실검증
- 보호 계층: 외부 게이트(LLM_EXTERNAL_ENABLED) + 패턴 마스킹(탐지 로그 포함) + 입력 절단 + 유료 전환 경로 없음
- 잔여 위험 문서화: 비정형 민감정보(이름·금액) 마스킹 불가 — 무료 티어 데이터 정책상 기밀 업무는 rules/로컬 권고


## 부록 — 2026-12-15 추가 작업 (홈페이지·데모·문서 정리)

### 사용자 편의성 개선
- **서비스 소개 홈페이지**: 비로그인 최초 접속 시 로그인 화면 대신 서비스 소개(`/`) 표시 — 서비스 목적·문제·해결·사용자별 기능·AI 비서·승인 자동화·OCR·R2 저장소·보안·FAQ·데모 체험 진입. `/guide` 비로그인 사용자 가이드(20개 섹션). ERP 인증 영역 접근 제어는 변경 없음
- **원클릭 데모 로그인 3종**: 개인/개인사업자/기업 — 방문자별 격리 워크스페이스+샘플 데이터 시드(거래처·매출·재고·계좌 등, 실제 업무 정합성 반영), 24시간 만료, IP 레이트 제한, 초대 차단 등 제한 서버 강제. 공용 계정 공유 방식은 채택하지 않음(데이터 혼합 위험)
- **온보딩**: 처음 사용자 안내 카드(유형별 추천 작업 순서·가이드 연결), 데모 배너(유형·종료·회원가입 전환)

### 문서 정리
- README.md 재작성(포트폴리오 안내 목적), USER_GUIDE.md·TECH_STACK.md·TROUBLESHOOTING.md 신규, API_SPEC.md 데모 엔드포인트 추가, TEST_REPORT.md 최신화
- 기술 스택 문서는 운영 검증/구현 완료/설치만을 구분, 외부 서비스 무료 정책은 확인 날짜 기재, 인증정보 미기재

### 차별점(갱신)
- 외부 AI에 실제 데이터를 보내지 않는 가명화 구조 + 서버 템플릿 답변
- 승인 전 데이터 변경 없음·중복 실행 방지의 안전 자동화
- 무료 인프라 한도 내 영속 파일 저장(R2 SigV4 직접 구현)과 사용량 자체 제한
- 비로그인 데모 체험으로 채용 담당자 등 방문자가 즉시 실기능 확인 가능

### 프로젝트 회고
- 운영 실측 없이 정상 판단하지 않는 원칙이 NULLS LAST·필드명 오류·ephemeral 유실 등 실제 문제를 조기 발견하게 함
- 보안 제약(외부 전송 금지)이 오히려 가명화 아키텍처라는 차별점을 만들었고, 무료 인프라 제약이 R2·사용량 제한 설계를 이끌었음
- 검증 스크립트 오류와 제품 결함을 구분하는 습관이 불필요한 수정을 방지함
