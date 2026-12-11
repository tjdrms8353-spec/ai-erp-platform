"""연동 API(/api/erp/v1) 핵심 검증 — 인증·기업 격리·스냅샷·페이지네이션."""
import os
import pytest
from fastapi.testclient import TestClient

os.environ["ERP_INTEGRATION_TOKEN"] = "test-token"
os.environ["ERP_INTEGRATION_ALLOWED_COMPANY_IDS"] = "2,28"
from app.main import app  # noqa: E402

client = TestClient(app)
H = {"Authorization": "Bearer test-main-token"}
WS = None


def _ensure_test_client():
    """테스트 전용 클라이언트 upsert — 실행 중인 서버가 legacy 해시를 갱신해도 테스트가 독립적으로 동작하도록 한다."""
    from app.db.session import SessionLocal
    from app.db.models.integration import IntegrationClient
    from app.api.v1.integration import _token_hash
    db = SessionLocal()
    row = db.query(IntegrationClient).filter_by(name="test-main-client").first()
    if row is None:
        row = IntegrationClient(name="test-main-client", token_hash=_token_hash("test-main-token"), rate_limit_per_minute=60)
        db.add(row)
    row.token_hash = _token_hash("test-main-token")
    row.allowed_workspace_ids = [2, 28]
    row.expires_at = None
    row.revoked_at = None
    db.commit()
    db.close()


_ensure_test_client()


def _company_ws():
    from app.db.session import SessionLocal
    from sqlalchemy import text
    db = SessionLocal()
    row = db.execute(text("SELECT id FROM workspaces WHERE type IN ('COMPANY','SOLE_PROPRIETOR') AND deleted_at IS NULL LIMIT 1")).first()
    db.close()
    return str(row[0]) if row else None


def test_auth_required():
    assert client.get("/api/erp/v1/capabilities", params={"company_id": "1"}).status_code in (401, 503)


def test_wrong_token_rejected():
    r = client.get("/api/erp/v1/capabilities", params={"company_id": "1"},
                   headers={"Authorization": "Bearer wrong"})
    assert r.status_code in (401, 503)


