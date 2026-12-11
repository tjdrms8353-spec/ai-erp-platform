# LLM Provider 비교 검토서 (4단계-3)

- 확인 날짜: 2026-12-03
- 확인자: Devin
- 적용 원칙: 현재 LLM 예산 0원, 외부 Provider 기본 비활성화 유지
- 검증 범위: 공식 문서 조회만 수행. 실제 외부 API 호출, API 키 사용, 로컬 모델 다운로드, 유료 사용은 수행하지 않음
- 중요: 아래 정확성 평가는 공식 기능·라이선스·배포 적합성 검토이며 실제 LLM 추론 정확도 측정 결과가 아님

## 1. 현재 개발 PC 제약

읽기 전용 점검 결과:

- Ollama: 설치되어 있지 않음(`ollama not found`)
- RAM: 16GB, 여유 약 4GB
- GPU: NVIDIA GeForce GTX 960, VRAM 약 2GB
- 판단: 7B 이상 모델은 현재 여유 메모리 기준 부담이 크고, GPU 가산도 거의 없다. 4B급도 CPU/시스템 RAM 위주로 느리게 실행될 가능성이 높다. 실제 도입 전 다른 앱 종료·RAM 여유 확보 또는 메모리 증설이 필요하다.

## 2. 비교 요약

| Provider/모델 | 한국어 문서 분석 | 구조화 JSON | 금액·날짜·수량 추출 | 무료 범위/비용 | 개인정보·기밀정보 | 상용 적용 | PC/Render 적합성 | 라이선스 |
|---|---|---|---|---|---|---|---|---|
| Gemini API | 강함 expected. 다국어 지원, 문서 추출용 구조화 출력 공식 지원 | JSON Schema 구조화 출력 지원 | 고성능 expected but 미측정 | 무료 토큰 일부 모델. 단, 모델별 RPM/TPM/RPD 제한 | 무료 서비스는 입력/출력이 제품 개선에 사용되고 사람 검토 가능. 기밀 문서 부적합. 유료는 학습 미사용 | 가능. 유료 계정 필요 권장 | Render와 호환 쉬움(HTTP API). 서버 메모리 부담 없음 | 서비스 약관 |
| OpenAI API | 강함 expected. 한국어 범용 성능 높음 expected but 미측정 | Structured Outputs로 JSON Schema 강제 지원 | 고성능 expected but 미측정 | 무료 없음 assumed. 모델별 1M 토큰 과금 | API 데이터는 기본 학습 미사용. 다만 abuse monitoring log 최대 30일, ZDR은 별도 승인 | 가능 | Render와 호환 쉬움. 비용·키 관리 필요 | 서비스 약관 |
| Ollama + Qwen3 4B | 한국어 포함 100+ 언어/방언 지원. 4B라 대형 클라우드보다 낮을 가능성 | Ollama JSON/JSON Schema 형식 지원. 모델 준수도는 검증 필요 | 규칙 기반보다 유연 expected but 미측정 | 모델 실행 무료(전기·하드웨어 비용만). qwen3:4b 다운로드 약 2.5GB | 로컬 실행 시 프롬프트/문서가 Ollama로 전송되지 않음. 기밀문서에 가장 유리 | Apache 2.0 — 상용 사용 가능 | 현재 PC에서는 느릴 수 있음. Render 8GB 이상이면 가능하지만 비용 증가 | Apache 2.0 |
| Ollama + Gemma 4 계열 | 다국어 expected. 한국어 특화는 직접 검증 필요 | Ollama structured output 사용 가능. 모델 준수도 검증 필요 | 미측정 | 로컬 무료. e2b 약 7.2GB/권장 8GB VRAM 문서 기준 | 로컬 실행 시 데이터 로컬 유지 | responsible commercial use 허용이나 Gemma 별도 약관 준수 필요 | 현재 GTX 960 2GB에는 부적합. CPU는 느림. Render 대형 인스턴스 필요 | Gemma Terms of Use |
| 기타 로컬 모델(Qwen3 1.7B/8B, Llama 계열) | 모델별 편차 큼. Qwen3 계열이 다국어·JSON 안정성 측면에서 유력 | Ollama schema 사용 가능 | 미측정 | 로컬 무료 | 로컬 유지 가능 | 모델별 라이선스 확인 필수 | 1.7B는 현재 PC 시험용, 8B는 RAM 여유 필요 | 모델별 상이 |

