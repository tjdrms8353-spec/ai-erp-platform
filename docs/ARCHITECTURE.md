# ARCHITECTURE

> 최종 갱신: 2026-11-24 (1단계-3 설계 수정 반영)

## 1. 전체 구조

```
[React SPA (Vite + Tailwind)]
        │  REST/JSON (JWT)
        ▼
[FastAPI Backend]
  ├─ API Layer      : 라우터, 인증/권한 의존성, 요청 검증
  ├─ Service Layer  : 비즈니스 로직, 권한·승인·감사 처리
  ├─ AI Service     : 문서 분석 파이프라인, LLM 비서(도구 호출)
  ├─ Module Layer   : ERP 모듈, 개인 관리 모듈(재사용 가능한 도메인)
  └─ Data Layer     : SQLAlchemy 모델, Alembic 마이그레이션
        │
        ▼
[TiDB (MySQL 호환)]  +  [파일 스토리지: 로컬 디스크 우선 / 배포 시 S3 호환 검토]
        │
        ▼
[비동기 작업: 문서 분석 등] — 초기 BackgroundTasks, 부하 시 Celery+Redis(필요 시점 도입)
```

## 2. 멀티테넌트 / 워크스페이스

- `Workspace`가 최상위 테넌트 단위. 모든 업무 데이터 테이블에 `workspace_id` FK(NOT NULL) 필수.
- `Membership(user_id, workspace_id, role)`로 사용자-워크스페이스-역할 연결. 역할은 `owner/admin/member/viewer` 4종.
- 개인(B2C)도 '개인 워크스페이스'를 자동 생성해 동일한 격리 모델 적용 → B2B/B2C 로직 통일.
- 모든 쿼리는 워크스페이스 컨텍스트(요청의 활성 워크스페이스) 기준으로 필터링. `get_current_workspace` 의존성에서 강제.
- **교차 참조 방지**: 리소스 간 참조는 동일 `workspace_id` 내에서만 허용. 서비스 계층에서 참조 대상의 workspace 일치 여부를 검증하고, 가능하면 `(workspace_id, id)` 복합 FK로 DB 수준 방어.

## 3. 계층별 책임

| 계층 | 책임 |
|---|---|
| API Layer | 라우팅, 인증·권한·워크스페이스 컨텍스트 의존성, 입력 스키마 검증(Pydantic) |
| Service Layer | 업무 규칙, 트랜잭션, 감사 로그 기록, 승인 플로우, 재고/수금 등 무결성 규칙 |
| AI Service | 문서 분류/추출/검증, LLM 도구 호출(읽기 전용 + 승인 기반 쓰기) |
| Module Layer | ERP/개인 모듈의 CRUD 서비스. 프론트엔드 모듈 플래그와 1:1 대응 |
| Data Layer | 모델 정의, 마이그레이션 |

## 4. AI 안전 설계

- **읽기**: LLM이 호출 가능한 도구는 조회 API만 노출(SELECT 전용 서비스).
- **쓰기**: LLM은 "실행 제안"만 생성. 실제 반영은 `pending_actions` 테이블에 저장 → 사용자 승인 → 검증된 API로 실행.
- **문서 자동 등록**: 추출 → 구조화 → 검증 → 사용자 검토 화면 → 승인 시 **`document_types.field_mapping`에 정의된 도메인 서비스로만** 반영.
  - `field_mapping`이 가리킬 수 있는 대상은 코드 상수(`target_registry`)로 관리되는 허용 서비스 목록으로 제한.
  - AI 출력/요청 본문이 임의 테이블명·SQL·엔드포인트를 지정할 수 없다.
  - 승인 시 단일 DB 트랜잭션으로 반영하고 `documents.status`를 `registered`로 전이.
- **중복 실행 방지**: `pending_actions.idempotency_key`와 API `Idempotency-Key`로 동일 실행의 중복 반영을 차단. 실행 전 권한·워크스페이스 재검사.
- 모든 AI 실행은 `ai_runs` 테이블에 입력·출력·토큰 사용량·상태 기록(비용 추적).

### 문서 상태 전이
```
draft → analyzing → review → approved → registered
                  ↘ error(재시도 가능)   ↘ rejected(사유 기록)
```

## 5. 문서 처리 파이프라인

