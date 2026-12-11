"""장기 대화 요약 — 최근 창구를 벗어난 과거 대화의 압축 문맥.

안전 원칙:
- 원본 메시지는 절대 삭제하지 않는다. 요약은 문맥 압축일 뿐 대체가 아니다.
- 요약에는 화제·업무 대상(거래처/상품/계좌명)·사용자 지정 기간/조건을 유지한다.
- 과거 수치(매출·재고·잔액)는 현재 값이 아니라 "과거 확인 값"으로만 남긴다 — 재사용 금지는 프롬프트 지시와 병행.
- 승인·지시 표현은 요약에 포함하지 않는다 — 승인은 반드시 별도 명시 절차로만 가능하다.
- 요약 실패 시 단기 문맥만 사용한다(파이프라인이 폴백).
"""
import json
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.assistant import AssistantConversation, AssistantMessage
from app.db.models.core.mixins import _utcnow

SUMMARY_TRIGGER_MESSAGES = 16   # 이 건수 이상이면 요약 갱신 후보
SUMMARY_RECENT_WINDOW = 8       # 요약에서 제외할 최근 메시지 수(이 구간은 원문이 직접 문맥에 포함)
SUMMARY_MAX_CHARS = 1500
SUMMARY_INPUT_MAX_CHARS = 6000

SYSTEM_PROMPT = """당신은 ERP 업무 비서의 대화 요약 도우미입니다.

이전 대화를 압축해 후속 질문의 문맥으로 사용할 수 있게 요약합니다.

규칙:
1. 다음 항목만 한국어로 간결하게 정리합니다.
   - 사용자가 조회한 업무 화제(예: 매출, 미수금, 재고)
   - 언급된 업무 대상 이름(거래처·상품·계좌·카테고리)
   - 사용자가 지정한 기간·조건(예: 지난달, 2026년 1분기)
   - 진행 중이던 업무 요청이 있으면 그 유형
2. 수치(금액·잔액·재고)는 "과거 확인 값"임을 명시하고 현재 값처럼 단정하지 않습니다.
3. 승인·실행 지시("해줘", "진행해", "승인해")는 절대 요약에 포함하지 않습니다.
4. 출력은 JSON 하나만입니다: {"summary": "..."}"""


_CONTROL_WORD_RE = re.compile(r"응|네|좋아|승인해줘|승인해|승인|반려해줘|반려해|반려|취소해줘|취소해|취소|진행해줘|진행해|진행")
_FAILURE_CONTENT_RE = re.compile(r"지원하지 않습니다|처리 시간이 초과|오류가 발생|정확히 파악하지 못|다시 시도해주세요")


def _is_control_only(content: str) -> bool:
    """승인·반려·취소·진행만으로 이루어진 발화 여부."""
    remainder = _CONTROL_WORD_RE.sub("", content or "")
    return not re.sub(r"[\s,.!?~ㅎㅇ]+", "", remainder)


def _exclude_from_summary_input(message: AssistantMessage, content: str) -> bool:
    """원본은 보존하되 요약 입력에서는 제외할 안전 판단."""
    if _is_control_only(content):
        return True
    if message.role != "assistant":
        return False
    if message.status not in ("completed", "needs_clarification") or message.error_code:
        return True
    meta = message.meta_json if isinstance(message.meta_json, dict) else {}
    if meta.get("write_blocked") or meta.get("intent_parse_error"):
        return True
    return bool(_FAILURE_CONTENT_RE.search(content))


def _serialize(messages: list[AssistantMessage]) -> str:
    lines = []
    total = 0
    for m in messages:
        if m.role not in ("user", "assistant"):
            continue
        role = "사용자" if m.role == "user" else "AI"
        # 승인·지시성 발화와 실패/안내 응답은 요약 입력에서 제외 — 과거 승인 표현·실패 문맥 재사용 방지
        content = (m.content or "").strip()
        if not content or _exclude_from_summary_input(m, content):
            continue
        line = f"{role}: {content[:200]}"
        if total + len(line) > SUMMARY_INPUT_MAX_CHARS:
            break
        lines.append(line)
        total += len(line)
    return "\n".join(lines)


def needs_summary(db: Session, conversation: AssistantConversation) -> bool:
    """요약 갱신이 필요한지 — 메시지 수와 최근 요약 커버리지 비교."""
    from sqlalchemy import func
    total_count = db.scalar(select(func.count(AssistantMessage.id)).where(
        AssistantMessage.conversation_id == conversation.id,
        AssistantMessage.deleted_at.is_(None),
    )) or 0
    if total_count < SUMMARY_TRIGGER_MESSAGES:
        return False
    meta = conversation.context_summary_meta or {}
    covered = meta.get("covered_message_count", 0) if isinstance(meta, dict) else 0
    # 새 메시지가 창구 크기 이상 쌓이면 갱신
    return total_count - covered >= SUMMARY_RECENT_WINDOW


def refresh_summary(db: Session, conversation: AssistantConversation, completer) -> bool:
    """대화 요약을 갱신 — 실패 시 False, 기존 요약은 유지한다."""
    rows = db.scalars(select(AssistantMessage).where(
        AssistantMessage.conversation_id == conversation.id,
        AssistantMessage.deleted_at.is_(None),
    ).order_by(AssistantMessage.id.asc())).all()
    if len(rows) < SUMMARY_TRIGGER_MESSAGES:
        return False
    # 최근 창구는 원문이 직접 문맥에 들어가므로 요약 대상에서 제외
    target = rows[:-SUMMARY_RECENT_WINDOW]
    if len(target) < 4:
        return False
    text = _serialize(target)
    if not text.strip():
        return False
    try:
        result = completer(SYSTEM_PROMPT, f"이전 대화:\n{text}", json_mode=True)
    except Exception:
        return False
    m = re.search(r"\{.*\}", result.content or "", re.DOTALL)
    if not m:
        return False
    try:
        parsed = json.loads(m.group(0))
    except json.JSONDecodeError:
        return False
    summary = (parsed.get("summary") or "").strip()[:SUMMARY_MAX_CHARS]
    if not summary:
        return False

    meta = conversation.context_summary_meta if isinstance(conversation.context_summary_meta, dict) else {}
    version = (meta.get("version") or 0) + 1
    conversation.context_summary = summary
    conversation.context_summary_meta = {
        "version": version,
        "covered_message_count": len(rows),
        "covered_up_to_message_id": target[-1].id,
        "generated_at": _utcnow().isoformat(),
        "is_real_llm": bool(getattr(result, "is_real_llm", False)),
    }
    db.flush()
    return True


def build_context_block(conversation: AssistantConversation, recent_lines: list[str]) -> list[str]:
    """요약 + 최근 문맥을 결합 — 요약이 있으면 선두에 표기한다."""
    lines: list[str] = []
    if conversation.context_summary:
        meta = conversation.context_summary_meta or {}
        version = meta.get("version", 1) if isinstance(meta, dict) else 1
        lines.append(
            f"[이전 대화 요약 v{version} — 수치는 과거 확인 값이며 현재 값이 아닐 수 있음] "
            + conversation.context_summary
        )
    lines.extend(recent_lines)
    return lines
