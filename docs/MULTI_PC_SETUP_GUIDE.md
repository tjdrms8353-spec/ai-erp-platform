# 멀티 PC 개발 환경 가이드 (학원/집 컴퓨터 USB 이동 작업용)

작성일: 2026-12-09 — 5단계-6 환경 복구 과정에서 수립

## 배경

이 프로젝트는 Git을 사용하지 않고 USB로 프로젝트 폴더를 통째로 이동한다.
Python 가상환경(venv)은 **PC에 종속적**이다 — 내부에 Python 설치 절대경로가 기록되므로
다른 PC로 복사하면 실행되지 않는다. 실제로 집 컴퓨터에서 만든 `.venv`가 학원 PC에서
`No Python at 'C:\Users\tjdrm\...'` 오류를 발생시킨 사례가 있다.

## 원칙: PC별 독립 가상환경

1. **가상환경은 PC마다 별도 폴더에 만들고, USB로 복사하지 않는다.**
2. 권장 명명 규칙 — 용도가 드러나는 PC별 이름 사용:
   - `backend/.venv-home` — 집 컴퓨터 전용
   - `backend/.venv-academy` — 학원 컴퓨터 전용
   - (이미 존재하는 학원 PC 환경은 `backend/.venv2` — 그대로 사용)
3. 공통 설정·문서·스크립트에 특정 PC의 절대경로(`C:\Users\...`)를 하드코딩하지 않는다.
4. USB 복사 전후로 다른 PC의 venv 폴더는 무시하거나 삭제해도 된다(각 PC가 자기 것을 다시 만들면 되므로).

## 새 PC에서 최초 1회 설정

```bash
cd backend
python -m venv .venv-home        # PC별 이름 — 예: 집이면 .venv-home, 학원이면 .venv-academy
.venv-home/Scripts/python.exe -m pip install -r requirements.txt   # 고정 버전 그대로, 임의 업그레이드 금지
```

검증:
```bash
.venv-home/Scripts/python.exe -c "import fastapi, sqlalchemy, uvicorn; print('ok')"
.venv-home/Scripts/python.exe -m pip check
```

## 일상적인 실행 명령(PC별 venv 이름만 바꿔 사용)

```bash
# 백엔드
cd backend
.venv-home/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 테스트
.venv-home/Scripts/python.exe -m pytest -m "not real_llm" -q

# 프론트엔드(venv 무관, Node만 필요)
cd frontend
npm ci   # 최초 1회 또는 package.json 변경 시
npm run dev
```

## 요구 환경(양쪽 PC 공통)

- Python 3.12.x (3.12.10 확인됨) — requirements.txt의 패키지가 3.12 기준 고정
- Node.js 24.x + npm
- Ollama + qwen3:4b 모델 — 실제 LLM 기능·검증에 필요(없으면 결정적 테스트만 가능)
- Tesseract OCR(선택) — 없거나 경로가 다르면 tests/test_ocr.py 14건이 환경 의존 skip 처리됨.
  PC마다 설치 경로가 다를 수 있으므로 `backend/.env`의 `TESSERACT_CMD`를 자기 PC 경로로 맞춘다.
  예: 학원 PC `C:/Program Files/Tesseract-OCR/tesseract.exe` — 2026-12-09에 이 항목이 이전 PC 경로를 가리켜
  OCR 테스트 14건이 skip된 사례가 있음(수치 감소 원인으로 확인·수정 완료). `.env`는 PC별 로컬 파일로 관리한다.

## USB 이동 시 체크리스트

복사에 포함해도 되는 것: 소스코드, docs, dev.db, storage, alembic 마이그레이션
복사해도 무의미한 것: `.venv*` 폴더(용량만 차지), `node_modules`(재설치가 빠름), `__pycache__`
복사하면 안 되는 것: 없음 — 단 `.env`가 있다면 로컬 비밀값이므로 USB 분실에 주의

## 문제 해결

- `No Python at '...'` 오류 → 다른 PC에서 만든 venv를 실행한 것. 자기 PC용 venv를 새로 만든다.
- `ModuleNotFoundError` → `pip install -r requirements.txt` 미실행. 고정 버전으로 설치한다.
- pip check broken → 다른 PC에서 설치된 잘못된 버전 잔존. venv를 삭제하고 새로 만드는 것이 안전하다.

---

## TiDB Cloud 테스트 DB 준비 절차(2026-12-11 추가 — 사용자 수동 작업)

TiDB 접속 정보가 없으므로 아래 절차로 무료 테스트 클러스터를 생성한다(비용 0원, Serverless 무료 한도 내).

