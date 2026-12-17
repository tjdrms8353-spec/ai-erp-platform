<div align="center">

# AI ERP Platform

**AI가 제안하고, 사람이 승인하는 안전한 업무 자동화**<br>
개인·개인사업자·기업을 위한 AI 비서 기반 업무 관리 플랫폼 — 자연어 조회·OCR·승인 기반 자동화·외부 ERP 연동 API

[![Service](https://img.shields.io/website?url=https%3A%2F%2Fai-erp-frontend-nj1j.onrender.com&style=flat-square&label=Service&up_message=online&up_color=2EF2C4&down_message=offline&logo=render)](https://ai-erp-frontend-nj1j.onrender.com)
[![Backend API](https://img.shields.io/website?url=https%3A%2F%2Fai-erp-platform.onrender.com%2Fapi%2Fv1%2Fhealth&style=flat-square&label=Backend%20API&up_message=online&up_color=3D8BFF&down_message=offline&logo=fastapi)](https://ai-erp-platform.onrender.com/api/v1/health)
[![Last Commit](https://img.shields.io/github/last-commit/tjdrms8353-spec/ai-erp-platform?style=flat-square&color=2EF2C4)](https://github.com/tjdrms8353-spec/ai-erp-platform/commits/main)
[![Repo Size](https://img.shields.io/github/repo-size/tjdrms8353-spec/ai-erp-platform?style=flat-square&color=8B7BFF)](https://github.com/tjdrms8353-spec/ai-erp-platform)
[![Top Language](https://img.shields.io/github/languages/top/tjdrms8353-spec/ai-erp-platform?style=flat-square&color=FFC857)](https://github.com/tjdrms8353-spec/ai-erp-platform)
[![Languages](https://img.shields.io/github/languages/count/tjdrms8353-spec/ai-erp-platform?style=flat-square&color=FFC857)](https://github.com/tjdrms8353-spec/ai-erp-platform)

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![TiDB](https://img.shields.io/badge/TiDB%20Cloud-CC0000?style=for-the-badge&logo=tidb&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Gemini](https://img.shields.io/badge/Google%20Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Tesseract](https://img.shields.io/badge/Tesseract%20OCR-4B8BBE?style=for-the-badge&logo=tesseract&logoColor=white)
![Cloudflare R2](https://img.shields.io/badge/Cloudflare%20R2-F38020?style=for-the-badge&logo=cloudflare&logoColor=white)
![Render](https://img.shields.io/badge/Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)

![Tests](https://img.shields.io/badge/Backend%20Tests-453%20passed-2EF2C4?style=flat-square)
![OCR](https://img.shields.io/badge/OCR-Korean%20%C2%B7%20Internal-3D8BFF?style=flat-square)
![Privacy](https://img.shields.io/badge/AI%20Privacy-Pseudonymized-8B7BFF?style=flat-square)
![Integration](https://img.shields.io/badge/ERP%20API-Read--only%20REST-FF6B81?style=flat-square)

### [Live Demo — ai-erp-frontend-nj1j.onrender.com](https://ai-erp-frontend-nj1j.onrender.com) · 회원가입 없이 원클릭 데모

### [Developer Portfolio — song-seonggeun-portfolio.netlify.app](https://song-seonggeun-portfolio.netlify.app/)

</div>

---

## Overview

AI 비서가 조회·등록을 **제안**하고 사용자가 **승인**해야만 실행되는 구조로, 자동화의 편의와 데이터 안전을 동시에 확보한 업무 관리 플랫폼입니다. 실제 업무 데이터는 외부 AI에 전송되지 않는 구조적 보호 설계가 핵심입니다.

| 항목 | 내용 |
|---|---|
| 서비스 주소 | **https://ai-erp-frontend-nj1j.onrender.com** (Render) |
| 백엔드 API | https://ai-erp-platform.onrender.com |
| 개발자 | 송성근 — 1인 기획·설계·개발·배포 · [포트폴리오](https://song-seonggeun-portfolio.netlify.app/) |
| 개발 기간 | 2026. 11. 24 기획 시작 — 2026. 12. 15 운영 배포, 현재 운영 중 |
| 핵심 스택 | FastAPI · React · TiDB Cloud · Gemini · Tesseract OCR · Cloudflare R2 |
| 구성 | AI 비서(승인 기반) → B2C 가계부 → B2B 매출·매입·재고 → OCR 문서 → 외부 연동 API |

---

## 1. 프로젝트 소개

### 개발 배경

소규모 사업자와 개인의 업무는 여전히 수기 입력과 반복 작업 중심입니다. 매출·미수금·재고를 확인하려면 여러 화면을 찾아다녀야 하고, 영수증은 다시 손으로 입력하며, 자동화 도구는 잘못된 데이터가 등록될 위험이 있습니다.

이 프로젝트는 **"AI가 제안하고 사람이 승인하는"** 안전한 업무 자동화를 목표로 합니다. AI는 조회와 등록 제안만 하고, 실제 데이터 변경은 반드시 사용자 승인 후에만 실행됩니다.

### 해결하는 문제

| 기존 문제 | 해결 방법 |
|---|---|
| 업무 데이터 조회에 여러 메뉴 탐색 필요 | 자연어 질문 한 번으로 조회 ("이번 달 매출 얼마야?") |
| 반복적인 거래처·매출·일정 등록 | AI 등록 제안 + 원클릭 승인 |
| 영수증·세금계산서 수기 입력 | 한국어 OCR 자동 인식 + 등록 제안 |
| 자동화 오류 위험 | 승인 전 데이터 변경 없음·중복 실행 방지·멱등성 |
| 개인 가계부와 사업 업무의 분리 | 하나의 워크스페이스 구조로 통합 관리 |
| AI에 기업 데이터 유출 위험 | 실제 데이터는 서버 내부에서만 처리, 외부 AI에는 가명화된 명령 구조만 전송 |

### 개발 기간 및 현재 상태

- **기획 시작**: 2026년 11월 24일
- **운영 배포 완료**: 2026년 12월 15일 현재 운영 중
- 개발 브랜치 `develop`, 운영 브랜치 `main`

---

## 2. 주요 기능

### 사용자별 기능

**개인** — 계좌·자산 관리, 수입·지출과 카테고리 분석, 일정·할 일, 문서 보관과 OCR, AI 비서

**개인사업자** — 거래처·상품 관리, 매출·매입 등록, 부분 입금·부분 입고, 미수금·재고, 경비, 증빙 문서 OCR

**기업** — 구성원 초대와 역할 권한(owner/admin/member/viewer), 승인 기반 업무 자동화, 외부 ERP 연동 API

### 핵심 차별점

1. **승인 기반 AI 자동화** — AI가 제안만 하고 사용자가 승인할 때만 실행. 승인 전 데이터 변경 없음, 중복 실행 방지
2. **구조적 데이터 보호** — 실제 거래처명·금액·문서 원문·대화 기록은 외부 AI에 전송되지 않는 구조(가명화 + 페이로드 검증 게이트)
3. **내부 OCR** — Tesseract 한국어 OCR을 서버에서 직접 실행, 문서 원문이 외부로 나가지 않음
4. **영속적 파일 저장** — Cloudflare R2 객체 저장소로 재배포 후에도 파일 유지(무결성 SHA256 검증)

---

## 3. 서비스 이용 방법

### 데모 체험 (회원가입 불필요)

홈페이지의 데모 버튼(개인/개인사업자/기업)을 누르면 가상 샘플 데이터가 준비된 격리 환경으로 즉시 진입합니다. 방문자별 분리, 24시간 후 만료, 파일 5개·AI 30회 제한.

### 사용자 가이드

사이트 내 **사용 가이드**(비로그인 접근 가능): https://ai-erp-frontend-nj1j.onrender.com/guide
문서: [docs/USER_GUIDE.md](docs/USER_GUIDE.md)

---

## 4. 기술 스택

### 프론트엔드

React 18 · TypeScript · Vite · Tailwind CSS · Zustand · TanStack Query · React Router · Vitest

### 백엔드

Python 3.12 · FastAPI · SQLAlchemy 2.x · Alembic · Pydantic · httpx · Pytest

### 데이터·인프라

TiDB Cloud(MySQL 호환, 운영) · SQLite(로컬 개발) · Cloudflare R2(S3 호환 객체 저장소) · Render(Docker 배포) · GitHub

### AI·문서 처리

Google Gemini API(gemini-3.1-flash-lite, 의도 분석 전용) · rules 기반 내부 처리(대체 경로) · Ollama(로컬 개발 선택) · Tesseract OCR(kor+eng) · pypdfium2

기술별 선정 이유와 적용 상세: [docs/TECH_STACK.md](docs/TECH_STACK.md)

---

## 5. 시스템 아키텍처

```mermaid
flowchart LR
    subgraph Client["브라우저"]
        UI["React SPA<br/>(Vite 빌드)"]
    end
    subgraph Render["Render (Docker)"]
        FE["프론트엔드<br/>정적 호스팅"]
        BE["백엔드 FastAPI<br/>+ OCR 워커 스레드"]
    end
    subgraph Data["데이터"]
        DB[("TiDB Cloud<br/>ai_erp")]
        R2[("Cloudflare R2<br/>파일 객체")]
    end
    subgraph External["외부 서비스"]
        GEM["Gemini API<br/>가명화 명령 구조만"]
        BI["외부 BI 시스템<br/>(dayribbon 등)"]
    end
    UI --> FE
    UI -->|HTTPS + JWT| BE
    BE -->|TLS + SQL| DB
    BE -->|SigV4 서명| R2
    BE -->|의도 분석만| GEM
    BI -->|REST 읽기 전용<br/>클라이언트별 토큰| BE
```

### AI 비서 처리 흐름 — 외부 전송 없는 구조

```mermaid
sequenceDiagram
    participant U as 사용자
    participant S as 서버(내부)
    participant G as Gemini
    U->>S: "이번 달 매출 얼마야?"
    S->>S: 가명화 — 엔티티를 임시 식별자로 치환
    S->>G: 가명화된 명령 구조(의도 분석 요청)
    Note over S,G: 페이로드 검증 게이트 — 금액·필드명·대화기록 감지 시 차단
    G-->>S: 의도 분류 + 도구 + 파라미터(가명 상태)
    S->>S: 파라미터 복원(실제 값) + 도구 실행 + DB 조회
    S->>S: 서버 템플릿으로 답변 작성(LLM 미사용)
    S-->>U: 실제 수치가 포함된 답변
```

**원칙**: 실제 데이터 조회 결과·대화 기록·OCR 원문은 어떤 경로로도 외부 AI에 전송되지 않습니다. 안전하게 구조화할 수 없는 요청은 내부 rules 처리로 대체됩니다.

### 승인 기반 자동화

```mermaid
flowchart LR
    Q["사용자 요청<br/>'거래처 등록해줘'"] --> P["AI 제안 생성<br/>(미실행 상태)"]
    P --> V{"사용자 확인"}
    V -->|거절| X["종료 — 변경 없음"]
    V -->|승인| E["서버 실행<br/>멱등키 검사"]
    E --> R["실제 등록 + 결과 보고"]
    E --> D["중복 실행 시<br/>기존 결과 반환"]
```

### OCR·파일 저장 흐름

```mermaid
flowchart LR
    UP["파일 업로드<br/>png·jpg·pdf ≤20MB"] --> V["시그니처 검증<br/>SHA256 해시"]
    V --> S["R2 저장소<br/>(ws 키 격리)"]
    V --> D["DB 메타 기록"]
    S --> O["OCR 워커<br/>Tesseract kor+eng"]
    O --> A["내부 문서 분석<br/>유형 분류·필드 추출"]
    A --> P["등록 제안 → 사용자 승인"]
```

---

## 6. 데이터베이스 구조

- 운영: TiDB Cloud `ai_erp` — Alembic 마이그레이션으로 스키마 버전 관리
- 핵심 테이블: users·workspaces·memberships(격리·권한), customers·products·sales·sales_items·purchases·inventory(B2B), personal_accounts·personal_transactions·personal_schedules·personal_todos(B2C), uploaded_files·ocr_jobs(문서), assistant_conversations·assistant_messages·assistant_tool_runs(AI), storage_usage_counters(사용량 제한)
- 상세: [docs/DATABASE_ERD.md](docs/DATABASE_ERD.md)

## 7. 프로젝트 폴더 구조

```
ai-erp-platform/
├── frontend/          # React SPA — pages(화면) · components · api · stores
├── backend/
│   ├── app/
│   │   ├── api/v1/    # FastAPI 라우터(auth·demo·b2b·b2c·files·ocr·assistant …)
│   │   ├── services/  # 업무 로직(demo·files·ocr·assistant·storage …)
│   │   ├── db/models/ # SQLAlchemy 모델(core·b2b·b2c)
│   │   └── core/      # 설정·보안·RBAC
│   ├── alembic/       # 마이그레이션 이력
│   └── tests/         # pytest 436개
├── docs/              # 설계·가이드·보고서(하단 링크)
└── Dockerfile/Render  # backend/Dockerfile — 운영 배포
```

## 8. 로컬 개발 환경

### 요구사항

Python 3.12+, Node.js 22+, npm 10+

### 백엔드 (포트 8000)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate / macOS·Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- 기본 SQLite로 동작 — 별도 DB 설치 불필요
- Swagger: http://localhost:8000/docs

### 프론트엔드 (포트 5173)

```bash
cd frontend
npm install
npm run dev
```

### 주요 환경변수 (backend/.env — 커밋 금지)

| 변수 | 용도 | 기본값 |
|---|---|---|
| `DATABASE_URL` | DB 연결 | `sqlite:///./dev.db` |
| `DB_HOST` 등 | TiDB 사용 시 mysql+pymysql 자동 구성 | — |
| `JWT_SECRET` | 토큰 서명 키 | 개발용 |
| `LLM_PROVIDER` | `gemini`/`ollama`/`rules` | rules |
| `GEMINI_API_KEY` | Gemini 키(비밀) | — |
| `STORAGE_BACKEND` | `local`/`s3` | local |
| `S3_ENDPOINT`·`S3_BUCKET`·`S3_ACCESS_KEY`·`S3_SECRET_KEY` | R2 연결 | — |

## 9. 테스트 및 운영 검증

| 항목 | 결과 |
|---|---|
| 백엔드 회귀 | **436 passed**(LLM 평가 9건 제외) |
| 프론트엔드 | **120 passed** · production build 성공 |
| Gemini 조회 20개·실행 제안 9개 도구 | 실제 API 실검증 완료 |
| 승인 전 변경 방지·승인 후 실행·중복 방지 | 운영 실측 검증 |
| 한국어 OCR | 운영 실측 completed(인식 정상) |
| R2 왕복 PUT/GET/HEAD/DELETE + SHA256 | 실제 API 검증 |
| 재배포 후 파일 유지 | 운영 실측 검증(ephemeral 문제 해결) |
| 워크스페이스 격리·비인증 차단 | 운영 실측 검증 |

상세: [docs/TEST_REPORT.md](docs/TEST_REPORT.md)

## 10. 주요 문제 해결 사례

- **TiDB `NULLS LAST` 미지원** — MySQL 호환 정렬로 교체, 운영 대화 목록 복구
- **AI 보안 정책과 자연어 응답의 충돌** — Gemini=구조 해석/서버=데이터 처리 분리로 해결
- **가명화 과잉으로 등록 실패** — 업무 용어 화이트리스트 도입
- **Render ephemeral 파일시스템** — Cloudflare R2 영속 저장소 도입(SigV4 직접 서명)
- **alembic 비밀번호 `%` interpolation 오류** — URL 이스케이프 수정

전체 20여 건의 사례: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

## 11. 현재 범위와 알려진 한계

**미검증·제한 사항(허위 완료 아님)**

- 비정형 고유명사의 가명화는 휴리스틱 기반 — 완전 차단을 보장하지 않으며, 조회 결과·원문은 구조적으로 미전송
- 대용량 실사용 부하는 미검증(무료 인프라 규모)
- 애플리케이션의 R2 사용량 제한(8GB 등)은 근사치 — 실제 청구량은 Cloudflare 대시보드 확인 필요
- dayribbon 연동: ERP 측 데이터 제공은 운영 배포·실측 완료(2026-12-17, available 10) — dayribbon 측 분석 반영은 해당 프로젝트 세션에서 진행
- 무료 Render는 콜드스타트 시 첫 응답이 최대 1분 소요

## 12. 향후 개선 방향

- 답변 템플릿 다양화(복수 조회 라벨 정리)
- AI 정확도 벤치마크 확대
- 사용량 대시보드(관리자용)
- 데모 데이터 정기 정리 자동화 고도화

상세 백로그: [docs/IMPLEMENTATION_BACKLOG.md](docs/IMPLEMENTATION_BACKLOG.md)

## 13. 문서 모음

| 문서 | 내용 |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 사용자 매뉴얼(사이트 내 가이드와 동일 내용) |
| [docs/TECH_STACK.md](docs/TECH_STACK.md) | 전체 기술 스택·선정 이유·외부 서비스 |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | 문제 해결 사례 |
| [docs/API_SPEC.md](docs/API_SPEC.md) | API 명세 |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | 날짜별 개발 기록 |
| [docs/PROJECT_FINAL_REPORT.md](docs/PROJECT_FINAL_REPORT.md) | 프로젝트 최종 보고서 |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | 테스트 보고서 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 시스템 설계 |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | 요구사항 정의 |

---

## 14. About — 개발자

**송성근 (Song Seonggeun)** — 1인 기획·설계·개발·배포

- **포트폴리오**: https://song-seonggeun-portfolio.netlify.app/
- **GitHub**: https://github.com/tjdrms8353-spec
- 이 프로젝트는 기획(요구사항 정의)부터 DB 설계·백엔드·프론트엔드·AI 연동·OCR·운영 배포까지 전 과정을 직접 수행한 개인 프로젝트입니다
- 상세 개발 과정과 문제 해결 기록: [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) · [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
