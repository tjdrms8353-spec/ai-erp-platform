# 로컬 LLM(Ollama) 설정 가이드(4단계-3C)

작성일: 2026-12-07

## 1. 개요

외부 API·유료 서비스 없이 로컬에서 실제 LLM 추론을 수행하기 위해 Ollama + qwen3:4b를 사용한다.
문서 데이터는 localhost(127.0.0.1:11434)를 벗어나지 않으며 비용은 0원이다(전기료 제외).

## 2. 설치 상태(이 PC)

| 항목 | 값 |
|---|---|
| Ollama | v0.40.21 — `%LOCALAPPDATA%\Programs\Ollama`(사용자 영역, 관리자 권한 불필요) |
| 설치 파일 출처 | https://ollama.com/download/OllamaSetup.exe (공식, 2,027,628,024 bytes) |
| 모델 | qwen3:4b(Apache-2.0, 상용 사용 가능) — `ollama pull qwen3:4b`로 다운로드 |
| 서버 | `ollama serve` — http://127.0.0.1:11434 |

## 3. 환경변수(backend/.env)

```
LLM_PROVIDER=ollama        # rules/mock/ollama — 기본 rules(외부 의존 없음)
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:4b
LLM_TIMEOUT_SECONDS=300  # 저메모리 CPU 실측 기준(콜드 로딩+생성). 빠른 PC에서는 60~120으로 축소 가능
LLM_MAX_INPUT_TOKENS=8000
LLM_MAX_OUTPUT_TOKENS=2000
```

- LLM_PROVIDER가 rules이면 Ollama 없이도 백엔드 전체가 정상 동작한다.
- ollama 선택 시 서버 미실행이면 분석 요청이 `LLM_SERVER_UNAVAILABLE`(503)으로 명확히 실패한다.
- 모델 미설치 시 `LLM_MODEL_MISSING`(503).

## 4. 다른 PC에서 재개

1. Ollama 설치(사용자 승인 필요 — 시스템 프로그램 설치)
2. `ollama pull qwen3:4b`(약 2.6GB 다운로드)
3. `.env`의 LLM_PROVIDER/OLLAMA_MODEL 확인
4. 검증: `curl http://127.0.0.1:11434/api/version` 후 분석 API 실행

## 5. 모델 선정 근거(LLM_PROVIDER_REVIEW.md 연계)

- qwen3:4b: 한국어 성능 우수, Apache-2.0, 약 2.6GB — 이 PC RAM 제약(여유 약 4GB)에서 실행 가능한 최대급
- 추론 모드(think)는 구조화 추출에 불필요하여 API 요청의 `think:false`로 비활성화 — 지연·메모리 절감. **주의: qwen3는 프롬프트의 `/no_think` 지시만으로는 추론 모드가 꺼지지 않고**(content 비고 thinking 필드에만 출력, 24초+ 소요) 반드시 API 파라미터 `think:false`가 필요함을 실측으로 확인
- JSON 모드(`format=json`) + temperature 0으로 결정적 구조화 출력 유도

## 6. 비용 및 보안

- 비용: 0원(로컬 추론). cost_krw=0은 추정이 아닌 실제 0원으로 기록
- 외부 전송 없음 — 모델 다운로드 트래픽만 외부 통신
- 프롬프트 인젝션 방어: 시스템 지시와 문서 데이터 분리, 문서 내 지시 무시 지시, 출력은 sv1 스키마 검증 통과 필수
- LLM은 DB 접근·업무 API 호출 권한이 없는 읽기 전용 분석 구조 유지

## 7. 오류 코드

| 코드 | 원인·해결 |
|---|---|
| LLM_SERVER_UNAVAILABLE | `ollama serve` 실행 여부 확인 |
| LLM_MODEL_MISSING | `ollama pull qwen3:4b` 실행 |
| LLM_TIMEOUT | 문서 축소 또는 LLM_TIMEOUT_SECONDS 조정 |
| LLM_INVALID_JSON | 모델 출력이 JSON 아님 — 재시도, 반복 시 rules 폴백 검토 |

## 8. 테스트 격리(중요)

- `LLM_PROVIDER=ollama`는 개발 서버용 설정이다. pytest는 `tests/conftest.py`에서 `LLM_PROVIDER=rules`를 강제해 항상 결정적으로 동작한다.
- 실제 LLM 검증은 `tests/test_llm_ollama.py`(Ollama 미설치 환경에서는 자동 skip)와 `e2e_43c_ollama.py`가 담당한다.