```
업로드 → 파일 검증(유형/크기/경로/해시/MIME) → 저장 → 작업 큐 등록
  → 텍스트 추출(PyMuPDF / OCR: Tesseract 우선 → 정확도 부족 시 PaddleOCR 비교, LLM 폴백)
  → 문서 유형 분류(LLM 또는 규칙+LLM)
  → 필드 추출(LLM 구조화 출력, JSON Schema 강제)
  → 검증(필수 항목·형식·중복: sha256/문서번호/금액+날짜)
  → 검토 대기(review) → 사용자 승인 → field_mapping 기반 도메인 반영(registered) | 거부(rejected)
```

## 6. 프론트엔드 구조

- 모듈 플래그 기반 동적 라우팅/메뉴 (`modules` 배열로 메뉴 생성)
- 페이지: 온보딩, 대시보드, 매출/매입/경비/거래처/재고/발주/입출고/수금, 문서함, 일정·할일, AI 비서 채팅, 알림 센터, 설정(워크스페이스/모듈/멤버/권한/비밀번호)
- 상태관리: React Query(서버 상태) + Zustand(워크스페이스/인증/UI)
- 타입: FastAPI OpenAPI → `openapi-typescript`로 프론트 타입 생성

## 7. 인프라/배포

- 로컬: Docker Compose(FastAPI + MySQL 8 개발 DB + 선택적 Redis)
- 배포 후보: Render 웹서비스 + TiDB Cloud + (필요 시) S3 호환 스토리지 — TiDB 호환성은 개발 초기부터 검증
- 환경변수: `DATABASE_URL`, `JWT_SECRET`, `LLM_API_KEY`, `OCR_ENGINE`, `STORAGE_*`, `CORS_ORIGINS`

## 8. Alembic 마이그레이션 관리

- 모든 스키마 변경은 Alembic으로 버전 관리.
- 마이그레이션 파일은 영역별 디렉터리(`versions/core|b2b|b2c|ai/`)와 prefix로 구분.
- **작성 담당**: 개발자 A 단독 소유. B는 스키마 변경이 필요하면 A에게 요청.
- `alembic heads` 단일 head 유지, 머지 시 리비전 체인 충돌 방지(순차 리비전).

## 9. 점진적 품질/보안 검증 원칙

- 보안·워크스페이스 격리·데이터 무결성 테스트는 **각 기능 개발 시점에 함께 작성**한다(마지막 단계 집중 금지).
- 각 단계 완료 조건에 해당 기능의 격리·권한·무결성 테스트 통과를 포함.
- 교차 워크스페이스 접근 차단, 음수 재고, 중복 차감/수금, AI 무단 변경 시도 등 핵심 시나리오는 해당 기능 단계에서 즉시 테스트.

## 10. 프로젝트 폴더 구조 (2인 충돌 최소화)

```
ai-erp-platform/
├── frontend/
│   └── src/
│       ├── api/            # API 클라이언트 + openapi 생성 타입
│       ├── components/     # 공통 UI (layout/, ui/)
│       ├── features/       # 기능별 독립 모듈: auth, workspace, dashboard,
│       │                   #   b2b/, b2c/, documents/, ai-assistant/, settings/
│       ├── hooks/  stores/(Zustand)  types/  lib/  routes/  test/
├── backend/
│   ├── app/
│   │   ├── core/           # config, security(JWT), deps(workspace ctx), rbac, audit, exceptions
│   │   ├── db/models/      # SQLAlchemy 모델 (core/b2b/b2c/ai 패키지 분리)
│   │   ├── schemas/        # Pydantic 요청/응답
│   │   ├── api/v1/         # 라우터 (auth, workspaces, b2b/, b2c/, documents, files, ai, dashboard)
│   │   ├── services/       # core/, b2b/, b2c/, ai/ 비즈니스 로직
│   │   ├── workers/        # 문서 분석 백그라운드 작업
│   │   └── utils/
│   ├── alembic/versions/{core,b2b,b2c,ai}/   # 영역별 마이그레이션 분리
│   ├── tests/              # app 외부: unit/, integration/(격리·권한·무결성), conftest.py, fixtures/
│   └── pyproject.toml
├── docs/  scripts/  docker-compose.yml  .gitignore  .env.example  README.md
```

- `api/`·`services/`·`models/`는 리소스/영역별 파일 분리 → A/B 작업 영역이 파일 단위로 분리.
- Alembic은 `versions/{영역}/` + prefix로 구분, A 단독 소유.
- 공유 파일(`main.py` 라우터 등록, `types.ts`)은 초기 스캐폴드 시 확정 후 변경 최소화.

