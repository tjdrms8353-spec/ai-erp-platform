"""AI 업무 비서 대화 파이프라인 — 의도 분류 → 도구 실행 → 답변 생성·검증.

처리 흐름(사용자 메시지 1건):
1. pending: 사용자 메시지 접수, assistant 메시지 생성
2. processing: 실제 LLM 의도 분류(스키마 검증·제한적 재시도)
3. querying: 허용 도구 재검증 후 최대 4개 순차 실행(동일 스레드·세션 — 병렬 공유 금지)
4. answering: 조회 결과 근거 LLM 답변 생성 + 서버 수치 검증(실패 시 템플릿 폴백)
5. completed / needs_clarification / failed / interrupted

안전 원칙:
- 실제 도구 실행 시점에 권한·모듈·워크스페이스를 다시 검증한다(execute_tool 내부 강제).
- 조회 도구는 업무 데이터를 변경하지 않는다(execute_tool의 READONLY_VIOLATION 감사).
- write_request는 이번 단계에서 실행하지 않고 안내 메시지로 종료한다.
- 서버 재시작 등으로 중단된 메시지는 interrupted로 표시하고 안전하게 재시도할 수 있다.
"""
import threading
import time
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.models.assistant import AssistantConversation, AssistantMessage
from app.db.models.core import Membership, User, Workspace
from app.db.models.core.mixins import _utcnow
from app.db.session import SessionLocal
from app.services.assistant.answer import generate_answer
from app.services.assistant.assistant_llm import ASSISTANT_PROMPT_VERSION, complete
from app.services.assistant.dates import resolve_period
from app.services.assistant.intent import MAX_TOOLS_PER_MESSAGE, classify_intent
from app.services.assistant.llm import build_context_window
from app.services.assistant.tools import execute_tool, public_tool_specs

# 요청당 전체 처리 시간 상한 — 무한 대기 방지(LLM 자체 타임아웃과 별개의 안전 상한)
PIPELINE_BUDGET_SECONDS = 600

ACTIVE_STATUSES = ("pending", "processing", "querying", "answering")

# 테스트 주입 포인트 — 운영에서는 None이며 실제 Ollama complete/SessionLocal이 사용된다.
# 결정적 테스트는 이 두 값을 monkeypatch로 교체한다(실제 LLM 결과와 명확히 구분).
completer_override = None
session_factory_override = None

GENERAL_FAIL_MESSAGE = "AI 비서 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요."
WRITE_REQUEST_MESSAGE = (
    "업무 데이터 생성·수정·삭제 요청으로 이해했습니다. "
    "현재 단계에서는 조회 기능만 제공하며 실제 업무 변경은 실행하지 않습니다. "
    "해당 업무는 기존 화면에서 직접 처리해주세요."
)


def submit_question(db: Session, membership: Membership, user: User, conversation: AssistantConversation,
                    content: str, run_async: bool = True) -> AssistantMessage:
    """사용자 질문 접수 — assistant 응답 메시지를 pending으로 만들고 처리를 시작한다."""
    now: datetime = _utcnow()
    assistant_msg = AssistantMessage(
        conversation_id=conversation.id,
        workspace_id=membership.workspace_id,
        user_id=None,
        role="assistant",
        content="",
        status="pending",
        meta_json={"request_id": uuid.uuid4().hex[:16]},
    )
    conversation.last_message_at = now
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    if run_async:
        _spawn(process_message, (assistant_msg.id, membership.workspace_id, user.id))
    else:
        process_message(assistant_msg.id, membership.workspace_id, user.id)
    return assistant_msg


def _spawn(fn, args) -> None:
    """백그라운드 스레드 실행 — 테스트는 이 함수를 동기 실행으로 교체한다."""
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()


def _set_status(db: Session, msg: AssistantMessage, status: str) -> None:
    msg.status = status
    db.commit()


