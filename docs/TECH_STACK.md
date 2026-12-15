# 전체 기술 스택 및 기술 선정 이유

> 실제 코드·requirements.txt·package.json·Dockerfile 기준으로 전수 조사하여 작성. 기준일: 2026-12-15
> 상태 구분: ✅ 운영 검증 완료 / 🔧 실제 구현(로컬 검증) / 📦 설치만(미사용 또는 보조)

## 1. 프론트엔드

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| React 18 | ✅ | 컴포넌트 기반 UI — 업무 화면 20여 개를 재사용 가능한 구조로 개발. `frontend/src/pages` |
| TypeScript | ✅ | 타입 안정성 — API 응답과 화면 상태의 불일치 오류를 컴파일 시점에 차단 |
| Vite | ✅ | 빠른 개발 서버와 production build(실측 4초 내외) — 라우트 단위 코드 분할로 초기 로딩 최소화 |
| Tailwind CSS | ✅ | 유틸리티 CSS — 디자인 시스템 일관성(색상·여백·글꼴 통일)과 반응형을 클래스로 신속 구현 |
| Zustand | ✅ | 인증·워크스페이스 전역 상태 — localStorage persist로 로그인 유지. `stores/useAuthStore.ts` |
| TanStack Query | ✅ | 서버 상태 캐싱·자동 재검증 — 워크스페이스 전환 시 캐시 초기화로 데이터 혼합 방지 |
| React Router | ✅ | SPA 라우팅 — 비로그인 홈페이지/가이드와 인증 영역(/app) 분리 |
| Vitest | ✅ | 프론트엔드 테스트 120개 — jsdom으로 실제 렌더링 검증 |

## 2. 백엔드

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| Python 3.12 | ✅ | 빠른 개발·풍부한 생태계 — AI·OCR 라이브러리 접근성 |
| FastAPI | ✅ | 비동기 API·자동 OpenAPI 문서·의존성 주입 — 인증/권한 검증을 deps로 구조화. `app/api` |
| SQLAlchemy 2.x | ✅ | ORM — SQLite/TiDB 양쪽 호환 쿼리 작성(이중 환경 전략의 핵심) |
| Alembic | ✅ | 스키마 버전 관리 — 운영 DB에 단계적 적용, 롤백 가능. `alembic/versions` |
| Pydantic | ✅ | 요청/응답 스키마 검증 — 잘못된 입력을 422로 명확히 거부 |
| httpx | ✅ | Gemini API·S3(R2) 호출 — 비동기 지원, 타임아웃 제어로 무한 대기 방지 |
| Pytest | ✅ | 백엔드 회귀 436개 — 승인/멱등성/격리 등 업무 규칙을 결정적으로 검증 |

## 3. 데이터베이스·저장소

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| SQLite | 🔧 | 로컬 개발 기본 — 설치 없이 즉시 개발 가능, 테스트 격리 |
| TiDB Cloud | ✅ | 운영 DB — MySQL 호환+서버리스 무료 티어. TLS 필수, SQLAlchemy mysql+pymysql로 연결. `ai_erp` 데이터베이스 |
| MySQL 호환 SQL | ✅ | TiDB 문법 제약 고려 — NULLS LAST 미지원 등을 회귀로 검출해 호환 패턴 적용 |
| Cloudflare R2 | ✅ | 영속적 파일 저장 — 무료 10GB/월·송신 무료. Render ephemeral 파일시스템 문제의 해결책. `app/services/storage/s3.py` |
| S3 호환 API·SigV4 | ✅ | R2가 S3 API 호환 — 외부 SDK 없이 SigV4 서명을 직접 구현해 의존성 최소화(sha256 페이로드 해시·HMAC 체인) |
| SHA256 | ✅ | 파일 무결성 — 업로드/다운로드 해시 비교와 중복 파일 재사용 근거 |

