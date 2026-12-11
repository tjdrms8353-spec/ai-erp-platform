"""감사 로그 기록 헬퍼.

요구사항: 모든 생성/수정/삭제/승인 행위에 감사 로그(행위자·시각·대상·변경 요약).
"""
from sqlalchemy.orm import Session

from app.db.models.core import AuditLog


def write_audit(
    db: Session,
    action: str,
    *,
    workspace_id: int | None = None,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | str | None = None,
    summary: dict | None = None,
) -> AuditLog:
    """감사 로그 1건 기록. 호출부에서 커밋한다."""
    entry = AuditLog(
        workspace_id=workspace_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        summary=summary,
    )
    db.add(entry)
    return entry
