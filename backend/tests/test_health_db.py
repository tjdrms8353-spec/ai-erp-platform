"""DB 헬스체크 API 테스트."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_app_health_no_db_info():
    """/health는 앱 상태만 반환하며 DB 상태를 포함하지 않는다."""
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "db" not in data
    # 민감정보 미포함
    assert "password" not in str(data).lower()
    assert "localhost" not in str(data).lower() or "url" not in str(data).lower()


def test_db_health_returns_status_field():
    """/health/db는 db 상태 필드를 반환한다(성공/실패 각각 허용)."""
    resp = client.get("/api/v1/health/db")
    assert resp.status_code == 200
    data = resp.json()
    assert "db" in data
    assert data["db"] in ("connected", "disconnected")
    assert data["status"] in ("ok", "error")
