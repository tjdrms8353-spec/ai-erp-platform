"""업무 실행 제안(pending action) 생성·검토·수정·승인·반려·취소 서비스.

안전 원칙:
- 이 모듈은 어떤 업무 테이블도 변경하지 않는다 — 제안 레코드만 관리한다.
- 승인은 명시적 API 호출로만 가능하다. 채팅 자연어("응", "진행해")는 승인이 아니다.
- 승인 시점에 버전·해시·만료·권한·모듈·최신 데이터를 다시 검증한다.
- 승인 이후 수정하면 승인은 자동 무효화된다.
- 멱등키: 같은 키+같은 데이터는 기존 제안 반환(안전한 재시도), 다른 데이터면 충돌.
"""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.models.assistant import AssistantPendingAction
from app.db.models.core.audit_log import AuditLog
from app.services.assistant.write_tools import FORBIDDEN_KEYS, WRITE_TOOLS
from app.services.assistant.write_validate import validate_proposal

# 제안 만료 — 승인 전 24시간, 승인 후에도 실행 전 만료 정책은 5단계-5에서 사용
PROPOSAL_TTL_HOURS = 24

# 업무별 필요 역할 — 조회 registry와 달리 쓰기 제안은 viewer 불가(기존 RBAC 쓰기 정책과 동일)
WRITE_ROLES = {"owner", "admin", "member"}