## 11. 확장성 고려

- 문서 유형은 `document_types` + `field_mapping`으로 코드 수정 없이 확장 가능하게 설계(허용 target은 registry로 제한).
- 모듈은 독립 라우터·서비스·마이그레이션 단위로 분리, 향후 MES 등은 별도 모듈로 추가.
- `ai_tools` 레지스트리 패턴: 새 도구(조회/제안)를 등록식으로 추가.
- LLM 공급자는 공통 인터페이스(어댑터)로 추상화하여 교체 가능. 유료 사용 전 사용자 승인.


---

## 파일 저장소 아키텍처(4단계-1)

```
업로드 요청 → 검증(확장자→크기 스트리밍→시그니처→무결성) → SHA-256 중복 검사
  → StorageBackend.save(UUID 키, 원자적 tmp→final) → DB 등록(실패 시 저장 파일 삭제 보상)
  → 저장소 존재 재확인 → 응답
```

- **StorageBackend 추상화**: `save/open_read/exists/delete/size` — 로컬 구현 완료, 외부 객체 저장소(S3 호환)는 동일 인터페이스로 교체 가능. 환경변수 `STORAGE_BACKEND`/`STORAGE_LOCAL_PATH`.
- **보안 경계**: 업로드 파일은 웹 공개 디렉터리에 두지 않으며(정적 마운트 없음) 인증 API로만 제공. 저장 키는 서버 생성 UUID — 원본 파일명과 무관. 키 문자 검증+resolve 후 루트 외부 차단으로 경로 조작 방지.
- **픽셀 폭탄 방지**: Pillow MAX_IMAGE_PIXELS 상한 + 실제 디코딩 검증.
- **정합성**: 파일시스템-DB 분리 불가피 — 원자적 저장, 실패 보상, 고아 파일 정리는 보존 기간 정책(미구현, 별도 승인 필요).
- **Render 배포 주의**: 인스턴스 로컬 디스크는 임시 — 재배포/재시작 시 업로드 파일 소실. 상용 배포 전 외부 객체 저장소 필수(4단계-1은 로컬 개발만).


### OCR 처리 아키텍처(4단계-2)

```
OCR 요청 → settings_key 중복 검사(완료 재사용/진행 중 409) → ocr_jobs pending
  → 인메모리 워커(동시 1, DB 폴링) → 형식별 처리(pdf_text 직접/렌더링+OCR/이미지 OCR)
  → 페이지별 결과+신뢰도 저장 → completed/partial/failed
```

- 문서 텍스트는 신뢰할 수 없는 입력 — 명령·스크립트·URL 포함 시에도 실행/접속하지 않음. OCR 원문·경로는 로그 미출력.
- 외부 전송 없이 전부 로컬 처리. 악성코드 검사 미연결 상태 유지 명시.
- 서버 재시작 내구성 한계: processing은 interrupted 실패 복구 — 운영 작업 큐는 추후 과제.

### 4단계-3 AI 문서 분석 아키텍처(구현)

```
OCR completed/partial → analysis_key 재사용 검사 → ai_analyses pending
  → 인메모리 분석 워커(로컬 개발 동시 1) → pending→processing 원자적 선점
  → Provider(rules/mock, 외부 기본 차단) → sv1 스키마 검증
  → 원문 근거 검증(근거 없는 값 차단) → completed 또는 review/failed
```

