# 4단계 최종 완료 보고서 — AI 문서 자동화

> 작성일: 2026-12-08 / 기준 환경: 집 컴퓨터 로컬 개발 환경, RTX 4060, Ollama qwen3:4b, Tesseract portable 5.4.0

## 1. 최종 판단

4단계 AI 문서 자동화는 **로컬 개발 환경 기준 완료**로 판단한다. 파일 업로드→OCR→실제 로컬 LLM 분석→매핑→사용자 검토·수정→승인→멱등 등록→업무 데이터 반영 흐름이 실제 API와 브라우저에서 확인됐고, 승인 없는 자동 업무 변경은 허용되지 않는다.

다만 아래 미검증/제한 사항은 완료로 과장하지 않는다.

- 실제 모바일 기기 검증 없음(headless/브라우저 에뮬레이션만 수행)
- TiDB 실접속 테스트 9건은 로컬 TiDB가 없어 skip 유지
- 운영 배포, HTTPS 도메인, 백업/복구 스케줄, Redis/Celery 기반 운영형 비동기 큐, 다중 인스턴스 동시성은 미검증
- qwen3:4b의 사업자번호 추출 정확도는 여전히 낮아 보조 정규식/후보 교정 개선이 필요

## 2. 구현/보완 내용

### 2.1 공통 Modal 접근성

`frontend/src/components/ui.tsx`의 공통 Modal과 ConfirmDialog를 보완했다.

- `role="dialog"`, `aria-modal="true"`, 제목/설명 연결 속성 추가
- 초기 포커스를 파괴적/등록 버튼이 아닌 안전한 요소에 배치
- Tab/Shift+Tab focus trap 구현
- Escape 닫기와 닫힘 후 원래 포커스 복원
- 중첩 모달 처리와 작은 화면 스크롤 보완
- 확인 대화상자에서 등록/삭제 등 위험 버튼이 mutation pending 중 비활성화되도록 연결

### 2.2 반응형/데스크톱 UX

`frontend/src/components/AppLayout.tsx`를 보완했다.

- 데스크톱(`md` 이상)에서 햄버거 버튼이 실제로 숨겨지도록 `md:hidden` 적용
- `aria-expanded`, `aria-controls`, sidebar `aria-label` 추가
- 모바일에서 사이드바 오프캔버스 동작 유지
- 테이블은 화면 밖으로 밀어내지 않고 컨테이너 내부 가로 스크롤 사용

Headless Chromium 5개 viewport에서 확인했다.

| viewport | 결과 |
|---|---|
| 1920×1080 | 사이드바 정상 표시, 햄버거 숨김, 가로 스크롤 없음 |
| 1366×768 | 사이드바 정상 표시, 햄버거 숨김, 가로 스크롤 없음 |
| 768×1024 | md 이상 레이아웃, 햄버거 숨김 |
| 390×844 계열 | 모바일 사이드바 오프캔버스, 햄버거 표시, 테이블 내부 가로 스크롤 |
| 360×800 계열 | 모바일 동작 동일 확인 |

스크린샷은 `%TEMP%\aierp_responsive_shots`에 저장했다. 실제 모바일 기기 검증은 하지 않았다.

### 2.3 프롬프트/품질 개선

`backend/app/services/llm/ollama.py`의 SYSTEM_PROMPT를 보완해 품목 원문 근거와 사업자번호 형식 보존을 명시했다. `PROMPT_VERSION`은 `pv1`에서 `pv2`로 갱신해 이전 프롬프트 결과를 잘못 재사용하지 않도록 했다.

## 3. 실제 업무 등록 검증

### 3.1 SOLE_PROPRIETOR API·DB 검증

`backend/e2e_47_sole_proprietor.py`를 실제 backend/개발 DB/로컬 Ollama에 대해 실행했다.

- 결과: **27/27 PASS**
- SOLE_PROPRIETOR 워크스페이스 생성 및 mapping target 정상
- B2B 경비/매입/매출 대상 제공, B2C 개인 거래/문서함 대상 자동 차단
- 영수증 파일 업로드→OCR→AI 분석 완료
- 사용자 수정 후 승인, 승인과 등록 분리 확인
- 실제 `b2b_expense` 등록 완료, `/expenses` API와 dev.db row 반영 확인
- 동일 idempotency-key 재시도는 중복 생성 없이 기존 결과 재사용
- 다른 idempotency-key 충돌은 차단
- viewer 초대/수락 후 조회는 가능, 승인·등록·쓰기는 차단

### 3.2 SOLE_PROPRIETOR 실제 브라우저 검증

headless Chromium으로 `/app/ai-documents`에 로그인해 확인했다.

- 사업 메뉴(거래처/상품/매출/경비) 표시
- 개인 메뉴(계좌/수입·지출/소비 분석/개인 문서함) 미표시
- 검토·승인 탭 정상 표시
- 생성된 검토 건 상세에서 **기업 경비**, **등록 완료**, **실제 업무 등록이 완료되었습니다**, **원본 증빙**, **등록된 업무 화면으로 이동** 확인
- 스크린샷: `%TEMP%\aierp_sole_browser_shots\sole_ai_review.png`

### 3.3 기존 6종 업무 등록 증거

이전 4단계-6E에서 실제 브라우저/서버 기준으로 다음을 검증했다.

- 기업 경비
- 매입 발주 초안
- 매출 견적 초안
- 매입 입고 후보 40개/60개 및 재고 100 정합성
- 초과 입고 차단
- B2C 카드 지출 및 계좌 잔액 반영
- B2C 개인 문서함 등록

4단계-7은 이 증거를 폐기하지 않고 SOLE_PROPRIETOR와 최종 회귀를 추가로 검증했다.

## 4. 정합성/중복/복구/권한 회귀