# 상태 전이 규칙 — 정의되지 않은 전이는 거부
EDITABLE_STATUSES = {"review_ready", "needs_info", "validation_failed", "pending_approval"}
TERMINAL_STATUSES = {"rejected", "cancelled", "expired", "executed"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _err(code: str, detail: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def check_forbidden_keys(data: dict) -> None:
    """제안 데이터에 금지 키(SQL/테이블/함수/URL/workspace_id 등)가 있으면 차단."""
    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if str(k).lower() in FORBIDDEN_KEYS:
                    raise _err("PROPOSAL_INPUT_FORBIDDEN", f"허용되지 않는 입력 키입니다: {k}")
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(data)


def approval_hash_of(action_type: str, normalized: dict, version: int) -> str:
    """승인 대상 데이터의 결정적 해시 — 승인 이후 변경 감지용."""
    canonical = json.dumps({"action_type": action_type, "data": normalized, "version": version},
                           sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _audit(db: Session, workspace_id: int, user_id: int, action: str, entity_id, summary: dict) -> None:
    db.add(AuditLog(workspace_id=workspace_id, user_id=user_id, action=action,
                    entity_type="assistant_pending_action", entity_id=str(entity_id),
                    summary={**summary, "business_data_changed": False}))


def create_proposal(db: Session, workspace_id: int, requester_id: int, role: str, ws_modules: list[str],
                    action_type: str, extracted: dict, conversation_id: int | None = None,
                    message_id: int | None = None, idempotency_key: str | None = None) -> AssistantPendingAction:
    """자연어 요청 기반 업무 실행 제안 생성 — 실제 업무 데이터는 변경하지 않는다."""
    spec = WRITE_TOOLS.get(action_type)
    if not spec:
        raise _err("UNKNOWN_ACTION_TYPE", "지원하지 않는 업무 제안입니다.", 404)
    if role not in WRITE_ROLES:
        raise _err("PROPOSAL_FORBIDDEN", "업무 실행 제안을 생성할 권한이 없습니다.", 403)
    if spec.module not in (ws_modules or []) and spec.module != "ai_assistant":
        raise _err("MODULE_DISABLED", "해당 업무 모듈이 비활성화되어 있습니다.", 403)
    check_forbidden_keys(extracted)

    # 스키마 검증
    try:
        validated = spec.schema.model_validate(extracted)
    except Exception as exc:
        raise _err("VALIDATION_ERROR", f"제안 데이터 형식이 올바르지 않습니다: {str(exc)[:200]}")
    payload = validated.model_dump(mode="json")

    # 멱등키 — 미지정 시 안전한 랜덤 생성
    key = idempotency_key or secrets.token_hex(16)
    existing = db.scalars(select(AssistantPendingAction).where(
        AssistantPendingAction.workspace_id == workspace_id,
        AssistantPendingAction.idempotency_key == key,
    )).first()
    if existing:
        # 같은 키 — 데이터 동일하면 재시도로 간주해 기존 반환, 다르면 충돌
        if existing.action_type == action_type and existing.ai_extracted_json == payload:
            return existing
        raise _err("IDEMPOTENCY_CONFLICT", "동일한 요청 키에 다른 데이터가 사용되었습니다.", 409)

    # 서버 검증 — 엔티티 해석 포함
    result = validate_proposal(db, workspace_id, action_type, payload)
    status_map = {"ok": "review_ready", "needs_info": "needs_info", "invalid": "validation_failed"}
    status = status_map[result["status"]]
    if status == "review_ready":
        status = "pending_approval"  # 검토·승인 가능 상태

    action = AssistantPendingAction(
        workspace_id=workspace_id, conversation_id=conversation_id, message_id=message_id,
        requester_id=requester_id, action_type=action_type, payload_json=result["normalized"],
        status=status, idempotency_key=key,
        ai_extracted_json=payload, validation_json={
            "status": result["status"], "errors": result["errors"], "confirmations": result["confirmations"],
        },
        preview_json=result["preview"], risk_level=spec.risk_level,
        version=1, expires_at=_utcnow() + timedelta(hours=PROPOSAL_TTL_HOURS),
    )
    db.add(action)
    db.flush()
    _audit(db, workspace_id, requester_id, "assistant_proposal_created", action.id,
           {"action_type": action_type, "status": status, "risk_level": spec.risk_level})
    return action


def get_proposal(db: Session, workspace_id: int, action_id: int) -> AssistantPendingAction:
    action = db.get(AssistantPendingAction, action_id)
    if not action or action.workspace_id != workspace_id:
        raise _err("PROPOSAL_NOT_FOUND", "업무 실행 제안을 찾을 수 없습니다.", 404)
    return action


def _check_access(action: AssistantPendingAction, user_id: int, role: str, ws_modules: list[str]) -> None:
    """제안 접근·수정·승인 공통 권한 검사 — 실행 시점마다 호출해야 한다."""
    if role not in WRITE_ROLES:
        raise _err("PROPOSAL_FORBIDDEN", "해당 업무 제안을 처리할 권한이 없습니다.", 403)
    if action.requester_id != user_id and role not in ("owner", "admin"):
        raise _err("PROPOSAL_FORBIDDEN", "다른 사용자의 업무 제안은 처리할 수 없습니다.", 403)
    spec = WRITE_TOOLS.get(action.action_type)
    if spec and spec.module not in (ws_modules or []) and spec.module != "ai_assistant":
        raise _err("MODULE_DISABLED", "해당 업무 모듈이 비활성화되어 있습니다.", 403)


def _check_expired(action: AssistantPendingAction) -> None:
    if action.expires_at and action.expires_at.replace(tzinfo=None) < _utcnow():
        if action.status not in TERMINAL_STATUSES:
            action.status = "expired"  # 지연 만료 처리
        raise _err("PROPOSAL_EXPIRED", "만료된 업무 실행 제안입니다. 새로 요청해주세요.", 410)


def edit_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                  action_id: int, edits: dict, expected_version: int, edit_reason: str | None = None) -> AssistantPendingAction:
    """사용자 수정 — 허용 필드만, 낙관적 잠금, 서버 재검증, 기존 승인 무효화."""
    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    _check_expired(action)
    if action.status in TERMINAL_STATUSES:
        raise _err("INVALID_STATE", "종료된 제안은 수정할 수 없습니다.", 409)
    if action.status in ("executing", "executed", "execution_pending"):
        raise _err("INVALID_STATE", "실행 중이거나 실행된 제안은 수정할 수 없습니다.", 409)
    if action.version != expected_version:
        raise _err("VERSION_CONFLICT", "다른 사용자가 먼저 수정했습니다. 최신 내용을 확인 후 다시 시도해주세요.", 409)

    spec = WRITE_TOOLS[action.action_type]
    check_forbidden_keys(edits)
    # 허용 필드만 반영 — 목록 외 키는 무시하지 않고 거부(우회 방지)
    unknown = set(edits) - set(spec.editable_fields)
    if unknown:
        raise _err("FIELD_NOT_EDITABLE", f"수정할 수 없는 항목입니다: {sorted(unknown)}")

    merged = dict(action.payload_json)
    merged.update(edits)
    try:
        validated = spec.schema.model_validate(merged)
    except Exception as exc:
        raise _err("VALIDATION_ERROR", f"수정 데이터 형식이 올바르지 않습니다: {str(exc)[:200]}")

    # 승인됐던 제안의 수정은 승인 무효화 — 해시·승인 정보 제거
    was_approved = action.status == "approved"
    payload = validated.model_dump(mode="json")
    result = validate_proposal(db, workspace_id, action.action_type, payload)

    action.payload_json = result["normalized"]
    action.user_edited_json = payload
    action.validation_json = {"status": result["status"], "errors": result["errors"], "confirmations": result["confirmations"]}
    action.preview_json = result["preview"]
    action.version += 1
    action.last_editor_id = user_id
    action.last_edit_reason = (edit_reason or "")[:300] or None
    status_map = {"ok": "pending_approval", "needs_info": "needs_info", "invalid": "validation_failed"}
    action.status = status_map[result["status"]]
    if was_approved:
        action.approval_hash = None
        action.approver_id = None
        action.approved_at = None
        _audit(db, workspace_id, user_id, "assistant_proposal_approval_invalidated", action.id,
               {"reason": "edited_after_approval"})
    db.flush()
    _audit(db, workspace_id, user_id, "assistant_proposal_edited", action.id,
           {"version": action.version, "status": action.status})
    return action


def apply_extracted_followup(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                             action: AssistantPendingAction, extracted_fields: dict,
                             edit_reason: str | None = None) -> tuple[AssistantPendingAction, bool]:
    """채팅 후속 입력을 기존 진행 중 제안에 반영 — 실제 업무 데이터는 변경하지 않는다.

    이름으로 입력된 계좌·거래처·상품은 write_validate가 현재 워크스페이스 안에서 다시 해석한다.
    승인된 제안에 적용하면 기존 승인은 edit_proposal과 동일하게 무효화한다.
    반환값은 (제안, 실제 필드 변경 여부)다.
    """
    _check_access(action, user_id, role, ws_modules)
    _check_expired(action)
    if action.status in TERMINAL_STATUSES:
        raise _err("INVALID_STATE", "종료된 제안에는 후속 입력을 반영할 수 없습니다.", 409)
    if action.status in ("executing", "executed", "execution_pending"):
        raise _err("INVALID_STATE", "실행 중이거나 실행된 제안은 수정할 수 없습니다.", 409)

    spec = WRITE_TOOLS[action.action_type]
    check_forbidden_keys(extracted_fields)
    candidate = dict(action.payload_json)
    allowed = set(spec.schema.model_fields)
    for key, value in (extracted_fields or {}).items():
        if key in allowed and value not in (None, ""):
            candidate[key] = value

    before = json.dumps(action.payload_json, sort_keys=True, ensure_ascii=False, default=str)
    after = json.dumps(candidate, sort_keys=True, ensure_ascii=False, default=str)
    if before == after:
        return revalidate_proposal(db, workspace_id, user_id, role, ws_modules, action.id), False

    try:
        validated = spec.schema.model_validate(candidate)
    except Exception as exc:
        raise _err("VALIDATION_ERROR", f"후속 입력 형식이 올바르지 않습니다: {str(exc)[:200]}")

    was_approved = action.status == "approved"
    payload = validated.model_dump(mode="json")
    result = validate_proposal(db, workspace_id, action.action_type, payload)

    action.payload_json = result["normalized"]
    action.user_edited_json = payload
    action.validation_json = {"status": result["status"], "errors": result["errors"], "confirmations": result["confirmations"]}
    action.preview_json = result["preview"]
    action.version += 1
    action.last_editor_id = user_id
    action.last_edit_reason = (edit_reason or "채팅 후속 입력 반영")[:300]
    status_map = {"ok": "pending_approval", "needs_info": "needs_info", "invalid": "validation_failed"}
    action.status = status_map[result["status"]]
    if was_approved:
        action.approval_hash = None
        action.approver_id = None
        action.approved_at = None
        _audit(db, workspace_id, user_id, "assistant_proposal_approval_invalidated", action.id,
               {"reason": "chat_followup_after_approval"})
    db.flush()
    _audit(db, workspace_id, user_id, "assistant_proposal_chat_followup", action.id,
           {"version": action.version, "status": action.status})
    return action, True


def revalidate_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                        action_id: int) -> AssistantPendingAction:
    """최신 데이터로 재검증 — 승인 직전 확인에 사용."""
    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    result = validate_proposal(db, workspace_id, action.action_type, action.payload_json)
    action.validation_json = {"status": result["status"], "errors": result["errors"], "confirmations": result["confirmations"]}
    action.preview_json = result["preview"]
    db.flush()
    return action


def approve_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                     action_id: int, expected_version: int) -> AssistantPendingAction:
    """명시적 승인 — 실제 업무는 실행하지 않으며 승인 상태만 기록한다.

    승인 조건: 권한·모듈·만료·버전·최신 데이터 재검증 통과. 채팅 자연어 승인은 인정하지 않는다.
    """
    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    _check_expired(action)
    if action.status in TERMINAL_STATUSES:
        raise _err("INVALID_STATE", "반려·취소·만료된 제안은 승인할 수 없습니다.", 409)
    if action.status == "approved":
        raise _err("ALREADY_APPROVED", "이미 승인된 제안입니다.", 409)
    if action.status not in ("pending_approval", "review_ready"):
        raise _err("INVALID_STATE", "필수 정보가 부족하거나 검증을 통과하지 못해 승인할 수 없습니다.", 409)
    if action.version != expected_version:
        raise _err("VERSION_CONFLICT", "제안 내용이 변경되었습니다. 최신 내용을 확인 후 다시 승인해주세요.", 409)

    # 승인 직전 최신 데이터 재검증 — 과거 검증 성공을 영구 권한으로 사용하지 않음
    result = validate_proposal(db, workspace_id, action.action_type, action.payload_json)
    if result["status"] != "ok":
        action.validation_json = {"status": result["status"], "errors": result["errors"], "confirmations": result["confirmations"]}
        action.status = "validation_failed" if result["status"] == "invalid" else "needs_info"
        db.flush()
        raise _err("REVALIDATION_FAILED", "최신 데이터 검증을 통과하지 못했습니다. 내용을 확인해주세요.", 409)

    action.status = "approved"
    action.approver_id = user_id
    action.approved_at = _utcnow()
    action.approval_hash = approval_hash_of(action.action_type, action.payload_json, action.version)
    action.validation_json = {"status": "ok", "errors": [], "confirmations": []}
    action.preview_json = result["preview"]
    db.flush()
    _audit(db, workspace_id, user_id, "assistant_proposal_approved", action.id,
           {"action_type": action.action_type, "version": action.version,
            "note": "실제 업무는 아직 실행되지 않았습니다"})
    return action