## 4. AI·문서 처리

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| Gemini API(gemini-3.1-flash-lite) | ✅ | 자연어 의도 분석 — 무료 티어 제공 모델. **가명화된 명령 구조만 전송**하는 보안 설계. `app/services/llm` |
| rules 기반 처리 | ✅ | 외부 AI 없이 동작하는 내부 분류 — 429/타임아웃 시 안전한 대체 경로이자 문서 분석 기본값 |
| Ollama | 🔧 | 로컬 개발 선택지 — 외부 전송 없는 로컬 LLM 모드 보존(운영 미사용) |
| Tesseract OCR(kor+eng) | ✅ | 문서 텍스트 인식 — 서버 내부 실행으로 원문 외부 유출 원천 차단. 한국어 실측 96% 신뢰도 |
| pypdfium2 | ✅ | PDF 렌더링·텍스트 추출 — 텍스트 PDF는 직접 추출, 스캔 PDF는 페이지별 OCR |

## 5. 인증·보안

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| JWT | ✅ | stateless 인증 — token_version으로 로그아웃·비밀번호 변경 시 전체 무효화 |
| RBAC | ✅ | owner/admin/member/viewer 역할 — 서버에서 모든 요청에 강제. `app/core/rbac.py` |
| TLS | ✅ | TiDB 필수 요건 + 전 구간 HTTPS |
| CORS | ✅ | 허용 출처 화이트리스트 — 운영 프론트엔드 도메인만 허용 |

## 6. 인프라·배포

| 기술 | 상태 | 선정 이유와 적용 |
|---|---|---|
| Docker | ✅ | 재현 가능한 배포 — Tesseract 언어팩 포함 이미지. `backend/Dockerfile` |
| Render | ✅ | 무료 웹 서비스 호스팅 — Docker 자동 배포, 백엔드+프론트엔드 2개 서비스 |
| GitHub | ✅ | 버전 관리 — develop(개발)/main(운영) 브랜치 전략 |

## 7. 외부 서비스 상세

### Google AI Studio / Gemini API
- **용도**: 자연어 명령의 의도 분류·도구 선택·파라미터 해석
- **인증**: API Key(환경변수 `GEMINI_API_KEY` — 비밀)
- **무료 정책**: 무료 티어 제공 — 분당/일일 요청 제한 있음(2026-12 확인). 무료 데이터는 Google 정책상 제품 개선에 사용될 수 있어 실제 데이터를 보내지 않는 구조가 전제
- **오류 대응**: 429·타임아웃 시 rules 내부 분류로 안전 대체
- **공식 문서**: https://ai.google.dev

### TiDB Cloud
- **용도**: 운영 관계형 DB
- **인증**: 사용자/비밀번호 + TLS CA
- **무료 정책**: 서버리스 무료 티어(2026-12 확인)
- **주의**: MySQL과 미세한 SQL 호환 차이(NULLS LAST 미지원 등), 유휴 연결 30분 제한으로 pool_recycle 필요
- **공식 문서**: https://docs.pingcap.com/tidbcloud

### Cloudflare R2
- **용도**: 파일 영속 저장(업로드 문서)
- **인증**: S3 호환 Access Key/Secret — SigV4 서명
- **무료 정책**: 10GB 저장·월 쓰기 100만/읽기 1000만 작업·송신 무료(2026-12 확인). 애플리케이션 자체 제한 8GB/50만/500만을 두어 여유 확보 — 실제 청구량은 대시보드 확인 필요
- **공식 문서**: https://developers.cloudflare.com/r2

### Render
- **용도**: 백엔드·프론트엔드 호스팅 및 Git 연동 자동 배포
- **무료 정책**: 무료 웹 서비스 — 절전 후 콜드스타트 발생, ephemeral 파일시스템(재배포 시 로컬 파일 유실 → R2로 해결), Shell 미제공(마이그레이션은 로컬에서 실행)
- **공식 문서**: https://render.com/docs

## 8. 검토했으나 채택하지 않은 기술

| 기술 | 이유 |
|---|---|
| boto3(AWS SDK) | R2 하나만을 위한 대형 의존성 — SigV4 직접 구현(약 100줄)으로 대체 |
| 외부 OCR API | 문서 원문 외부 전송 금지 원칙에 위배 — Tesseract 내부 실행 |
| PostgreSQL | TiDB 무료 티어가 운영 비용 0원 — MySQL 호환 전략 유지 |
