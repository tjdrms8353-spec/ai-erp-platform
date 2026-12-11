"""write extraction 전용 문맥 선별.

일반 대화 문맥에는 AI 안내·실패 응답이 포함될 수 있지만, 업무 추출 문맥에는
사용자 입력과 서버가 검증한 진행 중 제안만 구조화해 포함한다. 원본 메시지는
삭제·수정하지 않는다.
"""
import json
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.assistant import AssistantMessage, AssistantPendingAction

MAX_WRITE_CONTEXT_CHARS = 1400
MAX_USER_CONTEXT_ITEMS = 6
MAX_USER_LINE_CHARS = 240

OPEN_PROPOSAL_STATUSES = {"needs_info", "review_ready", "validation_failed", "pending_approval"}
TERMINAL_PROPOSAL_STATUSES = {"rejected", "cancelled", "expired", "executed"}

_WRITE_VERB_RE = re.compile(r"(등록|추가|넣어|넣기|입력|생성|만들어|작성|기록|발주|견적|잡아|올려)")
_CORRECTION_RE = re.compile(r"(수정|변경|바꿔|바꾸|아니고|말고|다시|금액만|날짜만)")
_REFERENCE_RE = re.compile(r"(방금|아까|해당|앞서|위에서|기존|그거|그\s|이\s)")
_NEW_TASK_RE = re.compile(r"(새로|새\s*업무|다른\s*업무|다른\s*건|별도|추가로|또\s*다른)")
_CONTROL_ONLY_RE = re.compile(r"^(응|네|좋아|승인|승인해|승인해줘|반려|반려해|반려해줘|취소|취소해|취소해줘|진행|진행해|진행해줘)[.!? ]*$")
_QUERY_HINT_RE = re.compile(r"(얼마|알려|조회|보여|합계|내역|현황|잔액|몇\s*건|언제|누구|어디)")
_UNSUPPORTED_HINT_RE = re.compile(r"(삭제|수금|송금|입출고|재고\s*조정|권한\s*변경|잔액\s*변경)")


@dataclass
class WriteExtractionContext:
    lines: list[str]
    active_proposal: AssistantPendingAction | None
    mode: str
    reason: str


def infer_action_type(text: str, ws_type: str) -> str | None:
    """문맥 분리용 경량 업무 유형 추정 — 최종 판단은 LLM extraction과 서버 검증이 한다."""
    t = re.sub(r"\s+", "", text or "")
    if not t:
        return None
    if ws_type == "PERSONAL":
        if re.search(r"할일|할게|해야할", t):
            return "b2c_create_todo"
        if re.search(r"일정|회의|미팅|약속", t):
            return "b2c_create_schedule"
        if re.search(r"수입|입금|월급|용돈", t):
            return "b2c_create_income"
        if re.search(r"지출|식비|교통비|생활비|비용|카드값", t):
            return "b2c_create_expense"
        return None
    if re.search(r"발주|매입", t):
        return "b2b_create_purchase_draft"
    if re.search(r"견적|매출", t):
        return "b2b_create_sale_quote"
    if re.search(r"경비|지출", t):
        return "b2b_create_expense"
    if re.search(r"거래처|고객사|공급사|공급처", t):
        return "b2b_create_customer"
    if re.search(r"상품|품목", t):
        return "b2b_create_product"
    return None


def _is_write_start(text: str, ws_type: str) -> bool:
    return bool(infer_action_type(text, ws_type) and (_WRITE_VERB_RE.search(text or "") or re.search(r"\d", text or "")))


def _is_correction_or_reference(text: str) -> bool:
    return bool(_CORRECTION_RE.search(text or "") or _REFERENCE_RE.search(text or ""))


def _is_control_only(text: str) -> bool:
    return bool(_CONTROL_ONLY_RE.match((text or "").strip()))


def _clean_user_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())[:MAX_USER_LINE_CHARS]


def _compact_json(value) -> str:
    def compact(node):
        if isinstance(node, dict):
            return {k: compact(v) for k, v in node.items() if v not in (None, "", [], {})}
        if isinstance(node, list):
            return [compact(v) for v in node[:5]]
        return node
    return json.dumps(compact(value or {}), ensure_ascii=False, default=str)[:700]


def _proposal_line(action: AssistantPendingAction) -> str:
    validation = action.validation_json or {}
    confirmations = validation.get("confirmations") or []
    fields = sorted({str(c.get("field")) for c in confirmations if isinstance(c, dict) and c.get("field")})
    return (
        f"[서버 검증 진행 제안] id={action.id} action_type={action.action_type} "
        f"status={action.status} fields={_compact_json(action.payload_json)} "
        f"needed={','.join(fields) if fields else 'none'}"
    )