def test_capabilities_structure():
    ws = _company_ws()
    if not ws:
        pytest.skip("기업 워크스페이스 없음")
    r = client.get("/api/erp/v1/capabilities", params={"company_id": ws}, headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == "1.0" and len(body["datasets"]) == 32
    statuses = {v["status"] for v in body["datasets"].values()}
    assert statuses <= {"available", "partial", "unsupported", "error"}


def test_unknown_company_404():
    r = client.get("/api/erp/v1/capabilities", params={"company_id": "999999"}, headers=H)
    assert r.status_code == 404


def test_snapshot_area_flow_and_isolation():
    ws = _company_ws()
    if not ws:
        pytest.skip("기업 워크스페이스 없음")
    snap = client.get("/api/erp/v1/snapshots/latest", params={"company_id": ws}, headers=H).json()
    sid = snap["snapshot_id"]
    r = client.get("/api/erp/v1/areas/orders", params={"company_id": ws, "snapshot_id": sid, "limit": 5}, headers=H)
    assert r.status_code == 200
    body = r.json()
    assert set(body["pagination"]) >= {"offset", "limit", "total_filtered", "has_more", "next_offset"}
    for rec in body["records"]:
        assert "dataset_id" in rec
    # 잘못된 스냅샷 404
    assert client.get("/api/erp/v1/areas/orders", params={"company_id": ws, "snapshot_id": "bad"}, headers=H).status_code == 404
    # 타 기업 스냅샷 접근 — company_id 불일치 시 403
    r2 = client.get("/api/erp/v1/areas/orders", params={"company_id": "999999", "snapshot_id": sid}, headers=H)
    assert r2.status_code in (403, 404)
    # 빈 영역도 정상 200 — 정상 0건과 오류 구분(production은 전부 unsupported라 항상 비어 있음)
    r3 = client.get("/api/erp/v1/areas/production_quality_delivery", params={"company_id": ws, "snapshot_id": sid}, headers=H)
    assert r3.status_code == 200
    assert r3.json()["records"] == []
    # cash_flow는 수금·비용 실데이터로 부분 지원 — unsupported가 아닌 구조만 확인
    r4 = client.get("/api/erp/v1/areas/cash_flow", params={"company_id": ws, "snapshot_id": sid}, headers=H)
    assert r4.status_code == 200
    assert isinstance(r4.json()["records"], list)
    assert r4.json()["metadata"]["datasets"]["cash_accounts"]["status"] == "unsupported"
    assert r4.json()["metadata"]["datasets"]["cash_flow_events"]["status"] == "partial"


def _ws_by_type(ws_type):
    from app.db.session import SessionLocal
    from sqlalchemy import text
    db = SessionLocal()
    row = db.execute(text("SELECT id FROM workspaces WHERE type=:t AND deleted_at IS NULL LIMIT 1"), {"t": ws_type}).first()
    db.close()
    return str(row[0]) if row else None


def test_unmapped_company_and_personal_workspace_forbidden():
    # 3번 COMPANY는 legacy 허용 목록(2,28)에 없어야 한다.
    r = client.get("/api/erp/v1/capabilities", params={"company_id": "3"}, headers=H)
    assert r.status_code in (403, 404)
    personal = _ws_by_type("PERSONAL")
    if personal:
        r = client.get("/api/erp/v1/capabilities", params={"company_id": personal}, headers=H)
        assert r.status_code == 403


def test_expired_or_revoked_token_rejected():
    from datetime import timedelta
    from app.db.session import SessionLocal
    from app.db.models.integration import IntegrationClient, utcnow_naive
    from app.api.v1.integration import _token_hash
    db = SessionLocal()
    client_row = db.query(IntegrationClient).filter_by(token_hash=_token_hash("expired-token")).first()
    if client_row is None:
        client_row = IntegrationClient(name="test-expired-client", token_hash=_token_hash("expired-token"), allowed_workspace_ids=[2], rate_limit_per_minute=60)
        db.add(client_row)
    client_row.allowed_workspace_ids = [2]
    client_row.expires_at = utcnow_naive() - timedelta(minutes=1)
    client_row.revoked_at = None
    db.commit(); db.close()
    r = client.get("/api/erp/v1/capabilities", params={"company_id": "2"}, headers={"Authorization": "Bearer expired-token"})
    assert r.status_code == 401

    db = SessionLocal()
    revoked = db.query(IntegrationClient).filter_by(token_hash=_token_hash("revoked-token")).first()
    if revoked is None:
        revoked = IntegrationClient(name="test-revoked-client", token_hash=_token_hash("revoked-token"), allowed_workspace_ids=[2], rate_limit_per_minute=60)
        db.add(revoked)
    revoked.allowed_workspace_ids = [2]
    revoked.expires_at = None
    revoked.revoked_at = utcnow_naive()
    db.commit(); db.close()
    r = client.get("/api/erp/v1/capabilities", params={"company_id": "2"}, headers={"Authorization": "Bearer revoked-token"})
    assert r.status_code == 401


def test_snapshot_owner_client_isolation():
    ws = _company_ws()
    if not ws:
        pytest.skip("기업 워크스페이스 없음")
    snap = client.get("/api/erp/v1/snapshots/latest", params={"company_id": ws}, headers=H).json()
    sid = snap["snapshot_id"]
    from app.db.session import SessionLocal
    from app.db.models.integration import IntegrationClient
    from app.api.v1.integration import _token_hash
    db = SessionLocal()
    other = db.query(IntegrationClient).filter_by(token_hash=_token_hash("other-token")).first()
    if other is None:
        other = IntegrationClient(name="test-other-client", token_hash=_token_hash("other-token"), allowed_workspace_ids=[int(ws)], rate_limit_per_minute=60)
        db.add(other)
    other.allowed_workspace_ids = [int(ws)]
    other.expires_at = None
    other.revoked_at = None
    db.commit(); db.close()
    r = client.get("/api/erp/v1/areas/orders", params={"company_id": ws, "snapshot_id": sid}, headers={"Authorization": "Bearer other-token"})
    assert r.status_code == 403


def test_rate_limit_db_backed():
    """DB 공유 카운터 기반 요청 제한 — 한도 이내 200/403/404, 초과 시 429."""
    from app.db.session import SessionLocal
    from app.db.models.integration import IntegrationClient
    from app.api.v1.integration import _token_hash
    from sqlalchemy import text
    db = SessionLocal()
    row = db.query(IntegrationClient).filter_by(name="test-rate-client").first()
    if row is None:
        row = IntegrationClient(name="test-rate-client", token_hash=_token_hash("rate-test-token"), rate_limit_per_minute=2)
        db.add(row)
    row.token_hash = _token_hash("rate-test-token")
    row.allowed_workspace_ids = [2, 28]
    row.rate_limit_per_minute = 2
    row.expires_at = None
    row.revoked_at = None
    db.commit()
    # 이전 테스트 실행의 카운터가 같은 분에 남아 있을 수 있으므로 테스트 대상 클라이언트만 초기화한다.
    db.execute(text("DELETE FROM integration_rate_windows WHERE client_id = :c"), {"c": row.id})
    db.commit()
    db.close()
    h = {"Authorization": "Bearer rate-test-token"}
    r1 = client.get("/api/erp/v1/capabilities", params={"company_id": "2"}, headers=h)
    r2 = client.get("/api/erp/v1/capabilities", params={"company_id": "2"}, headers=h)
    assert r1.status_code == 200 and r2.status_code == 200
    r3 = client.get("/api/erp/v1/capabilities", params={"company_id": "2"}, headers=h)
    assert r3.status_code == 429
    # 테스트 종료 후 다른 실행에 영향 없도록 한도와 카운터를 정리한다.
    db = SessionLocal()
    row = db.query(IntegrationClient).filter_by(name="test-rate-client").first()
    db.execute(text("DELETE FROM integration_rate_windows WHERE client_id = :c"), {"c": row.id})
    db.commit()
    db.close()


def test_integration_audit_logged_without_token():
    ws = _company_ws()
    if not ws:
        pytest.skip("기업 워크스페이스 없음")
    client.get("/api/erp/v1/capabilities", params={"company_id": ws}, headers=H)
    from app.db.session import SessionLocal
    from sqlalchemy import text
    db = SessionLocal()
    row = db.execute(text("SELECT summary FROM audit_logs WHERE action='integration_api_access' ORDER BY id DESC LIMIT 1")).first()
    db.close()
    assert row is not None
    summary = str(row[0])
    assert "test-main-token" not in summary and "Bearer" not in summary