1. https://tidbcloud.com 접속 → 무료 계정 가입(이메일 또는 GitHub)
2. `Create Cluster` → **Serverless** 선택 → 리전 Singapore 또는 Tokyo(한국 지연 최소) → 클러스터명 예: ai-erp-test
3. 생성 후 `Connect` → `Connect with` 드롭다운에서 일반 드라이버 선택 시 표시되는 정보 확인:
   - HOST: `xxxx.xxxx.ap-northeast-1.aws.tidbcloud.com` 형태
   - PORT: `4000`
   - USER: `xxxx.root` 형태
   - PASSWORD: 최초 생성 시 표시(분실 시 콘솔에서 재설정)
4. **테스트 전용 데이터베이스 생성**: SQL 편집기(Chat2Query)에서 `CREATE DATABASE ai_erp_test;` 실행
   - 운영용과 분리하기 위해 반드시 `_test` 접미사 권장 — 이 DB에서만 downgrade 등 파괴적 검증 수행
5. CA 인증서: Connect 대화상자의 `Download CA Cert` — 파일을 `backend/certs/tidb-ca.pem` 등에 저장
6. `backend/.env`에 아래 항목 입력(비밀번호는 .env에만):
   ```
   DB_HOST=<호스트>
   DB_PORT=4000
   DB_NAME=ai_erp_test
   DB_USER=<사용자>
   DB_PASSWORD=<비밀번호>
   DB_SSL_CA=certs/tidb-ca.pem
   DB_SSL_VERIFY=true
   ```
7. 입력 완료 후 "TiDB 계속" 지시 — 연결 검증·마이그레이션·실접속 테스트를 이어서 진행

주의: TiDB Cloud Serverless는 사용 없으면 자동 절전되며 첫 연결 시 수 초 지연될 수 있다.
비밀번호·전체 접속 문자열을 채팅이나 문서에 기록하지 않는다.


## TiDB 검증 상태(2026-12-11)
- ai_erp_test: 연결·마이그레이션 왕복·실접속 9건 검증 완료. 재현 절차: backend에서 `set -a; . ./.env.tidb; set +a` 후 alembic/pytest 실행(비밀번호는 .env.tidb에만)
- 운영 ai_erp는 미접속 — 전환은 별도 승인 필요


## 운영 전환 상태(2026-12-11)
- ai_erp 운영 DB 스키마 적용 완료. 운영 적용 시: .env.tidb.prod에 비밀번호 입력 후 backend/.env에 반영(APP_ENV=production 포함). 로컬 개발은 sqlite 유지가 원칙 — 전환은 별도 승인.


## 운영 전용 계정(2026-12-11)
- 런타임: `<클러스터접두사>.ai_erp_app`(ai_erp DML 전용, .env.tidb.prod에 기록). 스키마 변경·마이그레이션: root(.env.tidb). Serverless 계정명은 클러스터 접두사 필수.


## GitHub 저장소(2026-12-11 연결)
- 저장소: https://github.com/tjdrms8353-spec/ai-erp-platform (Private)
- 다른 PC 시작: `git clone <저장소주소>` 후 develop 브랜치 체크아웃 — .env·tessdata·가상환경은 미포함이므로 이 가이드 절차로 로컬 재구성 필요

## 운영 Render 환경변수 — Gemini 연동(2026-12-14 확정)

백엔드 서비스(ai-erp-platform) → Environment에 아래를 추가:
- LLM_PROVIDER=gemini
- LLM_EXTERNAL_ENABLED=true
- LLM_API_KEY=<AI Studio에서 발급한 키 — 저장소·채팅에 기재 금지>
- GEMINI_MODEL=gemini-3.1-flash-lite
- GEMINI_MAX_INPUT_CHARS=12000 (선택 — 기본값 동일)

적용 순서: ① 환경변수 입력·저장(자동 재배포) ② Events에서 Live 확인 ③ /api/v1/assistant/provider/status 호출로 provider=gemini·available=true 확인

주의 사항:
- 무료 티어는 전송 데이터가 Google 제품 개선에 사용됨 — 민감 업무는 rules/로컬 유지 검토
- 전송 전 민감 패턴(주민·사업자·전화·이메일·카드·계좌·토큰) 자동 마스킹 + 입력 12000자 절단 적용 중
- 단, 이름·거래처명·금액 등 비정형 정보는 마스킹 불가 — 기밀 워크스페이스는 ai_assistant 모듈 비활성 또는 rules 모드 권고
- RPM 버스트 제한 있음 — 429 시 LLM_RATE_LIMITED로 명확히 실패(자동 폴백 없음, 재시도는 사용자 판단)
- rules/ollama 복귀는 LLM_PROVIDER 값만 변경하면 됨
