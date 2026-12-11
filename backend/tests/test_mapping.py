"""4단계-4 매핑 테스트 — 매칭·검증·중복·보안. 실제 업무 데이터 미변경 검증 포함."""
import pytest
from sqlalchemy import select

from app.db.models.analysis import AiAnalysis
from app.db.models.b2b.customer import Customer
from app.db.models.b2b.expense import Expense
from app.db.models.b2b.product import Product
from app.db.models.b2b.purchase import Purchase, PurchaseItem
from app.db.models.b2c.account import PersonalAccount, PersonalCategory, PersonalTransaction
from app.db.models.mapping import DocumentType, MappingJob
from app.services.mapping import service as svc
from app.services.mapping.matchers import match_customer, match_product
from app.services.mapping.personal_matchers import match_account, match_personal_category
from app.services.mapping.registry import get_target, targets_for
from app.services.mapping.validators import validate_amounts, validate_date_value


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


def _mkws(db, ws_type="COMPANY"):
    """매처 단위 테스트용 실제 workspace 생성 — FK 제약 충족."""
    import uuid
    from app.db.models.core import User, Workspace
    u = User(email=f"mkt-{uuid.uuid4().hex[:8]}@t.dev", password_hash="x", display_name="t")
    db.add(u)
    db.flush()
    ws = Workspace(name="t", type=ws_type, owner_id=u.id)
    db.add(ws)
    db.commit()
    return ws.id