## 3. Provider별 상세

### 3.1 Gemini API

공식 확인 사항:

- 구조화 출력: JSON Schema를 준수하는 응답 생성을 지원하며 데이터 추출·분류 용도로 명시됨
- 무료 tier: 일부 모델 제한, 무료 입력/출력 토큰 제공. 사용량은 RPM/TPM/RPD 기준으로 제한되고 프로젝트 단위로 적용
- 무료 서비스 데이터 정책: 입력한 콘텐츠와 생성 응답이 Google 제품/서비스/ML 기술 개선에 사용될 수 있고, 사람 검토자가 읽고 주석을 달 수 있음. Google은 민감·기밀·개인정보를 무료 서비스에 제출하지 말라고 명시
- 유료 서비스 데이터 정책: 프롬프트/응답을 제품 개선에 사용하지 않음. 다만 정책 위반 탐지·보안 목적의 제한적 로그는 존재
- 비용: 모델별 입력/출력 1M 토큰 과금. 고급 모델은 무료 tier 미제공. Batch는 일부 모델에서 50% 비용 절감

평가:

- 장점: 한국어와 장문 문서 처리 성능이 높을 가능성, 구조화 출력 성숙, Render에서 별도 모델 서버 없이 사용 가능
- 단점: 기밀문서는 무료 tier 사용 불가. 유료 전환 시 예산 0원 정책과 충돌. API 키·비용 상한·월 예산 집계가 필요
- 적합성: 비공개 문서를 다루는 이 프로젝트에서는 **무료 Gemini는 부적합**. 유료는 정확도 검증용 후보이나 사용자 별도 승인 필요

출처:

- https://aistudio.google.com/docs/pricing
- https://aistudio.google.com/docs/terms
- https://ai.google.dev/gemini-api/docs/rate-limits
- https://aistudio.google.com/docs/structured-output

### 3.2 OpenAI API

공식 확인 사항:

- Structured Outputs: 응답이 제공된 JSON Schema를 따르도록 강제하는 기능 제공. JSON mode보다 Structured Outputs 권장
- 데이터 정책: 2023-03-01 기준 API로 전송된 데이터는 명시적 opt-in 없이 모델 학습/개선에 사용되지 않음
- 보관: abuse monitoring log에 프롬프트/응답이 포함될 수 있고 기본 최대 30일 보관. Zero Data Retention/Modified Abuse Monitoring은 별도 승인 및 조건 필요
- 비용: 모델별 입력/출력 토큰 과금. 무료 사용 범위는 공식 가격표에서 확인되지 않음

평가:

- 장점: Structured Outputs가 강력하고 운영 안정성이 높음. 학습 미사용 정책이 명확
- 단점: 무료가 아니며 기본 abuse log 30일 보관은 기밀문서 검토 시 부담. ZDR은 별도 승인 절차 필요
- 적합성: 유료 클라우드 후보 2순위. 기밀등급 문서를 보내려면 ZDR/계약 검토 필요

출처:

- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/guides/your-data
- https://developers.openai.com/api/docs/guides/structured-outputs
- https://openai.com/index/introducing-structured-outputs-in-the-api/

### 3.3 Ollama 기반 로컬 LLM

공식 확인 사항:

