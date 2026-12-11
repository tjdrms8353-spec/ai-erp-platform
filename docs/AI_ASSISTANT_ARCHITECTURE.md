# AI 업무 비서 아키텍처

작성일: 2026-12-08
상태: 5단계-5 실제 업무 실행 구현 기준(2026-12-09 갱신)

## 1. 구성 요소

| 구성 | 파일 | 역할 |
|---|---|---|
| 도구 레지스트리 | `app/services/assistant/tools.py` | 서버 고정 read-only 조회 도구 20종, 권한·모듈·스키마 검증, 감사 이력 |
| 대화 서비스 | `app/services/assistant/conversations.py` | 대화/메시지 CRUD, 소유권·워크스페이스 격리 |
| LLM 호출 | `app/services/assistant/assistant_llm.py` | AI 비서 전용 Ollama 호출(프롬프트 버전 apv1, 문서 분석 pv2/sv1과 분리) |
| 의도 분류 | `app/services/assistant/intent.py` | 자연어→구조화 의도(엄격 스키마, 재시도, 허용 도구 외 제거) |
| 날짜 해석 | `app/services/assistant/dates.py` | 한국어 상대 날짜의 결정적 서버 변환 |
| 업무 대상 식별 | `app/services/assistant/entities.py` | 거래처·상품·계좌·카테고리 후보 매칭 |
| 답변 생성·검증 | `app/services/assistant/answer.py` | envelope 근거 답변, 수치 대조, 템플릿 폴백 |
| 파이프라인 | `app/services/assistant/chat.py` | 비동기 상태 전이 오케스트레이션 |
| 공통 자원 | `app/services/llm/resources.py` | 문서 분석과 공유하는 동시 추론 slot |
| API | `app/api/v1/assistant.py` | 대화/메시지/도구/ask/retry/제안 엔드포인트 |
| 규칙 보완(5단계-4) | `app/services/assistant/rules.py` | 업무 용어 사전·부정 표현·지시어 참조·문맥 조정 — LLM 도구 선택 보완(하이브리드) |
| 쓰기 registry(5단계-4) | `app/services/assistant/write_tools.py` | 업무 실행 제안 허용 목록 9종 — 조회 registry와 완전 분리, 실행 핸들러 없음 |
| 제안 검증(5단계-4) | `app/services/assistant/write_validate.py` | 제안 서버 검증·엔티티 해석·Decimal 금액 계산·영향 미리보기 |
| 추출(5단계-4) | `app/services/assistant/extract.py` | 자연어 업무 요청→구조화 필드 추출(LLM, 미기재 정보 생성 금지) |
| 제안·승인(5단계-4) | `app/services/assistant/proposals.py` | 상태 전이·낙관적 잠금·멱등성·승인 시점 재검증·승인 무효화·감사 로그 |
| 장기 요약(5단계-4) | `app/services/assistant/summarize.py` | 장기 대화 요약 — 원본 보존·버전 관리·과거 수치 재사용 금지·승인 표현 배제 |
| 실행 서비스(5단계-5) | `app/services/assistant/execution.py` | 승인 제안의 명시적 실행 — 서버 고정 어댑터 9종, 최신 상태 재검증, 원자적 상태 전이, 결과 연결, 실패 기록/재시도/중단 복구 |

## 2. 신뢰 경계

- LLM 출력은 모든 단계에서 비신뢰 입력이다. 의도 JSON은 Pydantic extra=forbid로 검증하고, 도구 입력은 서버 스키마로 재검증한다.
- LLM이 생성한 ID·날짜·수치·URL은 사용하지 않는다. 날짜는 서버가 해석하고, 수치는 조회 도구가 계산하고, 링크는 서버가 제공한다.
- 실제 LLM 추론만 `is_real_llm=True`로 기록한다. Mock/rules 결과는 실제 추론으로 표시하지 않는다.
- 클라이언트는 message role을 지정할 수 없다(서버가 user 강제).

## 3. 데이터 모델

