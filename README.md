# AI ERP Platform

저장소: https://github.com/tjdrms8353-spec/ai-erp-platform (Private) — 운영 브랜치 main / 개발 브랜치 develop

B2B·B2C 통합 AI 업무 자동화 플랫폼 (설계 문서는 `docs/` 참조).

## 구조

- `frontend/` — React + Vite + TypeScript + Tailwind CSS + Zustand + TanStack Query
- `backend/` — Python + FastAPI + SQLAlchemy + Alembic
- `docs/` — 설계 문서
- `scripts/` — 유틸리티 스크립트

## 개발 환경 요구사항

- Python 3.12+, Node.js 22+, npm 10+
- (선택) Docker — 로컬 DB 등 부가 환경용. 필수 아님.

## 실행 방법

### 백엔드 (포트 8000)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate / macOS·Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- API: http://localhost:8000
- Swagger: http://localhost:8000/docs

### 프론트엔드 (포트 5173)

```bash
cd frontend
npm install
npm run dev
```

- 앱: http://localhost:5173

프론트엔드는 `VITE_API_BASE_URL`(기본 `http://localhost:8000`)로 백엔드를 호출한다.

## 종료 방법

각 터미널에서 `Ctrl+C`로 개발 서버를 종료한다.

## 테스트

```bash
# 백엔드 (backend/ 디렉터리에서)
.venv\Scripts\python.exe -m pytest tests/ -v

# 프론트엔드 타입 검사/빌드 (frontend/ 디렉터리에서)
npm run build
```

## 환경변수

- `backend/.env.example`, `frontend/.env.example`을 각 `.env`로 복사해 값을 설정한다.
- 실제 비밀번호·API 키는 커밋하지 않는다.

## 현재 상태 (2026-12-11)

- 1~7단계 로컬 기능 개발 완료 — B2B(거래처/상품/매출/매입/재고/미수금)·B2C(개인 가계/계좌/문서)·AI 업무 비서·OCR 문서 분석·ERP 연동 읽기 전용 API
- DB: 로컬 개발 SQLite / 운영 TiDB Cloud(마이그레이션 22개 적용·검증 완료, 전환은 별도 절차 — `docs/MULTI_PC_SETUP_GUIDE.md`)
- OCR 한국어 사용 시: `backend/tessdata/`에 kor.traineddata 필요(용량 문제로 미포함 — `docs/MULTI_PC_SETUP_GUIDE.md`의 설치 절차 참조)
- 멀티 PC 개발·TiDB 전환 절차: `docs/MULTI_PC_SETUP_GUIDE.md`