def _finish(db: Session, msg: AssistantMessage, status: str, content: str, meta: dict,
            started: float, error_code: str | None = None) -> None:
    """최종 상태 저장 — content는 사용자에게 보이는 본문, meta는 구조화 근거."""
    msg.status = status
    msg.content = (content or "")[:4000]
    merged = dict(msg.meta_json or {})
    merged.update(meta)
    msg.meta_json = merged
    msg.processing_ms = int((time.monotonic() - started) * 1000)
    msg.error_code = error_code
    db.commit()


def _handle_write_request(db: Session, msg: AssistantMessage, membership: Membership, user: User,
                          question: str, prior_messages: list[AssistantMessage], user_message: AssistantMessage,
                          base_meta: dict, started: float, pseudo=None, gemini_mode: bool = False) -> None:
    """자연어 업무 요청을 업무 실행 '제안'으로 변환 — 실제 업무 데이터는 변경하지 않는다.

    실패·권한 부족·미지원 업무이면 제안을 만들지 않고 안내 메시지로 종료한다.
    """
    from app.db.models.core import ModuleSetting, Workspace
    from app.services.assistant import proposals as proposal_service
    from app.services.assistant.extract import extract_write_fields
    from app.services.assistant.write_tools import WRITE_TOOLS

    ws = db.get(Workspace, membership.workspace_id)
    ws_type = ws.type if ws else ""
    meta = dict(base_meta)

    # viewer는 제안 생성 불가 — 안내로 종료
    if membership.role not in proposal_service.WRITE_ROLES:
        _finish(db, msg, "completed",
                "업무 실행 제안은 member 이상 권한에서만 생성할 수 있습니다. "
                "조회가 필요하면 업무 데이터를 질문해주세요.",
                {**meta, "write_blocked": True, "write_block_reason": "FORBIDDEN"}, started)
        return

    from app.services.assistant.write_context import build_write_extraction_context

    write_context = build_write_extraction_context(
        db, membership.workspace_id, msg.conversation_id, prior_messages, user_message, ws_type
    )
    extraction = extract_write_fields(pseudo.mask(question) if pseudo else question,
                                      ws_type, [] if gemini_mode else write_context.lines,
                                      completer=completer_override or complete)
    if pseudo is not None and getattr(extraction, "fields", None):
        extraction.fields = pseudo.unmap(extraction.fields)
    meta["extraction_is_real_llm"] = extraction.is_real_llm
    meta["extraction_input_tokens"] = extraction.input_tokens
    meta["extraction_output_tokens"] = extraction.output_tokens
    meta["write_context_mode"] = write_context.mode
    meta["write_context_reason"] = write_context.reason
    meta["write_context_line_count"] = len(write_context.lines)
    if write_context.active_proposal:
        meta["write_context_active_proposal_id"] = write_context.active_proposal.id
    if getattr(extraction, "entity_fallback", False):
        meta["write_followup_entity_fallback"] = True
        meta["write_followup_entity_fallback_fields"] = extraction.entity_fallback_fields

    # 짧은 후속 입력에서는 소형 로컬 LLM이 unsupported를 반환하거나 action만 맞추고
    # 명시된 엔티티를 누락하는 경우가 있다. 진행 중 제안이 확실하고 사용자가 실제
    # 엔티티 이름을 명시했을 때만 서버가 빈 필드를 보완하며, 최종 해석은
    # validate_proposal()이 다시 수행한다. 이미 추출된 값은 덮어쓰지 않는다.
    if write_context.active_proposal and write_context.mode == "continuation":
        from app.services.assistant.write_validate import infer_entity_followup_fields

        fallback_fields = infer_entity_followup_fields(
            db, membership.workspace_id, write_context.active_proposal.action_type, question
        )
        if fallback_fields:
            fallback_keys = sorted(fallback_fields.keys())
            if extraction.parse_error or extraction.unsupported or not extraction.action_type:
                extraction.action_type = write_context.active_proposal.action_type
                extraction.fields = fallback_fields
                extraction.parse_error = False
                extraction.unsupported = False
                meta["write_followup_entity_fallback"] = True
                meta["write_followup_entity_fallback_fields"] = fallback_keys
            elif extraction.action_type == write_context.active_proposal.action_type:
                missing_keys = sorted(k for k in fallback_fields if k not in extraction.fields)
                if missing_keys:
                    extraction.fields = {**fallback_fields, **extraction.fields}
                    meta["write_followup_entity_fallback"] = True
                    meta["write_followup_entity_fallback_fields"] = missing_keys

    if extraction.parse_error:
        _finish(db, msg, "completed",
                "업무 요청 내용을 정확히 파악하지 못했습니다. "
                "금액·날짜·대상을 포함해 다시 한 번 알려주시겠어요?",
                {**meta, "write_blocked": True, "write_block_reason": "EXTRACTION_FAILED"}, started)
        return
    if extraction.unsupported or not extraction.action_type:
        _finish(db, msg, "completed",
                "요청하신 업무는 현재 제안으로 지원하지 않는 유형입니다. "
                "삭제·수금·송금·입출고·재고 조정·권한 변경 등 고위험 업무는 화면에서 직접 처리해주세요.",
                {**meta, "write_blocked": True, "write_block_reason": "UNSUPPORTED"}, started)
        return

    rows = db.scalars(select(ModuleSetting).where(ModuleSetting.workspace_id == membership.workspace_id)).all()
    ws_modules = [row.module_code for row in rows if row.enabled]
    try:
        existing = write_context.active_proposal
        if existing and existing.action_type == extraction.action_type:
            action, fields_changed = proposal_service.apply_extracted_followup(
                db, membership.workspace_id, user.id, membership.role, ws_modules,
                existing, extraction.fields, edit_reason="채팅 후속 입력 반영",
            )
            meta["proposal_followup_updated"] = True
            meta["proposal_fields_changed"] = fields_changed
        else:
            action = proposal_service.create_proposal(
                db, membership.workspace_id, user.id, membership.role, ws_modules,
                extraction.action_type, extraction.fields,
                conversation_id=msg.conversation_id, message_id=msg.id,
            )
        db.commit()
    except AppError as exc:
        db.rollback()
        _finish(db, msg, "completed",
                "업무 제안을 생성하지 못했습니다. 필수 정보를 포함해 다시 요청해주세요.",
                {**meta, "write_blocked": True, "write_block_reason": exc.code or "CREATE_FAILED"}, started)
        return

    spec = WRITE_TOOLS[extraction.action_type]
    preview = action.preview_json or {}
    confirms = (action.validation_json or {}).get("confirmations") or []
    errors = (action.validation_json or {}).get("errors") or []
    meta["proposal_id"] = action.id
    meta["proposal_status"] = action.status
    meta["proposal_version"] = action.version

    followup_updated = bool(meta.get("proposal_followup_updated"))
    if errors:
        text = (f"기존 {spec.name}에 후속 입력을 반영했으나 확인이 필요한 오류가 있습니다. "
                "제안 카드에서 내용을 수정해주세요." if followup_updated else
                f"{spec.name}을 준비했으나 확인이 필요한 오류가 있습니다. "
                "제안 카드에서 내용을 수정해주세요.")
    elif confirms:
        ask = " ".join(c["message"] for c in confirms[:2])
        text = (f"기존 {spec.name}에 후속 입력을 반영했습니다. 조금 더 알려주세요. {ask}" if followup_updated
                else f"{spec.name}을 준비했습니다. 조금 더 알려주세요. {ask}")
    else:
        summary = preview.get("summary", "업무 실행 제안 1건")
        prefix = f"기존 {spec.name}에 후속 입력을 반영했습니다." if followup_updated else f"{spec.name}이 준비되었습니다."
        text = (f"{prefix} {summary}. "
                "아래 제안 카드에서 내용을 확인·수정한 뒤 승인할 수 있습니다. "
                "승인해도 실제 업무는 아직 실행되지 않습니다.")
    # 복합 요청(조회+등록) 안내 — 조회 절은 이 흐름에서 실행하지 않음을 명시한다.
    # 안전 원칙: 하나의 요청으로 조회와 쓰기를 자동 결합하지 않으며, 누락 부분을 숨기지 않는다.
    from app.services.assistant.rules import is_compound_write_query
    if is_compound_write_query(question):
        text = ("조회 요청이 함께 포함된 복합 요청으로 확인했습니다. "
                "업무 제안을 먼저 처리했으며, 조회는 제안 검토 후 별도로 질문해주시면 정확히 답변드리겠습니다. ") + text
        meta["compound_write_query"] = True
    _finish(db, msg, "completed", text, meta, started)