def reject_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                    action_id: int, reason: str) -> AssistantPendingAction:
    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    if action.status in TERMINAL_STATUSES:
        raise _err("INVALID_STATE", "이미 종료된 제안입니다.", 409)
    action.status = "rejected"
    action.rejected_at = _utcnow()
    action.approver_id = user_id
    action.reject_reason = (reason or "")[:500] or None
    db.flush()
    _audit(db, workspace_id, user_id, "assistant_proposal_rejected", action.id, {"reason": action.reject_reason})
    return action


def cancel_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                    action_id: int) -> AssistantPendingAction:
    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    if action.status in TERMINAL_STATUSES:
        raise _err("INVALID_STATE", "이미 종료된 제안입니다.", 409)
    action.status = "cancelled"
    action.cancelled_at = _utcnow()
    db.flush()
    _audit(db, workspace_id, user_id, "assistant_proposal_cancelled", action.id, {})
    return action


def sweep_expired(db: Session) -> int:
    """만료 시간이 지난 활성 제안을 expired로 정리 — 서버 시작 시/주기적 호출."""
    rows = db.scalars(select(AssistantPendingAction).where(
        AssistantPendingAction.expires_at.is_not(None),
        AssistantPendingAction.expires_at < _utcnow(),
        AssistantPendingAction.status.notin_(list(TERMINAL_STATUSES)),
    )).all()
    for action in rows:
        action.status = "expired"
    if rows:
        db.flush()
    return len(rows)