### 4.1 자동화 테스트 근거

backend 결정적 회귀는 pv2 반영 후 **283 passed / 9 skipped / 2 deselected / 0 failed**였다. 대표 테스트는 다음을 포함한다.

- `test_register_idempotent_no_double_charge` — 동일 멱등 등록 재시도 시 중복 비용/잔액 변화 없음
- `test_registration_atomicity_rollback` — 업무 생성 후 감사 실패 시 전체 롤백
- `test_receipt_audit_failure_full_rollback` — 입고 기록·재고·상태 전부 롤백
- `test_receipt_register_failed_retry_recovers` — 등록 실패 후 복구 재시도
- `test_api_viewer_cannot_approve`, `test_api_cross_workspace_404` — 권한/워크스페이스 격리
- `test_txn_idempotency`, `test_receive_idempotency`, `test_payment_idempotency` — 도메인 멱등성
- `test_cross_workspace_analysis_blocked`, `test_cross_workspace_ocr_blocked` — 파일/분석/OCR 격리
- `test_prompt_injection_detected_as_data_only`, `test_injection_document_not_executed` — 프롬프트 인젝션 방어

### 4.2 프론트엔드 중복 제출 방지

ReviewCenter의 등록/승인 ConfirmDialog는 mutation pending 중 비활성화된다. 등록 성공 시 대상별 React Query cache를 무효화한다.

- 경비: expenses, expense-summary
- 매입: purchases, inventory, products
- 매출: sales, receivables
- 개인 거래: personal-transactions, personal-accounts, personal-analytics
- 개인 문서함: personal-documents
- 워크스페이스 홈 키

## 5. OCR·파일·프롬프트 인젝션 보안

- 업로드 파일은 유형/크기/MIME/해시/경로 검증 대상이며 기존 테스트가 통과했다.
- 같은 워크스페이스 중복 파일은 재사용하고, 다른 워크스페이스 파일은 독립 저장·비노출 원칙을 유지한다.
- 문서 내 프롬프트 인젝션 문구는 데이터로만 취급되며 실제 승인/등록/임의 SQL 실행으로 이어지지 않는다.
- LLM 출력은 JSON 스키마 검증과 원문 evidence 검증을 통과해야 저장된다.
- 원문 근거 없는 필드나 형식이 잘못된 값은 null/검토 필요로 차단한다.

## 6. 실제 LLM 확대 평가

40건(정상 27, 예외 13) 가상 OCR 텍스트를 실제 qwen3:4b로 평가했다. 상세는 `docs/LLM_BENCHMARK_REPORT.md` 참조.

| 지표 | 결과 |
|---|---:|
| 문서 유형 정확도 | 100.0% |
| 공급자명 | 100.0% |
| 고객명 | 97.5% |
| 사업자번호 | 47.5%(검증 후), 45.0%(원시) |
| 날짜 | 97.5% |
| 문서번호 | 92.5% |
| 공급가/부가세 | 100.0% |
| 합계금액 | 97.5% |
| 품목 수량/금액/품목명 | 97.1% |
| schema 준수 | 100.0% |
| evidence 검증 | 99.7% |
| 평균/최대 추론 시간 | 6.7336초 / 8.858초 |
| 평균 출력 속도 | 72.26 tokens/sec |
| LLM 호출 오류 | 0건 |

사업자번호는 원문에 올바른 값이 있어도 모델이 `102-2:22-30002`처럼 하이픈/콜론을 혼합하는 실패를 반복했다. 서버는 이를 null로 차단해 오염은 막지만, 추출 품질 자체는 5단계 이후 개선 과제다.

## 7. 전체 자동화 테스트/빌드/보안

| 항목 | 최종 결과 |
|---|---|
| backend 결정적 회귀 | **283 passed / 9 skipped / 2 deselected / 0 failed** |
| real_llm smoke | **2 passed / 2 deselected** |
| frontend vitest | **11 files / 93 tests PASS** |
| frontend production build | PASS |
| pip check | 오류 0건 |
| pip-audit | 알려진 취약점 0건 |
| npm audit 운영+개발 | 취약점 0건 |
| oxlint | 오류 0건, 기존 React 경고만 존재 |

backend 테스트의 9 skipped는 로컬 TiDB 인스턴스가 없는 환경의 `test_tidb_live.py`다. 2 deselected는 기본 회귀에서 분리된 `real_llm` 테스트이며 별도 실행으로 통과했다.

## 8. 운영 서버 상태

최종 검증 후 backend는 `127.0.0.1:8000`, frontend는 `http://localhost:5173`에서 ollama 모드로 실행 상태를 유지한다. Provider 상태는 다음과 같아야 한다.

- provider: `ollama`
- model: `qwen3:4b`
- external API: 비활성
- 실제 비용: 0원
- prompt_version: `pv2`
- schema_version: `sv1`

## 9. 미해결/미검증 사항

1. qwen3:4b 사업자번호 추출 정확도가 낮음(검증 후 47.5%).
2. 실제 모바일 기기에서의 터치/성능/시각 검증 없음.
3. TiDB 실접속 테스트 9건 skip.
4. 운영 HTTPS, 도메인, 백업/복구, 모니터링, 다중 인스턴스 환경 미검증.
5. 문서 분석은 로컬 동기/개발형 처리 흐름 중심이며 운영형 Redis/Celery 큐는 미구성.
6. React 경고와 500kB 번들 크기 경고는 기능 실패가 아니지만 추후 개선 여지가 있음.

## 10. 5단계 준비

5단계 AI 업무 비서는 임의로 시작하지 않는다. 사전 설계 원칙과 재사용 자산은 `docs/STAGE5_AI_ASSISTANT_PREPARATION.md`에 정리했다. 5단계 시작 시 사용자 승인 후 착수한다.