def _ws(db_session, client, email="map@example.com", ws_type="COMPANY"):
    """사용자+워크스페이스 준비 — 기존 헬퍼 패턴 재사용."""
    pw = "password123"
    client.post("/api/v1/auth/register", json={
        "email": email, "password": pw, "display_name": "t", "workspace_type": ws_type})
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    ws = me["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}, ws, me["id"]


def _analysis(db_session, ws, uid, extracted, doc_type="receipt", status="completed"):
    """테스트용 분석 결과 직접 생성(LLM 호출 없음 — 저장된 결과 재사용 시나리오)."""
    from app.db.models.files import UploadedFile
    from app.db.models.ocr import OcrJob
    import uuid
    f = UploadedFile(workspace_id=ws, uploader_id=uid, original_name="t.png",
                     storage_key=uuid.uuid4().hex, mime_type="image/png", extension="png", size=100,
                     sha256=f"sha-{uuid.uuid4().hex[:16]}", status="ready")
    db_session.add(f)
    db_session.flush()
    ocr = OcrJob(workspace_id=ws, uploaded_file_id=f.id, requester_id=uid, status="completed",
                 settings_key=f"k{f.id}", full_text="테스트 원문")
    db_session.add(ocr)
    db_session.flush()
    a = AiAnalysis(workspace_id=ws, uploaded_file_id=f.id, ocr_job_id=ocr.id, requester_id=uid,
                   status=status, provider="rules", model="", analysis_key=f"ak{ocr.id}",
                   doc_type=doc_type, extracted=extracted, evidence={}, warnings=[])
    db_session.add(a)
    db_session.commit()
    return a


def _customer(db, ws, name, biz_no=None, relation="supplier", active=True):
    c = Customer(workspace_id=ws, name=name, biz_no=biz_no, relation=relation, is_active=active)
    db.add(c)
    db.commit()
    return c


def _product(db, ws, sku, name, active=True, track=True):
    p = Product(workspace_id=ws, sku=sku, name=name, is_active=active, track_inventory=track)
    db.add(p)
    db.commit()
    return p


# ── document_types 시드 ─────────────────────────────
def test_seed_document_types_creates_9_system_types(db_session):
    created = svc.seed_document_types(db_session)
    assert created == 9
    rows = list(db_session.scalars(select(DocumentType).where(DocumentType.workspace_id.is_(None))).all())
    assert len(rows) == 9
    assert all(r.is_system for r in rows)
    # 중복 시드 방지
    assert svc.seed_document_types(db_session) == 0
    assert db_session.scalar(select(DocumentType).where(
        DocumentType.workspace_id.is_(None), DocumentType.code == "receipt")).required_fields


def test_target_registry_whitelist():
    # 임의 테이블·SQL·코드 경로는 허용 목록에 없음
    assert get_target("users") is None
    assert get_target("'; DROP TABLE--") is None
    assert get_target("app.services.b2b.sales.create_sale") is None
    t = get_target("b2b_expense")
    assert t and t["module"] == "expenses" and t["supported"] is True
    # 기업 워크스페이스에서는 개인 가계부 대상이 나오지 않음
    assert [x["code"] for x in targets_for("receipt", "COMPANY")] == ["b2b_expense"]
    assert [x["code"] for x in targets_for("receipt", "PERSONAL")] == ["b2c_transaction"]


# ── 거래처 매칭 ─────────────────────────────────────
def test_customer_bizno_exact_match(db_session):
    ws = _mkws(db_session)
    c = _customer(db_session, ws, "테스트상사", "123-45-67890")
    r = match_customer(db_session, ws, "테스트상사", "123-45-67890", required_role="supplier")
    assert r["status"] == "matched" and r["matched"]["id"] == c.id and r["method"] == "bizno_exact"


def test_customer_name_conflict_with_bizno_needs_review(db_session):
    ws = _mkws(db_session)
    _customer(db_session, ws, "가나다상사", "123-45-67890")
    # 사업자번호는 일치하지만 이름이 완전히 다름 → 자동 확정 금지
    r = match_customer(db_session, ws, "전혀다른상호", "123-45-67890", required_role="supplier")
    assert r["status"] == "review" and r["review_required"] is True


def test_customer_duplicate_names_not_auto_selected(db_session):
    ws = _mkws(db_session)
    _customer(db_session, ws, "동명상사")
    _customer(db_session, ws, "동명상사")
    r = match_customer(db_session, ws, "동명상사", None, required_role="supplier")
    assert r["status"] == "review" and len(r["candidates"]) == 2
    assert r["matched"] is None  # 첫 번째를 자동 선택하지 않음


def test_customer_role_validation(db_session):
    ws = _mkws(db_session)
    c = _customer(db_session, ws, "고객전용", "111-11-11111", relation="customer")
    r = match_customer(db_session, ws, "고객전용", "111-11-11111", required_role="supplier")
    assert r["status"] == "blocked"  # 매입에 고객사 전용 거래처 사용 불가
    r2 = match_customer(db_session, ws, "고객전용", "111-11-11111", required_role="customer")
    assert r2["status"] == "matched"


def test_customer_inactive_blocked(db_session):
    ws = _mkws(db_session)
    _customer(db_session, ws, "비활성상사", "222-22-22222", active=False)
    r = match_customer(db_session, ws, "비활성상사", "222-22-22222", required_role="supplier")
    assert r["status"] == "blocked"


def test_customer_not_found_never_auto_creates(db_session):
    ws = _mkws(db_session)
    _customer(db_session, ws, "다른상사")
    before = db_session.scalar(select(Customer).where(Customer.workspace_id == ws)).id
    r = match_customer(db_session, ws, "없는상사", "999-99-99999", required_role="supplier")
    assert r["status"] in ("not_found", "review")
    count = len(list(db_session.scalars(select(Customer).where(Customer.workspace_id == ws)).all()))
    assert count == 1  # 자동 생성되지 않음


def test_customer_similar_candidates_not_confirmed(db_session):
    ws = _mkws(db_session)
    _customer(db_session, ws, "한국전자상사")
    r = match_customer(db_session, ws, "한국전자 상사 주식회사", None, required_role="supplier")
    # 정규화 일치 또는 유사 후보 — 어느 쪽이든 자동 확정(matched 상태)이 아님
    assert r["status"] == "review"


def test_cross_workspace_customers_not_visible(db_session):
    wsa = _mkws(db_session)
    wsb = _mkws(db_session)
    c = _customer(db_session, wsa, "격리상사", "123-45-67890")
    r = match_customer(db_session, wsb, "격리상사", "123-45-67890", required_role="supplier")
    assert r["matched"] is None or r["matched"]["id"] != c.id


# ── 상품 매칭 ───────────────────────────────────────
def test_product_code_exact(db_session):
    ws = _mkws(db_session)
    p = _product(db_session, ws, "SKU-1", "볼트")
    r = match_product(db_session, ws, {"name": "볼트", "code": "SKU-1"})
    assert r["status"] == "matched" and r["matched"]["id"] == p.id


def test_product_code_name_conflict_review(db_session):
    ws = _mkws(db_session)
    _product(db_session, ws, "SKU-1", "볼트")
    r = match_product(db_session, ws, {"name": "너트", "code": "SKU-1"})
    assert r["status"] == "review"


def test_product_inactive_blocked(db_session):
    ws = _mkws(db_session)
    _product(db_session, ws, "SKU-2", "너트", active=False)
    r = match_product(db_session, ws, {"name": "너트", "code": "SKU-2"})
    assert r["status"] == "blocked"


def test_product_track_inventory_flag(db_session):
    ws = _mkws(db_session)
    _product(db_session, ws, "SKU-3", "용역서비스", track=False)
    r = match_product(db_session, ws, {"name": "용역서비스"})
    assert r["status"] == "matched" and r["matched"]["track_inventory"] is False


# ── 금액 검증 ───────────────────────────────────────
def test_amount_validation_correct():
    r = validate_amounts({"supply_amount": 10000, "tax_amount": 1000, "total_amount": 11000,
                          "items": [{"name": "a", "quantity": 2, "unit_price": 5000, "amount": 10000}]})
    assert r["valid"] is True and not r["errors"]


def test_amount_validation_detects_llm_math_error():
    # qwen3:4b가 관찰된 오류 유형 — 합계 6501(실제 6500)
    r = validate_amounts({"supply_amount": 6500, "total_amount": 6501, "tax_amount": None,
                          "items": [{"name": "사과", "quantity": 2, "unit_price": 2000, "amount": 4000}]})
    assert r["warnings"] or not r["valid"]  # 불일치 감지 — 자동 수정 아님


def test_amount_negative_blocked():
    r = validate_amounts({"total_amount": -100})
    assert r["valid"] is False and r["errors"]


def test_date_validation_20226_not_corrected():
    ok, msg = validate_date_value("20226-12-15")
    assert ok is False and "수정하지 않" in msg
    ok2, _ = validate_date_value("2026-02-30")
    assert ok2 is False  # 존재하지 않는 날짜
    ok3, _ = validate_date_value("2026-12-15")
    assert ok3 is True


# ── 개인 계좌·카테고리 ──────────────────────────────
def test_account_multiple_cards_require_selection(db_session):
    ws = _mkws(db_session)
    for name in ("카드A", "카드B"):
        db_session.add(PersonalAccount(workspace_id=ws, name=name, type="card"))
    db_session.commit()
    r = match_account(db_session, ws, "신용카드")
    assert r["status"] == "select_required" and len(r["candidates"]) == 2 and r["matched"] is None


def test_account_inactive_excluded(db_session):
    ws = _mkws(db_session)
    db_session.add(PersonalAccount(workspace_id=ws, name="옛날카드", type="card", is_active=False))
    db_session.add(PersonalAccount(workspace_id=ws, name="현재카드", type="card"))
    db_session.commit()
    r = match_account(db_session, ws, "카드")
    assert len(r["candidates"]) == 1 and len(r["inactive_excluded"]) == 1


def test_category_type_mismatch_excluded(db_session):
    ws = _mkws(db_session)
    db_session.add(PersonalCategory(workspace_id=ws, name="월급", type="income"))
    db_session.add(PersonalCategory(workspace_id=ws, name="식비", type="expense"))
    db_session.commit()
    r = match_personal_category(db_session, ws, "김밥식당", [], txn_type="expense")
    names = [c["name"] for c in r["candidates"]]
    assert "월급" not in names and "식비" in names
    assert any(x["name"] == "월급" for x in r["excluded_type_mismatch"])


def test_category_keyword_suggestion_needs_review(db_session):
    ws = _mkws(db_session)
    db_session.add(PersonalCategory(workspace_id=ws, name="식비", type="expense"))
    db_session.commit()
    r = match_personal_category(db_session, ws, "맛있는식당", [], txn_type="expense")
    assert r["status"] == "review" and r["matched"]["name"] == "식비"  # 추천이지만 확정 아님


# ── 매핑 서비스 통합 ────────────────────────────────
def test_mapping_b2c_receipt_validated(db_session, client):
    h, ws, uid = _ws(db_session, client, "b2c1@example.com", "PERSONAL")
    db_session.add(PersonalAccount(workspace_id=ws, name="내카드", type="card"))
    db_session.commit()
    a = _analysis(db_session, ws, uid, {
        "vendor_name": "테스트마트", "doc_date": "2026-12-01", "total_amount": 6500,
        "items": [], "payment_method": "카드",
    }, doc_type="receipt")
    job, reused = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.target_code == "b2c_transaction"
    assert job.status in ("review", "validated")  # 계좌/분류 확인 필요 시 review
    assert job.mapped_data.get("type", {}).get("value") == "expense"
    # 실제 가계부 미변경 확인
    assert db_session.scalar(select(PersonalTransaction).where(
        PersonalTransaction.workspace_id == ws)) is None


def test_mapping_reuse_same_input(db_session, client):
    h, ws, uid = _ws(db_session, client, "reuse@example.com", "PERSONAL")
    a = _analysis(db_session, ws, uid, {"total_amount": 1000, "doc_date": "2026-12-01"}, doc_type="receipt")
    job1, reused1 = svc.request_mapping(db_session, ws, uid, a.id)
    job2, reused2 = svc.request_mapping(db_session, ws, uid, a.id)
    if job1.target_code:  # 대상이 결정된 경우에만 재사용 키 유효
        assert reused2 is True and job2.id == job1.id


def test_mapping_remap_creates_history(db_session, client):
    h, ws, uid = _ws(db_session, client, "remap@example.com", "PERSONAL")
    a = _analysis(db_session, ws, uid, {"total_amount": 1000, "doc_date": "2026-12-01"}, doc_type="receipt")
    job1, _ = svc.request_mapping(db_session, ws, uid, a.id)
    if job1.target_code:
        job2, reused = svc.request_mapping(db_session, ws, uid, a.id, force=True)
        assert reused is False and job2.id != job1.id  # 원본 보존, 새 이력


def test_mapping_b2b_receipt_expense_no_data_change(db_session, client):
    h, ws, uid = _ws(db_session, client, "b2b1@example.com", "COMPANY")
    _customer(db_session, ws, "테스트상사", "123-45-67890", relation="both")
    a = _analysis(db_session, ws, uid, {
        "vendor_name": "테스트상사", "business_number": "123-45-67890",
        "doc_date": "2026-12-01", "total_amount": 11000,
        "supply_amount": 10000, "tax_amount": 1000, "items": [],
    }, doc_type="receipt")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.target_code == "b2b_expense"
    # 경비 데이터 미생성 확인
    assert db_session.scalar(select(Expense).where(Expense.workspace_id == ws)) is None
    # 거래처 매칭은 수행됨
    cm = job.candidates.get("customer", {})
    assert cm.get("matched") or cm.get("candidates")


def test_mapping_purchase_direction_unknown_review(db_session, client):
    h, ws, uid = _ws(db_session, client, "dir@example.com", "COMPANY")
    # 기업 식별 정보 없음 + 거래처 미등록 → 방향 불명 → 대상 미결정
    a = _analysis(db_session, ws, uid, {
        "vendor_name": "알수없는발행처", "doc_number": "PO-1", "total_amount": 5000,
    }, doc_type="statement")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.direction == "unknown"
    assert job.target_code is None or job.status in ("review", "failed")
    # 매출·매입 데이터 미변경
    assert db_session.scalar(select(Purchase).where(Purchase.workspace_id == ws)) is None


def test_mapping_invalid_date_review(db_session, client):
    h, ws, uid = _ws(db_session, client, "bdate@example.com", "COMPANY")
    _customer(db_session, ws, "테스트상사", "123-45-67890", relation="both")
    a = _analysis(db_session, ws, uid, {
        "vendor_name": "테스트상사", "doc_date": "20226-12-15", "total_amount": 6500,
    }, doc_type="receipt")
    # sv1은 무효 날짜를 null로 차단하므로 extracted에는 None — 필수 필드 누락으로 실패/검토
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.status in ("review", "failed")


def test_mapping_failed_analysis_rejected(db_session, client):
    h, ws, uid = _ws(db_session, client, "faila@example.com", "PERSONAL")
    a = _analysis(db_session, ws, uid, {"total_amount": 100}, status="failed")
    from app.core.exceptions import AppError
    with pytest.raises(AppError) as exc:
        svc.request_mapping(db_session, ws, uid, a.id)
    assert exc.value.code == "ANALYSIS_UNAVAILABLE"


def test_receiving_report_over_quantity_error(db_session, client):
    h, ws, uid = _ws(db_session, client, "recv@example.com", "COMPANY")
    cust = _customer(db_session, ws, "공급사", "111-11-11111")
    prod = _product(db_session, ws, "P-1", "볼트")
    po = Purchase(workspace_id=ws, customer_id=cust.id, doc_no="PO-100", status="ordered")
    db_session.add(po)
    db_session.flush()
    db_session.add(PurchaseItem(purchase_id=po.id, product_id=prod.id, qty=100, unit_price=1000,
                                amount=100000, received_qty=90, description="볼트"))
    db_session.commit()
    a = _analysis(db_session, ws, uid, {
        "doc_number": "PO-100", "doc_date": "2026-12-01",
        "items": [{"name": "볼트", "quantity": 20}],  # 잔여 10개인데 20개 입고 → 초과 오류
    }, doc_type="receiving_report")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.target_code == "b2b_purchase_receipt_candidate"
    assert job.status == "failed"
    assert any("초과" in e for e in job.errors)


def test_receiving_report_cancelled_purchase_blocked(db_session, client):
    h, ws, uid = _ws(db_session, client, "recv2@example.com", "COMPANY")
    cust = _customer(db_session, ws, "공급사", "111-11-11111")
    po = Purchase(workspace_id=ws, customer_id=cust.id, doc_no="PO-200", status="cancelled")
    db_session.add(po)
    db_session.commit()
    a = _analysis(db_session, ws, uid, {"doc_number": "PO-200", "doc_date": "2026-12-01", "items": []},
                  doc_type="receiving_report")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.status == "failed"


def test_duplicate_expense_detection(db_session, client):
    from datetime import date
    h, ws, uid = _ws(db_session, client, "dup@example.com", "COMPANY")
    cust = _customer(db_session, ws, "테스트상사", "123-45-67890", relation="both")
    cat = db_session.scalar(select(Expense).where(Expense.workspace_id == ws))
    from app.db.models.b2b.expense import ExpenseCategory
    ec = ExpenseCategory(workspace_id=ws, name="기타", is_system=False)
    db_session.add(ec)
    db_session.flush()
    db_session.add(Expense(workspace_id=ws, category_id=ec.id, expense_date=date(2026, 12, 1),
                           amount=6500, payee="테스트상사"))
    db_session.commit()
    a = _analysis(db_session, ws, uid, {
        "vendor_name": "테스트상사", "doc_date": "2026-12-01", "total_amount": 6500,
    }, doc_type="receipt")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.duplicates["level"] in ("confirmed_duplicate", "possible_duplicate")
    assert job.status == "review"  # 중복 의심은 반드시 검토


def test_original_analysis_not_modified(db_session, client):
    h, ws, uid = _ws(db_session, client, "orig@example.com", "PERSONAL")
    original = {"total_amount": 9999, "doc_date": "2026-12-01", "vendor_name": "원본보존"}
    a = _analysis(db_session, ws, uid, dict(original), doc_type="receipt")
    svc.request_mapping(db_session, ws, uid, a.id)
    db_session.refresh(a)
    assert a.extracted["total_amount"] == 9999 and a.extracted["vendor_name"] == "원본보존"


def test_unsupported_doc_type_company(db_session, client):
    h, ws, uid = _ws(db_session, client, "unsup@example.com", "COMPANY")
    a = _analysis(db_session, ws, uid, {"total_amount": 100}, doc_type="contract")
    job, _ = svc.request_mapping(db_session, ws, uid, a.id)
    assert job.target_code is None and job.status == "failed"  # 기업 계약 관리 미구현 — 보관 후보 표시 안 함


# ── API 보안 ────────────────────────────────────────
def test_api_viewer_cannot_map(db_session, client):
    h, ws, uid = _ws(db_session, client, "owner1@example.com", "PERSONAL")
    a = _analysis(db_session, ws, uid, {"total_amount": 100, "doc_date": "2026-12-01"}, doc_type="receipt")
    # viewer 추가
    from app.db.models.core import Membership
    pw = "password123"
    client.post("/api/v1/auth/register", json={"email": "viewer1@example.com", "password": pw,
                                               "display_name": "v", "workspace_type": "PERSONAL"})
    tok_v = client.post("/api/v1/auth/login", json={"email": "viewer1@example.com", "password": pw}).json()["access_token"]
    vid = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_v}"}).json()["id"]
    db_session.add(Membership(workspace_id=ws, user_id=vid, role="viewer"))
    db_session.commit()
    hv = {"Authorization": f"Bearer {tok_v}", "X-Workspace-Id": str(ws)}
    r = client.post(f"/api/v1/mapping/analyses/{a.id}", headers=hv)
    assert r.status_code == 403