- 로컬 모델은 API 키 없이 실행 가능
- Ollama structured outputs는 `format`에 `json` 또는 JSON Schema를 전달해 구조화 출력을 유도/강제할 수 있음
- Ollama 개인정보 정책: 로컬 실행 시 프롬프트, 응답, 모델 상호작용 데이터를 수집/저장/전송하지 않고 사용자 기기에 유지한다고 명시
- GPU 지원은 모델/드라이버/VRAM에 따라 달라지며, VRAM 부족 시 시스템 RAM을 사용할 수 있지만 느려질 수 있음

평가:

- 장점: 영수증·계약서 등 기밀문서를 외부로 보내지 않음. API 비용 0원. 다중 PC에서 동일 모델 버전을 내려받아 재현 가능
- 단점: 초기 모델 다운로드 용량, RAM/VRAM 요구, CPU만 있으면 느림. Render에서 실행하려면 고메모리 유료 인스턴스 또는 별도 모델 서버 필요
- 적합성: 현재 프로젝트의 개인정보 보호 원칙에 가장 적합. 다만 현재 PC 사양에서는 소형 모델부터 측정 필요

출처:

- https://docs.ollama.com/quickstart
- https://docs.ollama.com/capabilities/structured-outputs
- https://docs.ollama.com/gpu
- https://ollama.com/privacy

### 3.4 로컬 후보 모델: Qwen3 4B

공식 확인 사항:

- qwen3:4b Ollama 크기 약 2.5GB, Q4_K_M
- Apache License 2.0
- Qwen3는 100+ 언어/방언 지원 및 multilingual instruction following을 명시
- Qwen3 4B가 Qwen2.5-72B-Instruct에 견줄 수 있다는 제작사 주장이 있으나, 이는 공식 마케팅/벤치마크이며 이 프로젝트 문서 정확도로 간주할 수 없음

평가:

- 장점: Apache 2.0으로 상용 적용이 명확하고 크기가 작아 로컬 검증 후보로 적합. 한국어 포함 다국어 지원
- 단점: 2.5GB 모델 + 실행 컨텍스트 메모리가 필요해 현재 여유 RAM 약 4GB에서는 느리거나 불안정할 수 있음. GTX 960 2GB 가속은 사실상 제한적
- 추천 용도: 첫 실제 로컬 LLM 정확도 측정 후보. 설치·다운로드는 사용자 승인 후 수행

출처:

- https://ollama.com/library/qwen3:4b
- https://github.com/QwenLM/Qwen3
- https://qwen.ai/home

### 3.5 로컬 대안: Gemma 4 계열

공식 확인 사항:

- Gemma 모델은 responsible commercial use를 허용하는 별도 Gemma Terms of Use 적용
- Ollama 실행 가능하며 gemma4:e2b는 다운로드 약 7.2GB, 공식 문서는 8GB VRAM 또는 통합 메모리 권장
- 작은 모델도 현재 GTX 960 2GB와 여유 RAM 4GB 환경에는 부담이 큼

평가: 기술적으로는 유력하나 현재 PC에서는 Qwen3 4B보다 도입 부담이 크다. 라이선스가 Apache 2.0이 아닌 별도 약관이므로 상용 적용 전 조항 검토가 필요하다.

출처:

- https://gemma.ai/models/gemma-4/
- https://gemma.ai/resources/terms/
- https://gemma.ai/deployment/ollama/

## 4. 배포 환경 적합성

### 현재 PC/다중 PC 개발

1. 기본값: 외부 호출 없는 `rules` 유지
2. 실제 LLM 검증 후보: Ollama + qwen3:4b
3. 사전 조건: Ollama 설치, 약 2.5GB 다운로드, RAM 여유 6GB 이상 확보 권장
4. 다중 PC 재현성: 모델 태그와 digest를 `LLM_MODEL`, `LLM_MODEL_VERSION`에 기록하고 동일 fixture로 정확도 측정 필요

### Render 배포

Render 공식 가격/계산 문서 기준:

