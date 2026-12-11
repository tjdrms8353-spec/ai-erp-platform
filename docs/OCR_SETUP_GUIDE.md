# OCR 설정 가이드(4단계-2)

## 1. Tesseract 확인 및 설치 경로

이 프로젝트는 **시스템에 설치된 Tesseract를 재사용**하며 시스템 전역 설정(PATH, tessdata)을 변경하지 않는다.

- 현재 개발 PC: `C:\Program Files\Tesseract-OCR\tesseract.exe` (v5.4.0)
- 설치 확인: `"C:\Program Files\Tesseract-OCR\tesseract.exe" --version`
- 미설치 PC: 백엔드 전체는 정상 동작하고 OCR API만 `OCR_ENGINE_NOT_INSTALLED`(503) 반환

## 2. 언어팩(프로젝트 관리 — 시스템 tessdata 미변경)

`backend/tessdata/` 디렉터리에서 관리한다.

| 파일 | 출처 | 비고 |
|---|---|---|
| kor.traineddata | github.com/tesseract-ocr/tessdata (표준, fast 아님) | sha256 `9520bfe9e3cfc38d4a808e036b0287c88a1d37fb80b9a0a23928ddccdd20595b`, 15.3MB |
| eng.traineddata | 동일(표준) | 23.5MB |
| osd.traineddata | 시스템 tessdata 복사 | 방향 감지 |
| configs/, tessconfigs/ | 시스템 tessdata 복사 | TSV 출력 모드에 필수 — 없으면 신뢰도 수집 불가 |

주의: `tessdata_fast` 한국어는 인식 품질이 낮아(금액 쉼표 오인식) **표준 tessdata를 채택**했다.

## 3. 환경변수(backend/.env)

```
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe   # PC별 설치 경로
TESSDATA_DIR=./tessdata
OCR_LANGUAGES=kor+eng
OCR_ENABLED=true
OCR_PAGE_TIMEOUT_SECONDS=30
OCR_MAX_PAGES=30
OCR_RENDER_DPI=300
OCR_MAX_IMAGE_PIXELS=40000000
OCR_MAX_CONCURRENT_JOBS=1
OCR_JOB_TIMEOUT_SECONDS=600
OCR_MAX_TEXT_CHARS=200000
```

절대 경로는 소스코드가 아닌 .env에만 둔다. 다른 PC에서 재개 시 `TESSERACT_CMD`만 해당 PC 경로로 수정하면 된다.

## 4. 다른 PC에서 작업 재개

1. Tesseract 5.x 설치(UB Mannheim 빌드 권장) 또는 기존 설치 경로 확인
2. `backend/tessdata/`의 kor/eng/osd traineddata + configs 확인(리포지토리에 포함되지 않은 경우 위 출처에서 재다운로드 후 해시 대조)
3. `.env`의 `TESSERACT_CMD` 수정
4. 검증: `pytest tests/test_ocr.py -v` — 엔진 미준비 시 자동 skip, 준비되면 실제 OCR 실행

## 5. 도입 라이브러리 및 라이선스

| 라이브러리 | 버전 | 라이선스 | 용도·도입 사유 |
|---|---|---|---|
| pytesseract | 0.3.13 | Apache-2.0 | Tesseract 연동(참고용 — 실제 실행은 subprocess 직접 제어) |
| pypdfium2 | 4.30.1 | Apache-2.0/BSD | PDF 텍스트 추출·페이지 렌더링 — **PyMuPDF(AGPL/상용 듀얼)는 향후 상용 서비스 라이선스 충돌 위험으로 채택하지 않음** |
| reportlab | 4.4.3 | BSD | 테스트용 PDF 문서 생성 |
| pypdf | 5.9.0 | BSD | 테스트용 암호화 PDF 생성 |

라이선스 검토: PyMuPDF는 AGPL-3.0(또는 상용 라이선스 구매 필요)으로, SaaS 형태 상용 서비스 시 소스 공개 의무 또는 비용 발생 가능 — permissive 계열 pypdfium2(PDFium, Chromium 프로젝트) 선택이 안전하다고 판단.

## 6. 실행 확인

- `POST /api/v1/ocr/files/{file_id}` → 202 → `GET /ocr/jobs/{id}` 폴링
- 상태: pending/processing/completed/partial/failed

## 7. 오류 코드 및 해결

| 코드 | 원인·해결 |
|---|---|
| OCR_ENGINE_NOT_INSTALLED | Tesseract 경로 확인(.env) |
| OCR_LANG_MISSING | tessdata에 언어팩 부재 — kor.traineddata 확인 |
| OCR_PAGE_LIMIT | 30페이지 초과 — 문서 분할 또는 OCR_MAX_PAGES 조정 |
| PDF_ENCRYPTED | 암호 해제 후 재업로드 |
| OCR_TIMEOUT | 페이지당 30초 초과 — 해상도/품질 확인 |
| OCR_INTERRUPTED | 서버 재시작으로 중단 — retry API로 재시도 |
| OCR_ALREADY_RUNNING | 동일 파일 진행 중 — 완료 후 재요청 |

## 8. 운영 서버 준비 사항(향후)

- 인메모리 워커는 서버 재시작 시 processing 작업이 interrupted 처리되는 내구성 한계 — 운영 환경은 작업 큐(RQ/Celery 등) 검토
- Linux 컨테이너: tesseract-ocr + 언어팩 패키지 설치 필요(Dockerfile)
- 동시 작업 수·CPU 제한은 컨테이너 리소스와 함께 조정

## 9. 회전 보정(OSD, 4단계-3 추가)

- `osd.traineddata`는 프로젝트 `backend/tessdata/`에 포함되어 있어야 한다(시스템 tessdata 미변경).
- 이미지/스캔 페이지 OCR에서 EXIF 보정을 먼저 유지하고, 텍스트가 없거나 신뢰도가 60 미만이면 Tesseract OSD(`--psm 0`)를 1회 시도한다.
- OSD가 명확한 회전을 제시하면 메모리상 이미지만 회전해 재OCR한다. 원본 파일은 절대 변경하지 않는다.
- OSD 실패 시 90/180/270도 후보만 제한 비교한다. 빈 문서가 모든 후보에서 무텍스트면 회전 불확실로 처리하지 않고 기존 `no_text`를 유지한다.
- 보정 전후 신뢰도와 후보 결과는 페이지 JSON의 `rotation_applied`, `rotation_method`, `rotation_confidence`, `original_confidence`, `rotation_candidates`에 기록한다.
- 전처리 버전은 `pp2`다. 회전 보정이 없던 `pp1` 결과는 재사용하지 않고 새 OCR 작업을 생성한다.
- 실측(`tests/fixtures/ocr/rotation_quality_check.json`): 신규 90/180/270도 fixture는 보정 전 CER 약 1.0에서 보정 후 0.0238로 개선, 사업자번호와 6,500 금액 복구. 처리 시간은 약 1.65~3.0배 증가. 날짜 `2026-12-15`가 `20226-12-15`로 오인식되는 기존 문제는 남아 있어 AI 분석에서 null+검토 필요로 처리한다.
