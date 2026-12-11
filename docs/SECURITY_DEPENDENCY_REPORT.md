# 백엔드 의존성 취약점 해결 보고서(4단계-3B)

작성일: 2026-12-07

## 1. 배경

4단계-3A 완료 시점 pip-audit 검사에서 4개 패키지 138건의 취약점이 확인되었고,
당시에는 사용자 승인 전이라 업그레이드를 적용하지 않았다. 사용자가 프로젝트 가상환경 내
Pillow·pypdf·python-multipart·pip의 취약점 해결을 승인하여 이번 작업에서 해결했다.

## 2. 적용 내용(프로젝트 가상환경 backend/.venv만 — 시스템 전역 Python 변경 없음)

| 패키지 | 이전 | 변경 후 | 취약점(이전) | 용도 |
|---|---|---|---|---|
| Pillow | 11.3.0 | 13.0.0 | 59건 | 이미지 무결성 검증·OCR 전처리 |
| pypdf | 5.9.0 | 7.3.0 | 67건 | 테스트용 암호화 PDF 생성(실제 PDF 처리는 pypdfium2) |
| python-multipart | 0.0.21 | 0.0.34 | 6건 | FastAPI 파일 업로드 multipart 처리 |
| pip | 25.0.1 | 26.3 | 6건 | 개발 가상환경 설치 도구(런타임 아님) |

requirements.txt 핀 버전도 동일하게 갱신했다.

## 3. 검증 결과

- **pip-audit(업그레이드 후): `No known vulnerabilities found` — 138건 전부 해소**
  - 결과 원본: `backend/pip-audit-after.json`
- **backend pytest 전체: 208 passed / 9 skipped(TiDB) / 0 failed** — 업그레이드 전 기준선과 동일
- Pillow 13 스모크: 이미지 열기·EXIF 보정·grayscale 변환 정상
- pypdf 7 스모크: import 및 버전 확인 정상
- OCR 실제 Tesseract 통합 테스트(tests/test_ocr.py 17개)를 포함한 전체 회귀이므로 이미지 처리 경로도 검증됨

## 4. 잔여 사항

- 취약점 데이터베이스는 계속 갱신되므로 배포 전 pip-audit 재실행 필요
- 프론트엔드 npm audit은 기존 0건 유지(변경 없음)
- TiDB 실접속 테스트 9건 skip은 기존과 동일하게 유지

## 5. 4단계-7 최종 재검사(2026-12-08)

실행 환경: 집 컴퓨터 로컬 개발 환경, backend venv와 frontend `package-lock.json` 기준.

| 검사 | 결과 | 비고 |
|---|---|---|
| `pip check` | 오류 0건 | backend venv 의존성 충돌 없음 |
| `pip-audit` | 알려진 취약점 0건 | 공개 취약점 DB 기준 |
| `npm audit --omit=dev` | 운영 의존성 취약점 0건 | 프론트엔드 운영 번들 기준 |
| `npm audit` | 운영+개발 의존성 취약점 0건 | 개발 의존성 포함 최종 확인 |
| `oxlint` | 오류 0건 | 기존 React 경고만 존재, 신규 오류 없음 |

주의: 취약점 0건은 검사 시점의 공개 DB 기준이며, 운영 배포 전 재검사가 필요하다.
## 6. 5단계-1/2 AI 업무 비서 구현 후 재검사(2026-12-08)

실행 환경: 집 컴퓨터 로컬 개발 환경, backend venv와 frontend `package-lock.json` 기준.

| 검사 | 결과 | 비고 |
|---|---|---|
| `pip check` | 오류 0건 | backend venv 의존성 충돌 없음 |
| `pip-audit` | 알려진 취약점 0건 | 공개 취약점 DB 기준, 결과 원본 `backend/pip-audit-after.json` |
| `npm audit --omit=dev` | 운영 의존성 취약점 0건 | 프론트엔드 운영 번들 기준 |
| `npm audit` | 운영+개발 의존성 취약점 0건 | 개발 의존성 포함 최종 확인 |
| `oxlint` | 오류 0건 | 기존 React 경고만 존재, 신규 AI 비서 화면의 effect 경고는 제거 |

5단계-1/2는 새 런타임 외부 의존성을 추가하지 않았다. 취약점 0건은 검사 시점의 공개 DB 기준이며 운영 배포 전 재검사가 필요하다.