def _latest_relevant_proposal(db: Session, workspace_id: int, conversation_id: int,
                              current_type: str | None, allow_approved: bool) -> AssistantPendingAction | None:
    rows = db.scalars(select(AssistantPendingAction).where(
        AssistantPendingAction.workspace_id == workspace_id,
        AssistantPendingAction.conversation_id == conversation_id,
    ).order_by(AssistantPendingAction.id.desc()).limit(8)).all()
    statuses = set(OPEN_PROPOSAL_STATUSES)
    if allow_approved:
        statuses.add("approved")
    for action in rows:
        if action.status in TERMINAL_PROPOSAL_STATUSES:
            continue
        if action.status not in statuses:
            continue
        if current_type and action.action_type != current_type:
            continue
        return action
    return None


def should_route_write_followup(
    db: Session,
    workspace_id: int,
    conversation_id: int,
    question: str,
    ws_type: str,
) -> bool:
    """진행 중 제안이 있는 대화의 짧은 후속 입력을 write 흐름으로 보낼지 판단한다.

    조회 의도가 명확한 질문, 승인·취소 같은 제어 표현, 명시적 새 업무는 제외한다.
    최종 업무 유형과 필드는 이후 extraction 및 서버 검증이 다시 확인한다.
    """
    text = re.sub(r"\s+", " ", (question or "").strip())
    if not text or len(text) > 140:
        return False
    if (_is_control_only(text) or _NEW_TASK_RE.search(text) or _QUERY_HINT_RE.search(text)
            or _UNSUPPORTED_HINT_RE.search(text)):
        return False
    current_type = infer_action_type(text, ws_type)
    active = _latest_relevant_proposal(db, workspace_id, conversation_id, current_type, allow_approved=False)
    if active is None:
        return False
    if current_type and active.action_type != current_type:
        return False
    # 짧은 값 보완("신한은행", "교통비로 해줘")과 명시적 수정/참조만 후속 입력으로 본다.
    return bool(_is_correction_or_reference(text) or len(text) <= 60)


def build_write_extraction_context(
    db: Session,
    workspace_id: int,
    conversation_id: int,
    prior_messages: list[AssistantMessage],
    current_user_message: AssistantMessage,
    ws_type: str,
) -> WriteExtractionContext:
    """업무 추출 전용 문맥 생성 — AI 실패/안내 응답과 도구 결과 전문은 배제한다."""
    question = current_user_message.content or ""
    current_type = infer_action_type(question, ws_type)
    correction_or_reference = _is_correction_or_reference(question)
    explicit_new = bool(_NEW_TASK_RE.search(question))
    current_is_start = bool(current_type and _is_write_start(question, ws_type) and not correction_or_reference)

    active = _latest_relevant_proposal(
        db, workspace_id, conversation_id, current_type,
        allow_approved=correction_or_reference,
    )
    continuation_possible = bool(active and not explicit_new)
    treat_as_new_task = bool(current_is_start and (explicit_new or not continuation_possible))

    entries = []
    for msg in prior_messages:
        if msg.role != "user" or msg.id == current_user_message.id:
            continue
        text = _clean_user_text(msg.content)
        if not text or _is_control_only(text):
            continue
        inferred = infer_action_type(text, ws_type)
        entries.append({
            "id": msg.id,
            "text": text,
            "type": inferred,
            "is_start": _is_write_start(text, ws_type),
        })

    selected = []
    if not treat_as_new_task:
        start_index = None
        for idx in range(len(entries) - 1, -1, -1):
            entry = entries[idx]
            if current_type and entry["type"] and entry["type"] != current_type and entry["is_start"]:
                break
            if entry["is_start"] and (not current_type or not entry["type"] or entry["type"] == current_type):
                start_index = idx
                break
        if start_index is not None:
            selected = entries[start_index:]
        elif correction_or_reference or not current_is_start:
            selected = entries[-2:]
        selected = selected[-MAX_USER_CONTEXT_ITEMS:]

    lines = []
    if active and not treat_as_new_task:
        lines.append(_proposal_line(active))
    for entry in selected:
        lines.append(f"[사용자 입력 {entry['id']}] {entry['text']}")

    while lines and sum(len(line) for line in lines) > MAX_WRITE_CONTEXT_CHARS:
        if len(lines) <= 1:
            lines[0] = lines[0][:MAX_WRITE_CONTEXT_CHARS]
            break
        proposal_lines = [line for line in lines if line.startswith("[서버 검증 진행 제안]")]
        user_lines = [line for line in lines if not line.startswith("[서버 검증 진행 제안]")]
        if user_lines:
            user_lines = user_lines[-(len(user_lines) - 1):] if len(user_lines) > 1 else user_lines[:1]
        lines = proposal_lines + user_lines

    if treat_as_new_task:
        mode = "new_task"
        reason = "현재 요청을 새 업무로 분리"
    elif active:
        mode = "continuation"
        reason = "진행 중 서버 검증 제안과 관련 사용자 입력만 포함"
    elif selected:
        mode = "user_context"
        reason = "관련 사용자 입력만 포함"
    else:
        mode = "current_only"
        reason = "현재 요청만 사용"
    return WriteExtractionContext(lines=lines, active_proposal=active if not treat_as_new_task else None,
                                  mode=mode, reason=reason)