- 입력은 `ocr_jobs.full_text`와 페이지 메타데이터다. OCR 원문을 `ai_analyses`에 중복 저장하지 않는다.
- `analysis_key = OCR 작업 + Provider + 모델/버전 + prompt_version + schema_version`이다. 설정 변경 시 새 분석을 만들고 동일 설정 완료 결과만 재사용한다.
- 상태: `pending/processing/completed/review/failed`. `review`는 처리 완료지만 날짜 오류·금액 불일치·인젝션 의심·근거 미검증·분류 불확실로 사용자 검토가 필요한 종료 상태다.
- Provider는 문서 텍스트만 받고 DB·파일·업무 API에 접근하지 않는다. rules/Mock은 `is_real_llm=False`를 강제한다.
- 외부 Provider는 `LLM_EXTERNAL_ENABLED=true` + API 키 + 예산 설정이 모두 있어야 생성 가능하며 현재는 구현/승인되지 않았다. 토큰·비용 제한은 요청 전후에 적용한다.
- 구조화 결과는 sv1 스키마로 검증한다. 누락 필드는 null, 스키마 외 필드는 저장하지 않는다. null이 아닌 값은 OCR 원문에서 검증 가능한 근거가 필요하고, 없으면 null로 차단하고 검토 필요로 표시한다.
- 파일 삭제 보호는 개인 문서/OCR 참조에 AI 분석 참조를 추가했다. 삭제와 분석 요청의 프로세스 내 경합은 파일 단위 잠금으로 직렬화한다. 다중 인스턴스/TiDB 경합은 미검증으로 유지한다.
- 인메모리 워커 한계: processing 상태는 서버 재시작 시 `ANALYSIS_INTERRUPTED` 실패로 복구하고 retry 가능하게 한다. 운영 다중 인스턴스 작업 큐는 추후 과제다.
- 4단계-4 준비: `doc_type`과 sv1 `extracted`는 `document_types.field_mapping` 입력으로 사용할 수 있는 형태로 보존한다. `target_registry` 연결 시에도 승인 전 실제 업무 테이블 쓰기는 금지한다.


## 문서 매핑 아키텍처(4단계-4 추가)

- **target_registry 코드 화이트리스트**(`app/services/mapping/registry.py`): 등록 가능 대상의 입력 스키마·권한·모듈을 서버 코드에 고정. AI·사용자 입력은 코드 선택만 가능하며 테이블·SQL·함수 경로 지정 불가
- **매핑 파이프라인**: 저장된 분석 결과(LLM 재호출 없음) → 방향 판단(발행/수신 근거) → 대상 선택 → 필드 매핑(registry 스키마만 해석) → 거래처/상품/계좌/카테고리 결정적 매칭 → Decimal 서버 금액 검증 → 의미 기반 중복 검사 → 후보 데이터 저장
- **상태 의미**: validated는 '기본 검증 통과'일 뿐 승인이 아니며, 4단계-5 승인 직전 재검증이 필수(매핑 후 거래처·상품 상태 변경 가능)


---

## 검토·승인·등록 아키텍처(4단계-5)

```
uploaded_files → ocr_jobs → ai_analyses → mapping_jobs → review_jobs → 실제 업무 레코드
                                                              ↑ 사용자 검토·수정·승인 게이트
```

- `app/services/review/service.py` — 검토 생명주기(생성/수정/재검증/승인/반려). 원본 분석·매핑 미수정
- `app/services/review/adapters.py` — 등록 어댑터 6종(서버 고정). defer_commit으로 도메인 서비스의
  내부 commit을 flush로 대체해 상태 전이+업무 등록+결과 연결+감사를 단일 원자 커밋으로 묶음
- 승인(approved)과 등록(registered) 분리 — validated는 승인이 아니며 approved도 등록이 아님
- 동시성: version 낙관적 잠금 + approved_hash + approved→registering 원자적 상태 전이(rowcount)
- 승인·등록 권한은 대상 업무 모듈 쓰기 권한과 연결(TARGET_MODULE 고정 매핑), 등록 시점 최신 재검증
- 기존 수동 ERP API는 defer_commit 미적용 — 기존 커밋 정책 유지


## 4단계-6 AI 문서 UI 아키텍처(2026-12-07)
- 프론트엔드는 OCR·LLM 비동기 상태를 polling하고, 매핑·검토 생성은 서버 상태를 조회해 안전하게 재개한다. 승인과 실제 등록은 분리되며 등록은 고정 멱등키와 서버 원자적 트랜잭션을 사용한다.


## 4단계-6E 실제 브라우저 검증에서 확인된 실행 경계(2026-12-07 심야)

- 매핑 실패는 곧바로 업무 등록 실패가 아니다. 등록 대상(target)이 확인되면 원본 OCR과 AI 근거를 유지한 채 검토 작업이 생성되고, 사용자가 edited_data만 수정해 서버 재검증을 다시 받을 수 있다.
- LLM이 문서 유형은 맞추더라도 날짜·품목·발주번호를 오인할 수 있다. 서버는 근거 없는 값과 무효 날짜를 차단하고 임의 보정하지 않으며, 최종 승인 전 revalidate가 다시 실행된다.
- 입고 등록 어댑터는 실제 `receive` 업무 서비스를 호출하므로 입고 이력, 재고, 발주 상태까지 변경된다. 이 대상은 draft/quote 생성 대상보다 영향 범위가 크므로 명시적 등록 확인과 영향 미리보기가 필수다.
- 프론트엔드 권한 제어와 서버 권한 제어가 모두 존재한다. viewer는 UI에서 쓰기 버튼이 비활성/숨김 처리되고, 서버도 쓰기 요청을 403으로 거부한다.
- 반응형은 CSS breakpoint 기준으로 동작한다. 다만 실제 모바일 기기·멀티 인스턴스 작업 큐·TiDB 검증은 이번 아키텍처 검증 범위에 포함하지 않았다.
## 5단계-1/2 AI 업무 비서 read-only 조회 아키텍처(2026-12-08)

