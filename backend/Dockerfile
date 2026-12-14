# ai-erp-platform 백엔드 — Render Web Service용
# Python 3.12 slim: 무료 티어(512MB) 메모리 절감을 위해 slim 베이스 사용
FROM python:3.12-slim

# Tesseract OCR 엔진 + 한국어/영어 언어팩(시스템 패키지 — 라이선스 배포 안전)
# kor traineddata는 git 미포함(용량)이므로 이미지에 시스템 패키지로 포함한다
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       tesseract-ocr tesseract-ocr-kor tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 의존성 레이어 캐시 — requirements 변경 시에만 재설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드 + 마이그레이션 + 공개 CA 인증서
COPY . .

# OCR 언어팩 경로를 시스템 tessdata로 지정(기본 ./tessdata는 git 미포함이므로)
ENV TESSDATA_DIR=/usr/share/tesseract-ocr/5/tessdata \
    TESSERACT_CMD=tesseract \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Render는 PORT 환경변수를 주입한다 — 셸 형식으로 확장
# 마이그레이션은 런타임 최소권한 계정(DDL 없음)으로는 실행 불가 — 권한 분리 원칙에 따라
# 배포 후 Render Shell 등에서 root 계정으로 `alembic upgrade head`를 별도 실행한다
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
