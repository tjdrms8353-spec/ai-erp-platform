"""비밀번호 해싱 및 JWT 토큰 생성/검증.

- 비밀번호: bcrypt (72바이트 제한 적용)
- JWT: HS256, claims = sub(user id), type(access|refresh), tv(token_version)
- token_version은 users.token_version과 비교하여 로그아웃/비밀번호 변경 시
  기존 토큰을 무효화한다.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.exceptions import AppError


def hash_password(password: str) -> str:
    """bcrypt 해시 생성. bcrypt는 72바이트까지만 처리한다."""
    pw = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("utf-8"))
    except ValueError:
        return False


def _create_token(subject: int | str, token_type: str, expires_delta: timedelta, token_version: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(subject),
        "type": token_type,
        "tv": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: int, token_version: int) -> str:
    settings = get_settings()
    return _create_token(
        user_id, "access", timedelta(minutes=settings.access_token_expire_minutes), token_version
    )


def create_refresh_token(user_id: int, token_version: int) -> str:
    settings = get_settings()
    return _create_token(
        user_id, "refresh", timedelta(days=settings.refresh_token_expire_days), token_version
    )


def decode_token(token: str, expected_type: str = "access") -> dict:
    """JWT 검증. 유효하면 claims 반환, 아니면 AppError(401)."""
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise AppError(detail="토큰이 만료되었습니다", code="TOKEN_EXPIRED", status_code=401)
    except jwt.InvalidTokenError:
        raise AppError(detail="유효하지 않은 토큰입니다", code="TOKEN_INVALID", status_code=401)
    if claims.get("type") != expected_type:
        raise AppError(detail="토큰 종류가 올바르지 않습니다", code="TOKEN_TYPE_INVALID", status_code=401)
    return claims