- 무료/저가 인스턴스는 512MB~2GB RAM 수준으로 로컬 LLM 실행에 부족
- qwen3:4b급은 최소 4GB, 안정적으로는 8GB RAM 이상 필요 예상
- Render의 2CPU/8GB 이상 인스턴스는 백엔드 API 자체보다 비용이 크게 증가
- Render 기본 파일시스템은 임시이며 모델 파일 보존에는 persistent disk가 필요하고 별도 비용 발생

따라서 초기 Render 배포에서는 로컬 LLM보다 외부 API가 운영상 단순하다. 다만 기밀정보 정책상 외부 API가 부적합하면 Render 단일 인스턴스 내 로컬 LLM 대신 별도 사내 LLM 서버 또는 GPU 호스팅을 검토해야 한다.

출처:

- https://render.com/pricing
- https://render.com/docs/compute-plans
- https://render.com/docs/disks

## 5. 추천

### 최종 추천(단계적)

1. **현재 상태 유지**: `rules` 기본, `mock` 테스트 전용, 외부 Provider 비활성화, 예산 0원
2. **첫 실제 LLM 검증 후보: Ollama + qwen3:4b**
   - 기밀문서 외부 전송 없음
   - Apache 2.0으로 상용 적용 가능
   - 2.5GB로 로컬 후보 중 비교적 가벼움
   - Ollama JSON Schema와 결합 가능
3. **정확도가 부족하면**: qwen3:8b 또는 더 큰 Qwen 모델을 추가 비교하되 RAM/VRAM 확인 후 진행
4. **로컬 품질이 계속 부족하고 데이터 비공개 등급이 허용되면**: 유료 Gemini 또는 OpenAI를 비교 검증. 무료 Gemini는 기밀문서에 사용하지 않음
5. **Render 초기 배포**: 로컬 LLM 기본 탑재는 비추천. 외부 Provider 비활성 상태로 배포하고, 추후 정책 확정 후 API형 또는 별도 LLM 서버 연결

### 추천하지 않는 선택

- 무료 Gemini에 실제 영수증·계약서·사업자번호·개인정보 입력: 공식 약관상 제품 개선/사람 검토 가능성이 있음
- 현재 PC에 무작정 7B/12B 이상 모델 설치: 여유 RAM과 VRAM이 부족해 실사용 속도 검증이 어려움
- Render 저가형에 로컬 모델 동봉: 메모리·스토리지·배포 시간·비용 문제가 큼

## 6. 실제 도입 전 필수 측정 항목

실제 LLM 연결 승인 후 별도 golden set으로 측정해야 한다. 이 문서는 아래 항목을 측정했다고 주장하지 않는다.

- 문서 유형 9종 분류 정확도
- 금액/날짜/수량/사업자번호 추출 정확도
- 원문 근거 포함 여부 및 환각률
- JSON Schema 준수율
- 프롬프트 인젝션 저항성
- 문서당 처리 시간과 메모리 사용량
- OCR 오류가 있는 문서에서의 복원력
- 동일 입력 재현성
- 한국어/한영 혼합/저품질 OCR 문서 성능

## 7. 4단계-3 구현과의 연결

현재 구현은 Provider 교체가 가능하도록 분리되어 있다.

- `LLM_PROVIDER=rules` 기본: 외부 호출 없음
- `LLM_EXTERNAL_ENABLED=false` 기본: 외부 Provider 생성 자체 차단
- `LLM_MONTHLY_BUDGET_KRW=0`: 외부 호출 차단
- `LLM_MAX_INPUT_TOKENS`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS`: 비용·자원 제한
- 분석 결과의 `provider`, `model`, `model_version`, `prompt_version`, `schema_version`, `is_real_llm`을 저장하므로 rules/Mock/실제 LLM 결과를 구분 가능

실제 Ollama Provider 연결은 사용자가 Ollama 설치와 모델 다운로드를 승인한 후 별도 작업으로 진행해야 한다.