- `assistant_conversations`: 소유 user_id + workspace_id 격리, context_summary+meta로 장기 요약 버전 관리
- `assistant_messages`: role/status/content + `meta_json`(의도·도구 실행 근거·실제 추론 여부·출처)
- `assistant_tool_runs`: 도구 실행 감사(입력/결과 envelope/기간/건수)
- `assistant_pending_actions`: 업무 실행 제안 — 원본 추출/수정/검증/미리보기/버전/승인 해시/실행 상태 보존
- `assistant_action_executions`: 실제 실행 이력 — 실행 멱등키, 승인 버전·해시, 결과 레코드, 실패 원인, 재시도 횟수. 제안당 1건이며 성공은 제안 상태 전이와 같은 트랜잭션

## 4. 상태 전이

```
pending → processing(의도 분석) → querying(도구 조회) → answering(답변 생성) → completed
              ↘ needs_clarification(확인 질문)   ↘ failed(오류)   interrupted(서버 재시작)
```

- sweep_interrupted가 서버 시작 시 활성 상태 잔여 메시지를 interrupted로 정리한다.
- failed/interrupted는 retry API로 동일 질문 재처리 가능하다.

## 5. 자원·제한

- 로컬 전용 Ollama qwen3:4b, think:false, 외부 Provider 비활성, 예산 0원
- 문서 분석과 동일한 공통 동시 추론 slot — 비서 요청이 문서 분석을 중단시키지 않는다
- 요청당 도구 최대 4회, 의도 재시도 1회, 문맥 최근 12메시지/8,000자, 전체 처리 상한 600초

## 7. 5단계-4 업무 실행 제안 파이프라인

```
자연어 요청 → 의도 분류(write_request) → LLM 구조화 추출 → 서버 정제(금지 키·스키마 외 제거)
  → 스키마 검증(형식·범위) → 서버 검증(엔티티 해석·필수값·날짜) → 금액 서버 계산
  → 영향 미리보기 생성 → 제안 저장(needs_info/validation_failed/pending_approval)
  → 사용자 수정(낙관적 잠금·재검증·승인 무효화) → 명시적 승인(승인 시점 재검증)
  → approved(미실행 — 실제 업무 데이터 변경 없음)
```

## 8. 5단계-5 실제 업무 실행 파이프라인

```
approved 제안 + 명시적 실행 확인 + Idempotency-Key
  → 권한(owner/admin/member)·모듈·만료·버전·approval_hash 재검증
  → 원자적 상태 전이(approved/execution_failed → executing, version+hash 조건 포함)
  → 실행 직전 최신 업무 상태 재검증(계좌/거래처/상품/분류 활성·관계 일치)
  → 서버 고정 어댑터 실행(매입 draft·매출 quote만, 고위험 작업 제외)
  → 결과 레코드 연결 + assistant_action_executions 완료 + 감사 로그
  → 단일 DB commit으로 executed 확정
```

- 실행 데이터는 클라이언트 요청 본문이 아니라 서버에 저장된 승인 payload만 사용한다.
- 성공 전 예외가 발생하면 업무 데이터와 잔액 변경은 롤백하고, 실패 이력은 별도 트랜잭션으로 남긴다. 같은 멱등키로 재시도하면 retry_count만 증가한다.
- 응답 유실 시에는 새 실행을 만들지 않고 실행 결과 조회 또는 같은 멱등키 재시도로 기존 결과를 복구한다.
- 서버 시작 시 커밋된 채 executing으로 남은 비정상 실행은 EXECUTION_INTERRUPTED로 실패 복구한다.

신뢰 경계 추가 사항:
- LLM 추출 필드는 후보일 뿐이다 — 최종 데이터는 서버 스키마·검증을 통과한 값만 사용한다.
- 금액·수량 계산은 LLM이 하지 않는다 — 서버가 Decimal로 계산한다(부가세 10%, 기존 매출·매입 정책과 동일).
- 승인은 채팅 발화가 아니라 인증된 API+명시적 확인 UI뿐이다. approval_hash가 승인 시점 데이터와 연결된다.
- 장기 대화 요약은 과거 수치를 현재 값으로 재사용하지 않으며, 승인·지시 표현을 요약에 포함하지 않는다.
