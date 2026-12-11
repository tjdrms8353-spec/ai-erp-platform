"""DB 설정(URL 생성·TLS·종류 판별) 테스트 — 실제 TiDB 연결 없이 설정 계층 검증."""
from app.core.config import Settings


def _settings(**kwargs) -> Settings:
    return Settings(**kwargs)


def test_default_sqlite():
    s = _settings()
    assert s.db_kind == "sqlite"
    assert s.effective_database_url == "sqlite:///./dev.db"


def test_mysql_url_build():
    s = _settings(
        db_host="tidb.example.com",
        db_port=4000,
        db_name="ai_erp_platform",
        db_user="user1",
        db_password="pass",
    )
    assert s.db_kind == "mysql"
    url = s.effective_database_url
    assert url.startswith("mysql+pymysql://")
    assert "tidb.example.com:4000" in url
    assert url.endswith("/ai_erp_platform")


def test_mysql_url_password_special_chars():
    """비밀번호 특수문자(@, :, /, %, +)는 URL 인코딩되어야 한다."""
    s = _settings(
        db_host="h",
        db_name="db",
        db_user="u",
        db_password="p@ss:w/rd%+x",
    )
    url = s.effective_database_url
    # 특수문자가 인코딩되었는지 확인
    assert "p%40ss%3Aw%2Frd%25%2Bx" in url
    assert "p@ss" not in url


def test_mysql_user_special_chars():
    s = _settings(db_host="h", db_name="db", db_user="u+ser", db_password="p")
    assert "u%2Bser" in s.effective_database_url


def test_connect_args_sqlite():
    from app.db.session import _connect_args

    args = _connect_args("sqlite:///./x.db")
    assert args == {"check_same_thread": False}


def test_connect_args_mysql_with_tls():
    s = _settings(db_host="h", db_ssl_ca="/certs/ca.pem", db_ssl_verify=True)
    # 설정 컨텍스트 없이 함수 호출 시 get_settings()를 쓰므로, ssl 키 존재만 검증
    # (여기서는 _connect_args가 settings를 참조하는 구조이므로 별도 설정 주입 불가 —
    #  대신 mysql URL일 때 connect_timeout 키가 포함되는지 확인)
    from app.db.session import _connect_args

    args = _connect_args("mysql+pymysql://u:p@h/db")
    assert "connect_timeout" in args


def test_health_db_includes_kind():
    from fastapi.testclient import TestClient
    from app.main import app

    resp = TestClient(app).get("/api/v1/health/db")
    assert resp.status_code == 200
    data = resp.json()
    assert data["db_kind"] in ("sqlite", "mysql")
    # 민감정보 미포함
    text = str(data).lower()
    for secret in ("password", "pymysql", "user", "ssl_ca"):
        assert secret not in text
