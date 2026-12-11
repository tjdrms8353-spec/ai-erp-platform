# AI 업무 비서 UI 가이드

> 5단계-6 기준 실제 구현 상태. 과거 계획서가 아니라 현재 동작을 기술한다.

## 화면 구성

- `frontend/src/pages/AiAssistantPage.tsx` — 대화 목록 + 채팅 + 입력창
- `frontend/src/components/ProposalCard.tsx` — 업무 제안·승인·실행 카드
- `frontend/src/components/ToolResultView.tsx` + `charts.tsx` — 조회 결과 시각화(의존성 없는 SVG)

## 대화 관리

- 새 대화 생성, 최근 대화 목록, 제목 변경(수정 버튼), 보관/복원, 보관 포함 토글
- 대화 제목 검색 입력 — 결과 없음 안내 표시
- 모바일(xl 미만): 대화 목록 기본 접힘, "대화 목록" 버튼으로 토글
- 메시지 복사 버튼(클립보드), 최신 메시지 이동 버튼
- 스마트 스크롤 — 사용자가 하단에서 80px 이상 올라가 있으면 새 메시지에 강제 스크롤하지 않음
- 처리 중에만 3초 폴링(메시지·tool-runs 모두), 완료 시 자동 종료

## 메시지 입력(MessageComposer)

- textarea 자동 높이(최대 8줄), Enter 전송/Shift+Enter 줄바꿈
- 한국어 IME 조합 중 Enter 차단, 중복 제출 방지, 실패 시 입력 보존, 글자 수 표시

## 추천 질문(SuggestedQuestions)

- COMPANY/SOLE_PROPRIETOR 6종, PERSONAL 6종 — viewer 쓰기 추천 제외
- 클릭 시 입력창에만 반영(자동 전송 없음)

## 조회 결과 시각화(ToolResultView)

- 서버 envelope(result_json)만 사용 — LLM 임의 수치 표시 금지
- 지표 카드(금액·건수), by_customer 막대 차트, monthly_trend 라인 차트, 상태별 집계, 데이터 표
- 조회 기간·집계 기준 안내, 출처 링크(기존 업무 화면), 결과 없음/건수 제한 안내
- 원본 JSON은 접이식 개발용 상세 보기로 분리
- 대화별 필터: `GET /assistant/tool-runs?conversation_id=`

## 업무 제안·실행 카드(ProposalCard)

- 최신 카드만 수정·승인·실행 — 이전 카드는 stale 읽기 전용 이력
- 후보 선택 칩 — 서버 confirmations의 candidates만 표시, 첫 번째 임의 선택 없음, 선택 시 해당 필드만 반영·서버 재검증
- 다중 품목 표(상품·수량·단가), 서버 계산 금액, 업무 영향 미리보기
- 승인 ≠ 실행 — 승인 후 별도 실행 확인 모달, 실행 결과·업무 화면 캐시 갱신
- 낙관적 버전 충돌 처리, 네트워크 유실 시 기존 실행 결과 재조회

## 접근성

- 메시지 목록 aria-live="polite", 차트는 표·수치 텍스트 병행
- 모달 Escape 닫기·포커스 복원(ConfirmDialog), 실행 버튼 자동 포커스 없음

## 성능

- 라우트 단위 코드 분할 — index 330kB + 페이지별 지연 청크(5단계-6 이전: 단일 582kB)
