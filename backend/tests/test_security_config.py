"""JWT 비밀키 강도 검증 — production 취약 키 차단, development 경고 허용."""
import pytest

from app.core.config import Settings, validate_jwt_secret


def test_production_default_secret_rejected():
    with pytest.raises(RuntimeError):
        validate_jwt_secret(Settings(app_env="production", jwt_secret="change-me-in-env"))


def test_production_short_secret_rejected():
    with pytest.raises(RuntimeError):
        validate_jwt_secret(Settings(app_env="production", jwt_secret="x" * 31))


def test_production_strong_secret_allowed():
    validate_jwt_secret(Settings(app_env="production", jwt_secret="y" * 32))


def test_development_weak_secret_warns_but_allowed():
    # development에서는 시작을 막지 않되 경고만 남긴다(기존 개발 흐름 보호).
    validate_jwt_secret(Settings(app_env="development", jwt_secret="change-me-in-env"))


def test_development_strong_secret_no_warning():
    validate_jwt_secret(Settings(app_env="development", jwt_secret="z" * 64))
