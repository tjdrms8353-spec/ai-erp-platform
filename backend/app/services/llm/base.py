"""LLM Provider 추상화 — 특정 AI 서비스 비종속.

- Mock/규칙 기반 결과는 실제 LLM 추론과 명확히 구분(provider 필드로 식별)
- 외부 Provider는 기본 비활성 — LLM_EXTERNAL_ENABLED=true + API 키 + 예산 설정 시에만
- LLM은 업무 실행 권한과 완전 분리(DB 접근·API 호출 불가 구조)
"""
import time
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.core.exceptions import AppError

PROMPT_VERSION = "pv2"  # 프롬프트 변경 시 재분석 키
SCHEMA_VERSION = "sv1"  # 결과 스키마 버전


@dataclass
class LLMResult:
    doc_type: str
    doc_type_candidates: list = field(default_factory=list)
    extracted: dict = field(default_factory=dict)  # 유형별 구조화 데이터
    evidence: dict = field(default_factory=dict)   # 필드별 원문 근거
    warnings: list = field(default_factory=list)
    needs_review: bool = False
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_krw: float | None = None
    cost_estimated: bool = False
    elapsed_ms: int = 0
    is_real_llm: bool = False  # Mock/규칙 기반은 False — 실제 AI 추론과 구분


class BaseLLMProvider:
    name = "base"
    model = ""
    model_version = ""

    def available(self) -> tuple[bool, str | None]:
        raise NotImplementedError

    def analyze(self, text: str, pages: list) -> LLMResult:
        raise NotImplementedError


def get_provider_by_name(provider: str) -> BaseLLMProvider:
    """이름으로 Provider 생성 — 저장된 작업은 요청 시점 Provider를 유지한다."""
    normalized = (provider or "rules").strip().lower()
    if normalized == "mock":
        from app.services.llm.mock import MockLLMProvider
        return MockLLMProvider()
    if normalized in ("rules", "rule_based"):
        from app.services.llm.rules import RuleBasedProvider
        return RuleBasedProvider()
    if normalized == "ollama":
        from app.services.llm.ollama import OllamaProvider
        return OllamaProvider()
    # 외부 Provider — 승인·예산·키 확인 전에는 생성조차 차단
    settings = get_settings()
    if not getattr(settings, "llm_external_enabled", False):
        raise AppError(detail="외부 LLM이 비활성화되어 있습니다(LLM_EXTERNAL_ENABLED)",
                       code="LLM_EXTERNAL_DISABLED", status_code=503)
    if not getattr(settings, "llm_api_key", ""):
        raise AppError(detail="외부 LLM API 키가 설정되지 않았습니다", code="LLM_API_KEY_MISSING", status_code=503)
    if normalized == "gemini":
        from app.services.llm.gemini import GeminiProvider
        return GeminiProvider()
    raise AppError(detail=f"지원하지 않는 Provider입니다: {normalized}", code="LLM_PROVIDER_UNKNOWN", status_code=503)


def get_provider() -> BaseLLMProvider:
    """환경변수 기반 Provider 선택 — 기본은 규칙 기반(외부 호출 없음).

    외부 Provider(gemini)가 설정되어도 AI_VERIFICATION_ENV가 아닌 환경에서는
    서버가 외부 호출을 강제 차단하고 rules로 처리한다(명시적 안전 정책 — 은폐가
    아니라 로그와 provider/status 사유로 드러낸다).
    """
    settings = get_settings()
    name = (getattr(settings, "llm_provider", "rules") or "rules").strip().lower()
    if name == "gemini" and not getattr(settings, "ai_verification_env", False):
        import logging
        logging.getLogger("app.llm").warning(
            "외부 AI 차단 — AI_VERIFICATION_ENV가 아닌 환경이므로 rules로 처리합니다(실제 데이터 외부 전송 방지)")
        name = "rules"
    return get_provider_by_name(name)


def check_budget(db=None) -> None:
    """비용 제한 — 예산 초과 시 외부 호출 차단. 실제 비용과 추정 비용은 DB에 구분 저장한다."""
    settings = get_settings()
    if not getattr(settings, "llm_external_enabled", False):
        return  # 로컬 rules/mock은 외부 비용이 발생하지 않는다.
    budget = getattr(settings, "llm_monthly_budget_krw", 0)
    if budget <= 0:
        raise AppError(detail="외부 LLM 예산이 0원으로 설정되어 있어 호출이 차단되었습니다",
                       code="LLM_BUDGET_EXCEEDED", status_code=403)
    if db is not None:
        from datetime import datetime, timezone
        from sqlalchemy import func, select
        from app.db.models.analysis import AiAnalysis
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        spent = db.scalar(select(func.coalesce(func.sum(AiAnalysis.cost_krw), 0)).where(
            AiAnalysis.created_at >= month_start,
            AiAnalysis.cost_krw.is_not(None),
        )) or 0
        if float(spent) >= budget:
            raise AppError(detail="외부 LLM 월 예산을 초과하여 호출이 차단되었습니다",
                           code="LLM_BUDGET_EXCEEDED", status_code=403)