def process_message(message_id: int, workspace_id: int, user_id: int) -> None:
    """백그라운드 처리 — 독립 스레드이므로 전용 세션을 사용한다."""
    factory = session_factory_override or SessionLocal
    db = factory()
    started = time.monotonic()
    try:
        msg = db.scalar(select(AssistantMessage).where(AssistantMessage.id == message_id))
        if msg is None or msg.status not in ACTIVE_STATUSES:
            return
        membership = db.scalar(select(Membership).where(
            Membership.workspace_id == workspace_id, Membership.user_id == user_id
        ))
        user = db.scalar(select(User).where(User.id == user_id))
        if membership is None or user is None:
            _finish(db, msg, "failed", GENERAL_FAIL_MESSAGE, {}, started, "FORBIDDEN")
            return

        conv = db.scalar(select(AssistantConversation).where(AssistantConversation.id == msg.conversation_id))
        # 직전 사용자 메시지와 최근 문맥 조회
        rows = db.scalars(select(AssistantMessage).where(
            AssistantMessage.conversation_id == msg.conversation_id,
            AssistantMessage.workspace_id == workspace_id,
            AssistantMessage.deleted_at.is_(None),
            AssistantMessage.id < msg.id,
        ).order_by(AssistantMessage.id.desc()).limit(12)).all()
        prior = list(reversed(rows))
        user_msg = next((m for m in reversed(prior) if m.role == "user"), None)
        if user_msg is None:
            _finish(db, msg, "failed", GENERAL_FAIL_MESSAGE, {}, started, "NO_QUESTION")
            return
        question = user_msg.content
        # 외부 AI(gemini) 모드: 비정형 민감정보 가명화 — 실제 값은 서버에만 두고 구조만 외부 전송
        from app.services.llm.base import get_provider as _llm_provider
        gemini_mode = _llm_provider().name == "gemini"
        pseudo = None
        if gemini_mode:
            from app.db.models.b2b.customer import Customer
            from app.db.models.b2b.product import Product
            from app.services.llm.pseudonym import Pseudonymizer
            names = [n for (n,) in db.query(Customer.name).filter(
                Customer.workspace_id == workspace_id, Customer.deleted_at.is_(None)).limit(150)]
            names += [n for (n,) in db.query(Product.name).filter(
                Product.workspace_id == workspace_id, Product.deleted_at.is_(None)).limit(150)]
            pseudo = Pseudonymizer(names)
        llm_question = pseudo.mask(question) if pseudo else question
        # 직전 질문 자체는 프롬프트 본문에 포함되므로 문맥에서는 제외 — 최근 6건만
        recent_lines = [f"{'사용자' if m.role == 'user' else 'AI'}: {m.content[:200]}" for m in prior if m.id != user_msg.id][-6:]
        # 장기 대화 요약 — 갱신 필요 시 시도하고 실패하면 기존 단기 문맥만 사용한다.
        from app.services.assistant import summarize as summary_service
        if gemini_mode:
            # 대화 기록·요약은 실제 데이터를 포함 — 외부 AI 모드에서는 생성·전송하지 않는다
            context_lines = []
        else:
            try:
                if summary_service.needs_summary(db, conv):
                    summary_service.refresh_summary(db, conv, completer=completer_override or complete)
            except Exception:
                pass  # 요약 실패는 무시 — 단기 문맥으로 진행
            context_lines = summary_service.build_context_block(conv, recent_lines)

        tool_specs = public_tool_specs(db, membership)

        _set_status(db, msg, "processing")
        outcome = classify_intent(llm_question, tool_specs, context_lines,
                                  completer=completer_override or complete)
        if pseudo is not None:
            for call in outcome.tool_calls:
                if call.query:
                    call.query = pseudo.unmap(call.query)
            if outcome.write_summary:
                outcome.write_summary = pseudo.unmap(outcome.write_summary)

        base_meta: dict = {
            "prompt_version": ASSISTANT_PROMPT_VERSION,
            "intent": outcome.intent,
            "intent_is_real_llm": outcome.is_real_llm,
            "intent_parse_error": outcome.parse_error,
            "dropped_tools": outcome.dropped_tools,
            "intent_input_tokens": outcome.input_tokens,
            "intent_output_tokens": outcome.output_tokens,
        }
        msg.provider = "ollama" if outcome.is_real_llm else None
        msg.prompt_version = ASSISTANT_PROMPT_VERSION
        db.commit()

        if time.monotonic() - started > PIPELINE_BUDGET_SECONDS:
            _finish(db, msg, "failed", "처리 시간이 초과되었습니다. 잠시 후 다시 시도해주세요.", base_meta, started, "TIMEOUT")
            return

        # 진행 중인 서버 검증 제안이 있는 대화의 짧은 후속 입력은 조회 의도로 오분류되기 쉽다.
        # 조회 의도 표현이 없는 값 보완·수정 입력만 write 흐름으로 재분류한다.
        if outcome.intent != "write_request":
            from app.services.assistant.write_context import should_route_write_followup
            ws = db.get(Workspace, membership.workspace_id)
            if ws and should_route_write_followup(db, membership.workspace_id, msg.conversation_id, question, ws.type):
                outcome.intent = "write_request"
                outcome.tool_calls = []
                base_meta["write_followup_forced"] = True
                base_meta["intent_original"] = "followup_or_other"

        if outcome.intent == "general_chat":
            answer = (outcome.chat_answer or "").strip() or "무엇을 도와드릴까요? 업무 데이터 조회 질문을 해보세요."
            _finish(db, msg, "completed", answer, base_meta, started)
            return

        if outcome.intent == "write_request":
            _handle_write_request(db, msg, membership, user, question, prior, user_msg, base_meta, started,
                              pseudo=pseudo, gemini_mode=gemini_mode)
            return

        if outcome.intent == "unsupported":
            reason = outcome.unsupported_reason or "현재 지원하지 않는 요청입니다."
            _finish(db, msg, "completed",
                    f"죄송하지만 해당 요청은 지원하지 않습니다. {reason} "
                    "업무 데이터 조회 질문은 도와드릴 수 있습니다.",
                    base_meta, started)
            return

        if outcome.intent == "needs_clarification" or not outcome.tool_calls:
            question_text = outcome.clarification_question or "어떤 업무 데이터를 조회할까요? 기간이나 대상을 조금 더 알려주세요."
            _finish(db, msg, "needs_clarification", question_text, base_meta, started)
            return

        # ---- 조회 실행 ----
        _set_status(db, msg, "querying")
        envelopes = []
        tool_runs = []
        tool_errors = []
        period_labels: list[str] = []
        for call in outcome.tool_calls[:MAX_TOOLS_PER_MESSAGE]:
            inp: dict = {}
            if call.limit:
                inp["limit"] = call.limit
            if call.period:
                f, t, label = resolve_period(call.period)
                if f and t:
                    inp["from_date"] = f.isoformat()
                    inp["to_date"] = t.isoformat()
                    period_labels.append(label or call.period)
                else:
                    # 인식 불가 기간 — 임의 추측 없이 전체 기간 조회 후 안내에 표시
                    period_labels.append(f"{call.period}(기간 해석 불가 — 전체 기간 조회)")
            if call.query:
                inp["query"] = call.query
            try:
                run, envelope = execute_tool(db, membership, user, call.code, inp,
                                             conversation_id=conv.id, message_id=msg.id)
                envelopes.append(envelope)
                tool_runs.append({"run_id": run.id, "tool_code": call.code, "status": "completed"})
            except AppError as exc:
                tool_errors.append({"tool_code": call.code, "error_code": exc.code, "detail": exc.detail})
                tool_runs.append({"run_id": None, "tool_code": call.code, "status": "failed", "error_code": exc.code})
            except Exception:
                tool_errors.append({"tool_code": call.code, "error_code": "TOOL_EXECUTION_ERROR"})
                tool_runs.append({"run_id": None, "tool_code": call.code, "status": "failed"})

        base_meta["tool_runs"] = tool_runs
        base_meta["period_labels"] = period_labels
        # 허용된 내부 업무 경로만 — LLM이 생성한 URL이 아니라 서버 도구가 제공한 링크만 사용
        seen_paths: set[str] = set()
        links: list[dict] = []
        for env in envelopes:
            for link in (env.source_links or []):
                key = f"{link.get('path')}|{link.get('label')}"
                if key not in seen_paths and str(link.get("path", "")).startswith("/app"):
                    seen_paths.add(key)
                    links.append({"label": link.get("label"), "path": link.get("path")})
        base_meta["source_links"] = links

        if not envelopes:
            # 모든 도구 실패 — 정상 완료인 것처럼 답하지 않는다
            detail = tool_errors[0]["detail"] if tool_errors and tool_errors[0].get("detail") else "조회 권한이 없거나 도구 실행에 실패했습니다."
            _finish(db, msg, "failed", f"업무 데이터를 조회하지 못했습니다. {detail}", base_meta, started,
                    tool_errors[0]["error_code"] if tool_errors else "TOOL_EXECUTION_ERROR")
            return

        # ---- 답변 생성 ----
        _set_status(db, msg, "answering")
        answer, answer_meta = generate_answer(question, envelopes, period_labels,
                                              completer=completer_override or complete,
                                              force_template=gemini_mode)
        base_meta.update(answer_meta)
        if tool_errors:
            failed_names = ", ".join(e["tool_code"] for e in tool_errors)
            answer += f"\n\n참고: 일부 조회({failed_names})는 실패하여 결과에 포함되지 않았습니다."
            base_meta["partial_tool_failure"] = True

        _finish(db, msg, "completed", answer, base_meta, started)
    except Exception as exc:  # 파이프라인 자체 오류 — 내용 보존 후 실패 표시
        try:
            msg = db.scalar(select(AssistantMessage).where(AssistantMessage.id == message_id))
            if msg is not None and msg.status in ACTIVE_STATUSES:
                _finish(db, msg, "failed", GENERAL_FAIL_MESSAGE, {}, started,
                        getattr(exc, "code", "PIPELINE_ERROR"))
        except Exception:
            pass
    finally:
        db.close()


def sweep_interrupted(db: Session, workspace_id: int | None = None) -> int:
    """서버 중단으로 활성 상태에 멈춘 메시지를 interrupted로 정리.

    프로세스 재시작 후 스레드는 소멸하므로 활성 상태로 남은 메시지는
    더 이상 진행되지 않는다. 사용자는 재질문으로 안전하게 재시도할 수 있다.
    """
    stmt = select(AssistantMessage).where(
        AssistantMessage.role == "assistant",
        AssistantMessage.status.in_(ACTIVE_STATUSES),
        AssistantMessage.deleted_at.is_(None),
    )
    if workspace_id is not None:
        stmt = stmt.where(AssistantMessage.workspace_id == workspace_id)
    rows = db.scalars(stmt).all()
    for msg in rows:
        msg.status = "interrupted"
        msg.content = msg.content or "서버 재시작으로 처리가 중단되었습니다. 다시 질문해주세요."
        msg.error_code = "INTERRUPTED"
    if rows:
        db.commit()
    return len(rows)
