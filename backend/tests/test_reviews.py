"""4단계-5 검토·승인·등록 테스트 — 상태 전이·버전·권한·원자성·중복 방지.

LLM 호출 없음 — 저장된 분석 결과를 직접 생성해 검토 흐름만 검증.
"""
import uuid

import pytest

from app.db.models.analysis import AiAnalysis
from app.db.models.b2b.customer import Customer
from app.db.models.b2b.expense import Expense, ExpenseCategory
from app.db.models.b2b.product import Product
from app.db.models.b2b.purchase import Purchase, PurchaseItem
from app.db.models.b2c.account import PersonalAccount, PersonalCategory, PersonalTransaction
from app.db.models.b2c.document import PersonalDocument
from app.db.models.files import UploadedFile
from app.db.models.mapping import MappingJob
from app.db.models.ocr import OcrJob
from app.db.models.review import ReviewJob
from app.services.review import service as svc
from app.services.review.adapters import register as do_register


@pytest.fixture()
def client(db_session):
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    def override():
        yield db_session

    app.dependency_overrides[get_db] = override
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def _ws(client, email, ws_type="PERSONAL"):
    pw = "password123"
    client.post("/api/v1/auth/register", json={
        "email": email, "password": pw, "display_name": "t", "workspace_type": ws_type})
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    ws = me["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}, ws, me["id"]


def _mapping(db, ws, uid, target, mapped, doc_type="receipt", status="review", errors=None):
    """파일+OCR+분석+매핑 픽스처 — (mapping, file) 반환."""
    f = UploadedFile(workspace_id=ws, uploader_id=uid, original_name="t.png",
                     storage_key=uuid.uuid4().hex, mime_type="image/png", extension="png", size=100,
                     sha256=f"sha-{uuid.uuid4().hex[:16]}", status="ready")
    db.add(f)
    db.flush()
    ocr = OcrJob(workspace_id=ws, uploaded_file_id=f.id, requester_id=uid, status="completed",
                 settings_key=f"k{f.id}", full_text="원문")
    db.add(ocr)
    db.flush()
    a = AiAnalysis(workspace_id=ws, uploaded_file_id=f.id, ocr_job_id=ocr.id, requester_id=uid,
                   status="completed", provider="rules", model="", analysis_key=f"ak{ocr.id}",
                   doc_type=doc_type, extracted={}, evidence={}, warnings=[])
    db.add(a)
    db.flush()
    m = MappingJob(workspace_id=ws, requester_id=uid, ai_analysis_id=a.id, uploaded_file_id=f.id, status=status,
                   doc_type_code=doc_type, target_code=target, direction=None,
                   mapped_data={k: {"value": v} for k, v in mapped.items()},
                   candidates={}, validation={}, duplicates={}, errors=errors or [], warnings=[], mapping_key=f"mk{uuid.uuid4().hex[:12]}")
    db.add(m)
    db.commit()
    return m, f


# ── 검토 생성·원본 보존 ─────────────────────────────
def test_request_review_creates_and_reuses(db_session, client):
    headers, ws, uid = _ws(client, "r1@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "6500"})
    job, reused = svc.request_review(db_session, ws, uid, m.id)
    assert job.id and not reused and job.status == "needs_edit"
    assert job.edited_data["amount"] == "6500"
    job2, reused2 = svc.request_review(db_session, ws, uid, m.id)
    assert reused2 and job2.id == job.id  # 매핑당 검토 하나 — 중복 생성 없음


def test_original_mapping_not_overwritten(db_session, client):
    headers, ws, uid = _ws(client, "r2@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "6500"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    svc.edit_review(db_session, ws, uid, job.id, {"amount": "7000"}, job.version)
    db_session.refresh(m)
    assert m.mapped_data["amount"]["value"] == "6500"  # 원본 매핑 보존
    db_session.refresh(job)
    assert job.edited_data["amount"] == "7000"  # 수정은 review에만


# ── 수정 허용 필드·이력 ─────────────────────────────
def test_edit_forbidden_fields_blocked(db_session, client):
    headers, ws, uid = _ws(client, "r3@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "100"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    for bad in ("sql", "table", "__class__", "_secret"):
        with pytest.raises(Exception):
            svc.edit_review(db_session, ws, uid, job.id, {bad: "x"}, job.version)


def test_edit_history_recorded(db_session, client):
    headers, ws, uid = _ws(client, "r4@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "100"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.edit_review(db_session, ws, uid, job.id, {"amount": "200"}, job.version, reason="원문 확인")
    hist = job.edit_history
    assert any(h["field"] == "amount" and h["before"] == "100" and h["after"] == "200"
               and h["user_id"] == uid and h["reason"] == "원문 확인" for h in hist)


def test_stale_version_edit_blocked(db_session, client):
    headers, ws, uid = _ws(client, "r5@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "100"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    svc.edit_review(db_session, ws, uid, job.id, {"amount": "200"}, job.version)
    with pytest.raises(Exception) as e:
        svc.edit_review(db_session, ws, uid, job.id, {"amount": "300"}, 1)  # 오래된 버전
    assert e.value.code == "REVIEW_VERSION_CONFLICT"


# ── 승인 상태 전이 ──────────────────────────────────
def _b2c_ready(db, ws, uid):
    acc = PersonalAccount(workspace_id=ws, name="bank", type="bank", balance=1000000, is_active=True)
    cat = PersonalCategory(workspace_id=ws, name="식비", type="expense", is_active=True)
    db.add(acc)
    db.add(cat)
    db.commit()
    m, f = _mapping(db, ws, uid, "b2c_transaction",
                    {"amount": "6500", "type": "expense", "account_id": acc.id, "category_id": cat.id,
                     "txn_date": "2026-01-15"})
    job, _ = svc.request_review(db, ws, uid, m.id)
    return job, acc, cat


def test_approve_requires_clean_validation(db_session, client):
    headers, ws, uid = _ws(client, "r6@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    assert job.status == "approved" and job.approved_version == job.version
    assert job.approved_hash


def test_approve_missing_required_blocked(db_session, client):
    headers, ws, uid = _ws(client, "r7@t.dev")
    # account_id 없이 승인 시도 — 필수값 누락 승인 불가
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction", {"amount": "100", "type": "expense"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    with pytest.raises(Exception) as e:
        svc.approve(db_session, ws, uid, job.id, job.version)
    assert e.value.code in ("VALIDATION_ERRORS_REMAIN",)


def test_stale_version_approve_blocked(db_session, client):
    headers, ws, uid = _ws(client, "r8@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    v = job.version
    svc.edit_review(db_session, ws, uid, job.id, {"memo": "x"}, v)
    db_session.refresh(job)
    with pytest.raises(Exception) as e:
        svc.approve(db_session, ws, uid, job.id, v)  # 다른 사용자가 수정한 뒤 이전 화면의 승인
    assert e.value.code == "REVIEW_VERSION_CONFLICT"


def test_edit_after_approve_invalidates(db_session, client):
    headers, ws, uid = _ws(client, "r9@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = svc.edit_review(db_session, ws, uid, job.id, {"memo": "y"}, job.version)
    assert job.status == "needs_edit" and job.approved_version is None  # 승인 무효화


def test_reject_and_reopen(db_session, client):
    headers, ws, uid = _ws(client, "r10@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.reject(db_session, ws, uid, job.id, "금액 오류")
    assert job.status == "rejected"
    with pytest.raises(Exception):
        do_register(db_session, ws, uid, job.id, job.version)  # 반려 등록 차단
    job = svc.reopen(db_session, ws, uid, job.id)
    assert job.status == "needs_edit"


# ── B2C 가계부 등록·잔액 정합성 ─────────────────────
def test_register_b2c_transaction_balance(db_session, client):
    headers, ws, uid = _ws(client, "r11@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version, "idem-1")
    assert job.status == "registered"
    assert job.registered_record_type == "personal_transaction"
    db_session.refresh(acc)
    assert float(acc.balance) == 993500.0  # 1,000,000 - 6,500
    txn = db_session.get(PersonalTransaction, job.registered_record_id)
    assert txn is not None and float(txn.amount) == 6500.0


def test_register_unapproved_blocked(db_session, client):
    headers, ws, uid = _ws(client, "r12@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    with pytest.raises(Exception) as e:
        do_register(db_session, ws, uid, job.id, job.version)
    assert e.value.code == "NOT_APPROVED"
    db_session.refresh(acc)
    assert float(acc.balance) == 1000000.0  # 잔액 변화 없음


def test_register_idempotent_no_double_charge(db_session, client):
    headers, ws, uid = _ws(client, "r13@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version, "k-same")
    first_record = job.registered_record_id
    # 동일 멱등키 재시도 — 기존 결과 반환, 잔액 추가 차감 없음
    job2 = do_register(db_session, ws, uid, job.id, job.version, "k-same")
    assert job2.registered_record_id == first_record
    db_session.refresh(acc)
    assert float(acc.balance) == 993500.0
    # 다른 멱등키 재시도 — 충돌
    with pytest.raises(Exception) as e:
        do_register(db_session, ws, uid, job.id, job.version, "k-diff")
    assert e.value.code == "IDEMPOTENCY_CONFLICT"
    db_session.refresh(acc)
    assert float(acc.balance) == 993500.0


def test_card_expense_debt_separated(db_session, client):
    headers, ws, uid = _ws(client, "r14@t.dev")
    card = PersonalAccount(workspace_id=ws, name="card", type="card", balance=0, is_active=True)
    bank = PersonalAccount(workspace_id=ws, name="bank", type="bank", balance=500000, is_active=True)
    cat = PersonalCategory(workspace_id=ws, name="식비", type="expense", is_active=True)
    db_session.add(card)
    db_session.add(bank)
    db_session.add(cat)
    db_session.commit()
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction",
                    {"amount": "6500", "type": "expense", "account_id": card.id, "category_id": cat.id,
                     "txn_date": "2026-01-15"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version)
    assert job.status == "registered"
    db_session.refresh(card)
    db_session.refresh(bank)
    assert float(card.balance) == -6500.0  # 카드 부채 증가(음수 잔액 정책)
    assert float(bank.balance) == 500000.0  # 일반 자산 미변경 — 부채와 분리


# ── 승인 후 최신 데이터 재검증 ──────────────────────
def test_register_blocked_when_account_deactivated(db_session, client):
    headers, ws, uid = _ws(client, "r15@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    acc.is_active = False  # 승인 후 계좌 비활성화
    db_session.commit()
    with pytest.raises(Exception) as e:
        do_register(db_session, ws, uid, job.id, job.version)
    assert e.value.code == "VALIDATION_FAILED"
    db_session.refresh(acc)
    assert float(acc.balance) == 1000000.0  # 롤백 — 잔액 변화 없음


def test_edit_does_not_bypass_validation(db_session, client):
    """사용자가 수정했어도 검증 오류는 무시되지 않는다 — 음수 금액 수정 후 승인 차단."""
    headers, ws, uid = _ws(client, "r16@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.edit_review(db_session, ws, uid, job.id, {"amount": "-5"}, job.version)
    with pytest.raises(Exception):
        svc.approve(db_session, ws, uid, job.id, job.version)


# ── B2B 경비 등록 ──────────────────────────────────
def test_register_b2b_expense(db_session, client):
    headers, ws, uid = _ws(client, "r17@t.dev", "COMPANY")
    cat = ExpenseCategory(workspace_id=ws, name="소모품")
    cust = Customer(workspace_id=ws, name="공급사", relation="supplier", is_active=True)
    db_session.add(cat)
    db_session.add(cust)
    db_session.commit()
    m, _ = _mapping(db_session, ws, uid, "b2b_expense",
                    {"amount": "6500", "category_id": cat.id, "customer_id": cust.id,
                     "expense_date": "2026-01-15"})
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version)
    assert job.status == "registered" and job.registered_record_type == "expense"
    exp = db_session.get(Expense, job.registered_record_id)
    assert exp is not None and float(exp.amount) == 6500.0


# ── B2B 매입 초안 — 재고 미변경 ─────────────────────
def test_register_b2b_purchase_draft_no_stock_change(db_session, client):
    headers, ws, uid = _ws(client, "r18@t.dev", "COMPANY")
    cust = Customer(workspace_id=ws, name="공급사", relation="supplier", is_active=True)
    prod = Product(workspace_id=ws, sku="P1", name="부품", is_active=True, track_inventory=True)
    db_session.add(cust)
    db_session.add(prod)
    db_session.commit()
    items = [{"product_id": prod.id, "description": "부품", "qty": "100", "unit_price": "1000"}]
    m, _ = _mapping(db_session, ws, uid, "b2b_purchase_draft",
                    {"customer_id": cust.id, "order_date": "2026-01-15", "items": items},
                    doc_type="purchase_order")
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version)
    assert job.status == "registered" and job.registered_record_type == "purchase"
    p = db_session.get(Purchase, job.registered_record_id)
    assert p.status == "draft"  # 초안만 — 자동 확정 없음
    from app.db.models.b2b.inventory import InventoryMovement
    assert db_session.query(InventoryMovement).count() == 0  # 재고 변동 없음


# ── B2B 매출 견적 — 출고·수금 없음 ──────────────────
def test_register_b2b_sale_quote(db_session, client):
    headers, ws, uid = _ws(client, "r19@t.dev", "COMPANY")
    cust = Customer(workspace_id=ws, name="고객사", relation="customer", is_active=True)
    prod = Product(workspace_id=ws, sku="S1", name="상품", is_active=True, track_inventory=True)
    db_session.add(cust)
    db_session.add(prod)
    db_session.commit()
    items = [{"product_id": prod.id, "qty": "30", "unit_price": "100000"}]
    m, _ = _mapping(db_session, ws, uid, "b2b_sale_quote_draft",
                    {"customer_id": cust.id, "issue_date": "2026-01-15", "items": items},
                    doc_type="quote")
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version)
    assert job.status == "registered"
    sale = db_session.get(type(job) and __import__("app.db.models.b2b.sale", fromlist=["Sale"]).Sale,
                          job.registered_record_id)
    assert sale.status == "quote"  # 견적만 — 자동 확정 없음
    assert float(sale.total_amount) == 3300000.0  # 서버 계산: 3,000,000 + 부가세 300,000
    from app.db.models.b2b.inventory import InventoryMovement
    assert db_session.query(InventoryMovement).count() == 0  # 출고 없음


# ── B2C 문서함·중복 파일 차단 ────────────────────────
def test_register_b2c_document_and_file_link(db_session, client):
    headers, ws, uid = _ws(client, "r20@t.dev")
    m, f = _mapping(db_session, ws, uid, "b2c_document",
                    {"title": "계약서", "doc_date": "2026-01-15"}, doc_type="contract", status="validated")
    job, _ = svc.request_review(db_session, ws, uid, m.id)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version)
    assert job.status == "registered"
    doc = db_session.get(PersonalDocument, job.registered_record_id)
    assert doc.file_id == f.id  # 원본 파일 연결


# ── 롤백 원자성 — 업무 생성 후 감사 실패 시뮬레이션 ──
def test_registration_atomicity_rollback(db_session, client, monkeypatch):
    headers, ws, uid = _ws(client, "r21@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    # 감사 로그 단계에서 의도적 실패 — 전체 롤백되어야 함
    import app.services.review.adapters as adapters
    original = adapters.write_audit

    def boom(*a, **kw):
        raise RuntimeError("audit 저장 실패 시뮬레이션")

    monkeypatch.setattr(adapters, "write_audit", boom)
    with pytest.raises(Exception):
        do_register(db_session, ws, uid, job.id, job.version)
    monkeypatch.setattr(adapters, "write_audit", original)
    db_session.refresh(acc)
    assert float(acc.balance) == 1000000.0  # 잔액 롤백 — 부분 변경 없음
    assert db_session.query(PersonalTransaction).count() == 0  # 거래 레코드 롤백
    db_session.expire_all()
    job2 = db_session.get(ReviewJob, job.id)
    assert job2.status == "register_failed"  # 실패 상태 기록 — 안전한 재시도 가능


# ── 미리보기는 업무 미변경 ──────────────────────────
def test_impact_preview_no_mutation(db_session, client):
    headers, ws, uid = _ws(client, "r22@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    preview = svc.impact_preview(db_session, ws, job)
    assert preview["is_registration"] is False
    assert any("감소" in i or "부채" in i for i in preview["impacts"])
    db_session.refresh(acc)
    assert float(acc.balance) == 1000000.0  # 미리보기 후에도 잔액 동일


# ── API 계층 — viewer 차단·교차 워크스페이스 ─────────
def test_api_viewer_cannot_approve(db_session, client):
    headers, ws, uid = _ws(client, "r23@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    # viewer 사용자 생성
    from app.db.models.core import User, Membership
    v = User(email="viewer@t.dev", password_hash="x", display_name="v")
    db_session.add(v)
    db_session.flush()
    db_session.add(Membership(user_id=v.id, workspace_id=ws, role="viewer"))
    db_session.commit()
    from app.core.security import create_access_token
    tok = create_access_token(v.id, getattr(v, "token_version", 0) or 0)
    vh = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}
    r = client.post(f"/api/v1/reviews/{job.id}/approve", json={"version": job.version}, headers=vh)
    assert r.status_code == 403  # viewer 승인 차단


def test_api_cross_workspace_404(db_session, client):
    headers, ws, uid = _ws(client, "r24@t.dev")
    job, acc, cat = _b2c_ready(db_session, ws, uid)
    headers2, ws2, uid2 = _ws(client, "r25@t.dev")
    r = client.get(f"/api/v1/reviews/{job.id}", headers=headers2)
    assert r.status_code == 404  # 타 워크스페이스 검토 조회 차단


def test_api_full_flow_b2c(db_session, client):
    """API 전체 흐름 — 검토 생성→수정→재검증→승인→등록→결과 조회."""
    headers, ws, uid = _ws(client, "r26@t.dev")
    acc = PersonalAccount(workspace_id=ws, name="bank", type="bank", balance=1000000, is_active=True)
    cat = PersonalCategory(workspace_id=ws, name="식비", type="expense", is_active=True)
    db_session.add(acc)
    db_session.add(cat)
    db_session.commit()
    # AI 금액 오류 재현 — 원문 6,500인데 LLM 6,501 추출
    m, _ = _mapping(db_session, ws, uid, "b2c_transaction",
                    {"amount": "6501", "type": "expense"}, status="review",
                    errors=[])
    r = client.post("/api/v1/reviews", json={"mapping_id": m.id}, headers=headers)
    assert r.status_code == 201
    rid = r.json()["id"]
    # 사용자 수정 — 계좌·분류·금액(원문 확인 후 6,500)
    r = client.patch(f"/api/v1/reviews/{rid}", headers=headers, json={
        "edits": {"amount": "6500", "account_id": acc.id, "category_id": cat.id,
                  "txn_date": "2026-01-15"},
        "version": r.json()["version"], "reason": "원문 영수증 확인"})
    assert r.status_code == 200
    ver = r.json()["version"]
    r = client.post(f"/api/v1/reviews/{rid}/revalidate", headers=headers)
    assert r.status_code == 200
    r = client.post(f"/api/v1/reviews/{rid}/approve", json={"version": ver}, headers=headers)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    ver = r.json()["version"]
    r = client.post(f"/api/v1/reviews/{rid}/register", json={"version": ver},
                    headers={**headers, "Idempotency-Key": "flow-1"})
    assert r.status_code == 200 and r.json()["status"] == "registered"
    db_session.refresh(acc)
    assert float(acc.balance) == 993500.0
    r = client.get(f"/api/v1/reviews/{rid}/registration", headers=headers)
    assert r.json()["registered_record_type"] == "personal_transaction"
    assert r.json()["evidence"]["file_id"]  # 원본 증빙 추적


def test_api_detail_source_and_document_tags(db_session, client):
    """검토 상세는 AI 추출 원본값을 제공하고, 문서 태그 수정이 실제 문서 등록까지 보존된다."""
    headers, ws, uid = _ws(client, "r27@t.dev")
    m, _ = _mapping(db_session, ws, uid, "b2c_document", {"title": "원본 문서"}, doc_type="contract")
    analysis = db_session.get(AiAnalysis, m.ai_analysis_id)
    analysis.extracted = {"vendor_name": "테스트 거래처", "total_amount": "6501"}
    db_session.commit()
    r = client.post("/api/v1/reviews", json={"mapping_id": m.id}, headers=headers)
    assert r.status_code == 201
    rid = r.json()["id"]

    r = client.get(f"/api/v1/reviews/{rid}", headers=headers)
    assert r.status_code == 200
    assert r.json()["source"]["extracted_fields"]["vendor_name"] == "테스트 거래처"
    assert r.json()["impact_preview"]["is_registration"] is False

    r = client.patch(f"/api/v1/reviews/{rid}", headers=headers, json={
        "edits": {"title": "용역 계약서", "tags": ["계약", "2026"], "doc_category": "contract"},
        "version": r.json()["version"], "reason": "문서 메타데이터 보정"})
    assert r.status_code == 200, r.text
    assert r.json()["edited_data"]["tags"] == ["계약", "2026"]
    ver = r.json()["version"]
    r = client.post(f"/api/v1/reviews/{rid}/approve", json={"version": ver}, headers=headers)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/reviews/{rid}/register", json={"version": r.json()["version"]}, headers=headers)
    assert r.status_code == 200, r.text
    doc = db_session.get(PersonalDocument, r.json()["registered_record_id"])
    assert doc is not None and doc.tags == ["계약", "2026"]


# ── 실제 입고 시나리오 — 재고 정합성 집중 검증 ─────────────
def _stock(db, ws, product_id):
    """재고 변동 이력 합계로 현재 재고 계산 — 실제 DB 기준."""
    from sqlalchemy import func, select as _s
    from app.db.models.b2b.inventory import InventoryMovement
    total = db.scalar(_s(func.coalesce(func.sum(InventoryMovement.qty), 0)).where(
        InventoryMovement.workspace_id == ws, InventoryMovement.product_id == product_id,
        InventoryMovement.movement_type == "in"))
    out = db.scalar(_s(func.coalesce(func.sum(InventoryMovement.qty), 0)).where(
        InventoryMovement.workspace_id == ws, InventoryMovement.product_id == product_id,
        InventoryMovement.movement_type == "out"))
    return float(total or 0) - float(out or 0)


def _confirmed_purchase(db, ws, uid, qty="100"):
    """기존 업무 서비스로 발주 생성·확정 — (purchase, item, product, customer)."""
    from app.schemas.b2b import PurchaseCreate, PurchaseItemIn
    from app.services.b2b.purchases import confirm_purchase, create_purchase
    cust = Customer(workspace_id=ws, name="입고공급사", relation="supplier", is_active=True)
    prod = Product(workspace_id=ws, sku=f"RCV-{uuid.uuid4().hex[:6]}", name="입고부품",
                   is_active=True, track_inventory=True)
    db.add(cust)
    db.add(prod)
    db.commit()
    req = PurchaseCreate(customer_id=cust.id, order_date=__import__("datetime").date(2026, 1, 10),
                         items=[PurchaseItemIn(product_id=prod.id, description="입고부품",
                                               qty=qty, unit_price="1000")])
    p = create_purchase(db, ws, type("A", (), {"id": uid})(), req)
    p = confirm_purchase(db, ws, type("A", (), {"id": uid})(), p.id)
    db.refresh(p)
    item = db.query(PurchaseItem).filter(PurchaseItem.purchase_id == p.id).first()
    return p, item, prod, cust


def _receipt_review(db, ws, uid, purchase, item, qty):
    m, _ = _mapping(db, ws, uid, "b2b_purchase_receipt_candidate",
                    {"purchase_id": purchase.id, "received_date": "2026-01-20",
                     "items": [{"purchase_item_id": item.id, "qty": qty}]},
                    doc_type="receiving_report")
    job, _ = svc.request_review(db, ws, uid, m.id)
    return job


def test_receipt_two_stage_stock_consistency(db_session, client):
    """100개 발주 → 40개 입고 → 60개 입고 → 재고 100·입고 완료."""
    headers, ws, uid = _ws(client, "rc1@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    assert _stock(db_session, ws, prod.id) == 0.0  # 발주만으로는 재고 증가 없음

    # 첫 입고 40개
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version, "rcpt-1")
    assert job.status == "registered"
    assert _stock(db_session, ws, prod.id) == 40.0  # 실제 재고 40
    db_session.refresh(item)
    assert float(item.received_qty) == 40.0  # 누적 입고 40 — 잔여 60

    # 두 번째 입고 60개
    job2 = _receipt_review(db_session, ws, uid, purchase, item, "60")
    job2 = svc.approve(db_session, ws, uid, job2.id, job2.version)
    job2 = do_register(db_session, ws, uid, job2.id, job2.version, "rcpt-2")
    assert job2.status == "registered"
    assert _stock(db_session, ws, prod.id) == 100.0  # 최종 재고 100
    db_session.refresh(purchase)
    assert purchase.status == "received"  # 발주 입고 완료


def test_receipt_over_receipt_blocked(db_session, client):
    """잔여 60개인데 70개 입고 승인 차단 — 재고 변화 없음."""
    headers, ws, uid = _ws(client, "rc2@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    do_register(db_session, ws, uid, job.id, job.version)
    # 초과 입고 시도 — 70 > 잔여 60: 승인 단계 재검증에서 차단
    job2 = _receipt_review(db_session, ws, uid, purchase, item, "70")
    with pytest.raises(Exception) as e:
        svc.approve(db_session, ws, uid, job2.id, job2.version)
    assert "잔여" in str(e.value.detail) or e.value.code == "VALIDATION_ERRORS_REMAIN"
    assert _stock(db_session, ws, prod.id) == 40.0  # 재고 변화 없음


def test_receipt_blocked_after_remaining_changed(db_session, client):
    """승인 후 다른 입고가 잔여를 소진하면 등록 직전 재검증이 차단."""
    headers, ws, uid = _ws(client, "rc3@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    # 검토 A: 60개 승인
    jobA = _receipt_review(db_session, ws, uid, purchase, item, "60")
    jobA = svc.approve(db_session, ws, uid, jobA.id, jobA.version)
    # 그 사이 검토 B: 60개 먼저 등록 — 잔여 40으로 감소
    jobB = _receipt_review(db_session, ws, uid, purchase, item, "60")
    jobB = svc.approve(db_session, ws, uid, jobB.id, jobB.version)
    do_register(db_session, ws, uid, jobB.id, jobB.version)
    # A 등록 시도 — 60 > 잔여 40: 등록 직전 재검증 차단
    with pytest.raises(Exception) as e:
        do_register(db_session, ws, uid, jobA.id, jobA.version)
    assert e.value.code == "VALIDATION_FAILED"
    assert _stock(db_session, ws, prod.id) == 60.0  # B만 반영 — 이중 입고 없음


def test_receipt_duplicate_registration_no_double_stock(db_session, client):
    """동일 승인 재등록 — 재고 이중 증가 방지(응답 유실 재시도 시나리오)."""
    headers, ws, uid = _ws(client, "rc4@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    job = do_register(db_session, ws, uid, job.id, job.version, "dup-key")
    first = job.registered_record_id
    # 네트워크 유실 후 동일 키 재시도
    job2 = do_register(db_session, ws, uid, job.id, job.version, "dup-key")
    assert job2.registered_record_id == first
    assert _stock(db_session, ws, prod.id) == 40.0  # 이중 증가 없음


def test_receipt_audit_failure_full_rollback(db_session, client, monkeypatch):
    """감사 저장 실패 시 입고 기록·재고·상태 전부 롤백."""
    headers, ws, uid = _ws(client, "rc5@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    import app.services.review.adapters as adapters
    original = adapters.write_audit
    monkeypatch.setattr(adapters, "write_audit",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("감사 실패")))
    with pytest.raises(Exception):
        do_register(db_session, ws, uid, job.id, job.version)
    monkeypatch.setattr(adapters, "write_audit", original)
    db_session.expire_all()
    assert _stock(db_session, ws, prod.id) == 0.0  # 재고 롤백
    db_session.refresh(item)
    assert float(item.received_qty) == 0.0  # 누적 입고 롤백
    from app.db.models.b2b.purchase import PurchaseReceipt
    assert db_session.query(PurchaseReceipt).count() == 0  # 입고 기록 롤백
    job2 = db_session.get(ReviewJob, job.id)
    assert job2.status == "register_failed"  # registering에 갇히지 않음 — 재시도 가능


def test_receipt_register_failed_retry_recovers(db_session, client, monkeypatch):
    """등록 실패 후 원인 해결 시 재시도로 정상 등록 — registering 영구 잠금 없음."""
    headers, ws, uid = _ws(client, "rc6@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    job = svc.approve(db_session, ws, uid, job.id, job.version)
    import app.services.review.adapters as adapters
    original = adapters.write_audit
    monkeypatch.setattr(adapters, "write_audit",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("일시적 오류")))
    with pytest.raises(Exception):
        do_register(db_session, ws, uid, job.id, job.version, "retry-key")
    monkeypatch.setattr(adapters, "write_audit", original)
    # 재시도 — register_failed 상태에서 정상 등록
    db_session.expire_all()
    job = do_register(db_session, ws, uid, job.id, job.version, "retry-key")
    assert job.status == "registered"
    assert _stock(db_session, ws, prod.id) == 40.0  # 한 번만 반영


def test_receipt_cross_workspace_purchase_blocked(db_session, client):
    """타 워크스페이스 발주 참조 차단."""
    headers, ws, uid = _ws(client, "rc7@t.dev", "COMPANY")
    headers2, ws2, uid2 = _ws(client, "rc8@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws2, uid2)  # ws2의 발주
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")  # ws에서 참조 시도
    with pytest.raises(Exception):
        svc.approve(db_session, ws, uid, job.id, job.version)  # 재검증이 ws 불일치 차단
    assert _stock(db_session, ws2, prod.id) == 0.0


def test_receipt_cancelled_purchase_blocked(db_session, client):
    """취소된 발주 입고 차단."""
    headers, ws, uid = _ws(client, "rc9@t.dev", "COMPANY")
    purchase, item, prod, cust = _confirmed_purchase(db_session, ws, uid)
    from app.services.b2b.purchases import cancel_purchase
    cancel_purchase(db_session, ws, type("A", (), {"id": uid})(), purchase.id)
    job = _receipt_review(db_session, ws, uid, purchase, item, "40")
    with pytest.raises(Exception) as e:
        svc.approve(db_session, ws, uid, job.id, job.version)
    assert e.value.code == "VALIDATION_ERRORS_REMAIN"
    assert _stock(db_session, ws, prod.id) == 0.0
