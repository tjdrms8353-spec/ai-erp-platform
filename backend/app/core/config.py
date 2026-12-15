"""환경설정 관리 (pydantic-settings).

실제 값은 .env 또는 환경변수로 주입한다. .env.example만 커밋한다.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ai-erp-platform-backend"
    app_env: str = "development"
    debug: bool = True

    host: str = "0.0.0.0"
    port: int = 8000

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # DB 연결 — 다음 두 방식 중 하나를 선택한다.
    # 1) sqlite (개발 기본): database_url 그대로 사용
    # 2) mysql/tidb: db_host 등을 설정하면 database_url 대신 mysql+pymysql URL을 생성
    database_url: str = "sqlite:///./dev.db"

    # TiDB/MySQL 접속 정보 (실제 값은 .env에만 작성, 커밋 금지)
    db_host: str = ""
    db_port: int = 4000
    db_name: str = ""
    db_user: str = ""
    db_password: str = ""
    # TLS: TiDB Cloud는 TLS 필수. CA 인증서 경로를 지정한다.
    db_ssl_ca: str = ""
    db_ssl_verify: bool = True
    # 연결 타임아웃(초) — TiDB 유휴 커넥션 제한(30분) 대비 pool_recycle과 함께 사용
    db_connect_timeout: int = 10

    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    # 초대 링크 유효 기간(일)
    invite_expire_days: int = 7

    upload_max_mb: int = 20  # 파일당 최대 용량(MB) — 환경변수 조정 가능
    storage_backend: str = "local"
    # OCR(4단계-2) — 절대경로 하드코딩 금지, PC별 환경변수로 설정
    ocr_enabled: bool = True
    tesseract_cmd: str = "tesseract"  # PATH 미등록 시 설치 경로로 지정(예: C:/Program Files/Tesseract-OCR/tesseract.exe)
    tessdata_dir: str = "./tessdata"  # 프로젝트 관리 언어팩 디렉터리 — 시스템 전역 tessdata 미변경
    ocr_languages: str = "kor+eng"
    ocr_page_timeout_seconds: int = 30
    ocr_max_pages: int = 30
    ocr_max_image_pixels: int = 40_000_000  # 렌더링 픽셀 상한(300dpi A4 ~8.5M/페이지 여유)
    ocr_max_concurrent_jobs: int = 1
    ocr_job_timeout_seconds: int = 600  # 문서 전체 처리 상한
    ocr_max_text_chars: int = 200_000  # 추출 텍스트 최대 저장 크기
    ocr_render_dpi: int = 300
    storage_local_path: str = "./storage"
    # S3 호환 객체 저장소(Cloudflare R2 등) — storage_backend=s3 일 때만 사용
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "auto"
    # 저장소 무료 제공량 보호 — 총 용량·월간 요청 자체 제한(Cloudflare 실제 청구량과는 별개의 근사치)
    storage_total_cap_gb: float = 8.0
    storage_write_ops_monthly_limit: int = 500000
    storage_read_ops_monthly_limit: int = 5000000

    # LLM 문서 분석(4단계-3) — 기본은 로컬 규칙 기반. 외부 Provider는 별도 승인 전 비활성
    llm_provider: str = "rules"
    llm_api_key: str = ""
    llm_external_enabled: bool = False
    llm_monthly_budget_krw: int = 0  # 현재 예산 0원 — 외부 호출은 항상 차단
    llm_max_input_tokens: int = 8000  # 대략적 입력 상한(외부 API 과금·메모리 방어)
    llm_max_output_tokens: int = 2000
    llm_timeout_seconds: int = 60
    # AI 비서 답변 생성은 의도 분류보다 출력이 길어 저사양 로컬 추론에서 더 오래 걸린다
    llm_assistant_timeout_seconds: int = 300
    llm_max_concurrent_jobs: int = 1
    # Ollama 로컬 LLM(4단계-3C) — 외부 전송 없음, 비용 0원
    # Gemini 외부 LLM — 무료 티어 전용. 기본 모델은 무료 할당량이 가장 큰 flash-lite
    gemini_model: str = "gemini-3.1-flash-lite"  # GA lite — 2.5 계열 신규 키 폐기
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_max_input_chars: int = 12000  # 입력 최소화 — 업무 데이터 외부 전송 범위 축소
    # 외부 AI는 격리된 가상 데이터 검증 환경에서만 허용 — 비정형 민감정보(이름·금액)를
    # 완전히 보호할 수 없으므로, 이 플래그가 없는 환경(운영 포함)에서는 외부 AI 호출을
    # 서버가 강제 차단하고 rules로 처리한다. UI 경고·사용자 승인으로 우회할 수 없다.
    ai_verification_env: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"  # 로컬 개발 인메모리 워커 동시 실행 수
    ocr_engine: str = "tesseract"

    # 외부 ERP 연동 — 원문 토큰은 .env/환경변수에만 두고 DB에는 해시 저장
    erp_integration_token: str = ""
    erp_integration_allowed_company_ids: str = ""
    erp_integration_rate_limit_per_minute: int = 60


    @property
    def db_kind(self) -> str:
        """sqlite | mysql — 응답/로그에 사용 가능한 안전한 DB 종류 표기."""
        return "mysql" if self.db_host else "sqlite"

    @property
    def effective_database_url(self) -> str:
        """실제 사용할 DB URL.

        - db_host가 설정되면 mysql+pymysql URL 생성(특수문자 이스케이프 포함)
        - 아니면 database_url(sqlite 등) 그대로 사용
        """
        if not self.db_host:
            return self.database_url
        from urllib.parse import quote_plus

        user = quote_plus(self.db_user)
        pwd = quote_plus(self.db_password)
        return f"mysql+pymysql://{user}:{pwd}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def cors_origin_list(self) -> list[str]:
        # 후행 슬래시 제거 — 브라우저 Origin 헤더에는 슬래시가 없으므로
        # "https://example.com/" 형태로 등록된 값도 정상 매칭되도록 정규화한다.
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


def validate_jwt_secret(settings: Settings) -> None:
    """JWT 비밀키 강도 검증 — production은 취약 키 시작 차단, development는 경고만."""
    import logging
    weak = settings.jwt_secret in ("", "change-me-in-env") or len(settings.jwt_secret) < 32
    if not weak:
        return
    if settings.app_env.lower() == "production":
        raise RuntimeError(
            "production 환경에서는 32바이트 이상의 임의 JWT_SECRET을 .env/환경변수로 설정해야 합니다."
        )
    logging.getLogger(__name__).warning(
        "JWT_SECRET이 기본값이거나 32바이트 미만입니다. development라도 .env에 강력한 키를 설정하세요."
    )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    validate_jwt_secret(settings)
    return settings