```text
사용자 명시적 도구 선택/입력
  → /assistant/tools/execute
  → JWT + workspace membership + ai_assistant 모듈 검사
  → 서버 고정 read-only registry에서 tool_code 조회
  → 입력 스키마/금지 키/기간/건수 검증
  → 기존 ERP/B2C/문서 조회 쿼리(SELECT 전용)
  → envelope(집계 기준·기간·건수·제한 여부·출처) 생성
  → assistant_tool_runs 감사 이력 저장
```

- LLM은 이 조회 경로에서 DB에 접근하지 않으며 SQL이나 임의 함수를 생성하지 않는다.
- workspace_id는 사용자 입력이 아니라 서버 membership 컨텍스트에서 강제한다.
- 대화/메시지는 생성 사용자 소유로 저장하고 도구 실행은 conversation/message와 선택적으로 연결한다.
- `assistant_pending_actions`는 향후 승인 기반 쓰기를 위한 스키마만 존재하며 현재 실행 경로는 없다.
- 문서 분석의 실제 Provider 추론은 공통 LLM 동시성 slot 안에서 실행해 로컬 Ollama 자원을 보호한다.

## 5단계-3 자연어 의도 파악·도구 자동 선택·답변 생성 아키텍처(2026-12-08)

```text
사용자 자연어 질문 → POST /assistant/conversations/{id}/ask
  → user 메시지 + assistant 메시지(pending) 생성, 비동기 스레드 시작
  → processing: 최근 문맥 6건 + 허용 도구 목록으로 실제 Ollama 의도 분류
       (엄격 JSON 스키마, 허용 도구 외 제거, 1회 재시도, 실패 시 조회 없음)
  → 서버가 상대 날짜를 결정적으로 해석(dates.py) — LLM은 날짜를 계산하지 않음
  → querying: 선택된 도구를 execute_tool이 실행 시점에 재검증 후 최대 4개 순차 실행
  → answering: envelope 수치만 근거로 LLM 답변 생성
       → validate_answer_numbers로 서버 수치 대조 — 근거 없는 수치 시 템플릿 대체
  → completed/needs_clarification/failed/interrupted + meta_json(근거·출처·실제 추론 여부)
```

- 의도 분류·답변 생성 모두 공통 LLM 자원 slot 안에서 실행해 문서 분석과 자원을 공유한다.
- 권한 검증은 메시지 접수·도구 실행·결과 반환 각 시점에 적용된다.

## 5단계-4 업무 실행 제안·승인 아키텍처(2026-12-08)

```
write_request 의도 → extract.py LLM 구조화 추출(미기재 정보 생성 금지)
  → 서버 정제(스키마 외·금지 키 제거) → write_tools.py 허용 목록 9종 스키마 검증
  → write_validate.py 서버 검증(엔티티 해석·필수값·날짜) + Decimal 금액 계산 + 영향 미리보기
  → proposals.py 제안 저장(needs_info/validation_failed/pending_approval)
  → 사용자 수정(expected_version 낙관적 잠금·재검증·승인 무효화)
  → approve API(승인 시점 권한·모듈·만료·버전·최신 데이터 재검증, approval_hash 기록)
  → approved 상태 — 실제 업무 실행 없음(5단계-5 별도 경로)
```

- 규칙+LLM 하이브리드 도구 선택(rules.py): LLM 선택 유지 + 명확한 누락만 규칙 보완. llm_tools 원본 보존으로 분리 측정.
- 장기 대화 요약(summarize.py): 원본 메시지 보존, 버전 관리, 수치는 과거 확인 값 표기, 승인·지시 표현 배제, 실패 시 단기 문맥 폴백.
- 승인은 채팅 자연어가 아니라 인증된 API+명시적 확인 UI뿐이다.
- 실제 업무 데이터 변경 0건이 이 단계의 불변식이다.
