# 5단계-4 재개 지시서 (다른 컴퓨터 이어하기용)

작성 시점: 2026-12-08 08:52 — 사용자 요청으로 일시 중지

## 재개 방법
이 파일을 읽고 "5단계-4 계속" 지시와 함께 아래 '남은 작업'부터 이어서 진행.

## 완료된 작업(재실행·중복 구현 금지)
- 4A~4C 전부 구현 완료: 하이브리드 도구 선택(rules.py), 장기 대화 요약(summarize.py), 쓰기 도구 registry(write_tools.py 9종), 검증·미리보기(write_validate.py), 자연어 추출(extract.py), 제안·승인 시스템(proposals.py+API 8종), 프론트엔드 ProposalCard+채팅 연동
- 마이그레이션 head: `e4f5a6b7c8d9` 적용 완료
- 테스트: backend 결정적 전체 회귀 **336 passed / 25 skipped / 2 deselected / 0 failed**(676초, 무부하). frontend vitest 104/104, tsc·build·oxlint(에러0)·pip check·pip-audit(0)·npm audit(0) 통과
- 정확도 최종: v1 하이브리드 exact **82.8%**(순수 LLM 69.5% 대비 +13.3pp), v2 **78.8%** — 벤치마크 보고서 반영 완료. 목표 90% 미달은 원인 분석·기록으로 마감(계산 기준 변경 없음)
- 실서버 API 검증 완료(LLM 비의존): 지출 제안 승인·중복 409·발주 총액 5,500,000원 서버 계산 일치·실제 데이터 변경 0건, 일정 수정→재검증→구버전 승인 409→정상 승인→승인 후 수정 시 무효화 확인
- 문서 대부분 반영 완료: BENCHMARK/TEST_REPORT/ROADMAP/ARCHITECTURE/API_SPEC/ERD/INTENT_GUIDE/TOOL_REGISTRY/SCREEN_DESIGN/산출물/진행일지

## 중단 직전 발견한 미해결 문제(최우선 확인)
브라우저 실서버 E2E에서 "이번 달 식비로 15,000원 썼어. 지출 등록해줘"가 extraction 단계에서 unsupported로 처리됨.
그러나 동일 질문을 standalone으로 실행하면 extraction이 정상(action_type=b2c_create_expense, amount=15000).
**가설**: 같은 대화의 이전 실패 응답("지원하지 않는 유형입니다")이 context_lines로 전달되어 LLM이 미지원 응답을 모방(문맥 오염). 중단 직전 브라우저에서 '새 대화' 버튼까지 클릭한 상태.
확인 절차:
1. 새 대화에서 동일 질문 전송 → 제안 카드 생성되면 가설 확정
2. 가설 확정 시 수정안: `_handle_write_request`의 extraction에 이전 어시스턴트의 실패/안내 응답을 제외하고 사용자 메시지만 context로 전달하거나, write flow에서는 context를 최소화하는 방안 검토(사용자 승인 필요)
3. 브라우저에서 제안 카드 → 명시적 승인 → "실제 업무는 아직 실행되지 않았습니다" 문구 확인까지 E2E 완료 필요

## 남은 작업(순서)
1. 위 브라우저 E2E 완료(새 대화 재시도 → 제안 생성 → 승인 → 미실행 문구 확인)
2. `pytest -m real_llm` 단독 재실행 — 이전 실행은 브라우저 검증과 동시 실행해 LLM_TIMEOUT 1건 발생(환경 요인). 부하 없이 재측정 필요
3. 최종 수치를 TEST_REPORT.md에 반영(real_llm 결과)
4. 진행일지·산출물에 브라우저 검증 결과 최종 기록
5. 사용자에게 최종 완료 보고(20줄 내외, 지시서 15번 형식)

## 환경 정보
- 프로젝트: ai-erp-platform (이 폴더). Git 미사용 — 폴더 통째로 복사해 이동
- 백엔드: `cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` (LLM_PROVIDER=ollama 기본)
- 프론트엔드: `cd frontend && npm run dev` (포트 5173)
- Ollama 필요(qwen3:4b) — 다른 컴퓨터에 없으면 결정적 검증만 가능
- 테스트 계정: e2e-prop@example.com / password123 (개인 워크스페이스 소유)
- 로그인 페이지는 `/`(/login 아님), AI 비서는 `/app/ai-assistant`
- DB: backend/dev.db (SQLite) — 폴더와 함께 복사됨. alembic head `e4f5a6b7c8d9`

## 주의사항
- 실제 LLM 평가와 결정적 회귀를 동시 실행하지 않을 것(CPU 경합으로 LLM_TIMEOUT 유발 — 이번에 실제 발생)
- 브라우저 자동화에서 React 입력은 native setter + input 이벤트 디스패치 필요(접근성 set_text 불안정)
- vite 빈 화면이 나오면 `/login`이 아니라 `/`로 접속(라우트 없음 경고였음)