def test_api_cross_workspace_blocked(db_session, client):
    h, ws, uid = _ws(db_session, client, "ws1@example.com", "PERSONAL")
    a = _analysis(db_session, ws, uid, {"total_amount": 100, "doc_date": "2026-12-01"}, doc_type="receipt")
    h2, ws2, uid2 = _ws(db_session, client, "ws2@example.com", "PERSONAL")
    r = client.post(f"/api/v1/mapping/analyses/{a.id}", headers=h2)
    assert r.status_code == 404  # 다른 워크스페이스 분석 — 존재 자체를 숨김


def test_api_targets_listed(db_session, client):
    h, ws, uid = _ws(db_session, client, "tgt@example.com", "COMPANY")
    r = client.get("/api/v1/mapping/targets", headers=h)
    assert r.status_code == 200
    codes = [t["code"] for t in r.json()]
    assert "b2b_expense" in codes and "b2c_transaction" not in codes


def test_api_document_types_seeded_on_read(db_session, client):
    h, ws, uid = _ws(db_session, client, "dt@example.com", "PERSONAL")
    r = client.get("/api/v1/mapping/document-types", headers=h)
    assert r.status_code == 200
    codes = [d["code"] for d in r.json()]
    assert len([c for c in codes if c in ("receipt", "contract", "general")]) == 3


def test_api_unauthenticated_blocked(client):
    r = client.get("/api/v1/mapping/targets", headers={"X-Workspace-Id": "1"})
    assert r.status_code in (401, 403, 422)
