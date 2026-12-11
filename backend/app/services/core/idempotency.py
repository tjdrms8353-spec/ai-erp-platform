"""멱등키 처리 — 수금/출고/재고 조정 등 부수 효과가 있는 요청의 중복 실행 방지.

규칙:
- 동일 (workspace_id, key) + 동일 payload → 이전 처리 결과 재반환(중복 실행 안 함)
- 동일 key + 다른 payload → 409 IDEMPOTENCY_CONFLICT
- 미제공 키(None)는 검사하지 않고 통과
"""
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.models.core import IdempotencyRecord


def _hash(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


def check_idempotency(db: Session, workspace_id: int, key: str | None,
                      payload: dict, ref_type: str) -> IdempotencyRecord | None:
    """이미 처리된 요청이면 레코드 반환. 키 충돌/내용 불일치 시 예외."""
    if not key:
        return None
    rec = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.workspace_id == workspace_id,
            IdempotencyRecord.key == key,
        )
    )
    if rec is None:
        return None
    if rec.payload_hash != _hash(payload) or rec.ref_type != ref_type:
        raise AppError(
            detail="동일 멱등키에 다른 요청 내용입니다",
            code="IDEMPOTENCY_CONFLICT",
            status_code=409,
        )
    return rec


def record_idempotency(db: Session, workspace_id: int, key: str | None,
                       payload: dict, ref_type: str, ref_id: int) -> None:
    """처리 완료된 요청의 멱등키를 기록한다(동일 트랜잭션 내 호출)."""
    if not key:
        return
    db.add(
        IdempotencyRecord(
            workspace_id=workspace_id,
            key=key,
            payload_hash=_hash(payload),
            ref_type=ref_type,
            ref_id=ref_id,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        # 동시 요청이 먼저 같은 키를 기록 — 트랜잭션 정합을 위해 명시적 실패
        db.rollback()
        raise AppError(
            detail="동일 멱등키 요청이 이미 처리 중이거나 완료되었습니다",
            code="IDEMPOTENCY_CONFLICT",
            status_code=409,
        )
