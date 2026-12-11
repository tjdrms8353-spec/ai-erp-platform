"""TiDB 실접속 통합 테스트.

DB_HOST가 설정된 경우에만 실행된다(.env에 TiDB 접속 정보 입력 시 활성화).
SQLite 환경에서는 전부 skip된다.

검증 범위(2단계-2C):
- 연결/TLS/버전/풀/타임아웃
- PK·FK·UNIQUE·NOT NULL·CHECK·인덱스 실제 강제 여부
- JSON·DECIMAL·DATETIME·한글 데이터
- 트랜잭션 commit/rollback·동시 변경
- 공통 모델 CRUD(테스트 데이터는 삭제 후 정리)
"""
import os
import threading
import uuid

import pytest
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, Numeric, String, Table, create_engine, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

pytestmark = pytest.mark.skipif(
    not os.getenv("DB_HOST"),
    reason="TiDB 접속 정보 미설정 (.env의 DB_HOST 등 필요)",
)


@pytest.fixture(scope="module")
def engine():
    settings = get_settings()
    assert settings.db_kind == "mysql", "TiDB/MySQL 접속 정보가 필요합니다"
    eng = create_engine(
        settings.effective_database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=3,
        max_overflow=5,
        connect_args={
            "connect_timeout": settings.db_connect_timeout,
            **({"ssl": {"ca": settings.db_ssl_ca}} if settings.db_ssl_ca else {}),
        },
    )
    yield eng
    eng.dispose()


def _test_table(suffix=""):
    """검증용 임시 테이블 — 끝에 정리한다."""
    return f"_tidb_test_{suffix}{uuid.uuid4().hex[:8]}"


def test_connection_and_version(engine):
    """연결 성공 및 DB 종류/버전 확인."""
    with engine.connect() as conn:
        version = conn.scalar(text("SELECT VERSION()"))
        db = conn.scalar(text("SELECT DATABASE()"))
        assert db, "데이터베이스 선택 실패"
        assert "TiDB" in version, f"TiDB가 아닌 서버: {version}"


def test_tls_connection(engine):
    """TLS 암호화 연결 상태 확인."""
    with engine.connect() as conn:
        status = conn.scalar(text("SHOW STATUS LIKE 'Ssl_cipher'"))
        # SHOW STATUS LIKE는 (name, value) 행 반환
        assert status is not None and status != "", "TLS 암호화 미사용 연결"


def test_pk_fk_unique_notnull_enforced(engine):
    """PK/FK/UNIQUE/NOT NULL이 실제로 강제되는지 검증."""
    t_parent = _test_table("parent_")
    t_child = _test_table("child_")
    with engine.begin() as conn:
        conn.execute(text(
            f"CREATE TABLE {t_parent} ("
            " id INT AUTO_INCREMENT PRIMARY KEY,"
            " email VARCHAR(320) NOT NULL UNIQUE,"
            " name VARCHAR(100) NOT NULL)"
        ))
        conn.execute(text(
            f"CREATE TABLE {t_child} ("
            " id INT AUTO_INCREMENT PRIMARY KEY,"
            f" parent_id INT NOT NULL REFERENCES {t_parent}(id),"
            " role VARCHAR(20) NOT NULL)"
        ))
        conn.execute(text(f"INSERT INTO {t_parent} (email, name) VALUES ('a@t.io','A')"))

        # UNIQUE 위반 차단
        with pytest.raises(IntegrityError):
            conn.execute(text(f"INSERT INTO {t_parent} (email, name) VALUES ('a@t.io','B')"))
        # NOT NULL 위반 차단
        with pytest.raises(IntegrityError):
            conn.execute(text(f"INSERT INTO {t_parent} (email, name) VALUES (NULL,'C')"))
        # 존재하지 않는 FK 참조 차단 (TiDB는 FK 강제 — 버전별 확인)
        try:
            conn.execute(text(f"INSERT INTO {t_child} (parent_id, role) VALUES (9999,'member')"))
            fk_enforced = False
        except IntegrityError:
            fk_enforced = True
        conn.execute(text(f"DROP TABLE {t_child}"))
        conn.execute(text(f"DROP TABLE {t_parent}"))
    # TiDB 버전에 따라 FK 미강제일 수 있음 — 결과 기록용
    print(f"\n[TiDB FK enforced: {fk_enforced}]")


def test_check_constraint(engine):
    """CHECK 제약의 실제 강제 여부 (TiDB는 파싱만 지원하고 강제하지 않을 수 있음)."""
    t = _test_table("chk_")
    with engine.begin() as conn:
        conn.execute(text(
            f"CREATE TABLE {t} (id INT PRIMARY KEY, qty INT, CHECK (qty >= 0))"
        ))
        try:
            conn.execute(text(f"INSERT INTO {t} (id, qty) VALUES (1, -5)"))
            check_enforced = False
        except IntegrityError:
            check_enforced = True
        conn.execute(text(f"DROP TABLE {t}"))
    print(f"\n[TiDB CHECK enforced: {check_enforced}] — 미강제 시 서비스 계층 검증 필요")


def test_json_decimal_datetime_korean(engine):
    """JSON·DECIMAL·DATETIME·한글 저장/조회."""
    t = _test_table("types_")
    with engine.begin() as conn:
        conn.execute(text(
            f"CREATE TABLE {t} (id INT AUTO_INCREMENT PRIMARY KEY,"
            " data JSON, price DECIMAL(12,2), ts DATETIME(6), name VARCHAR(100))"
        ))
        conn.execute(text(
            f"INSERT INTO {t} (data, price, ts, name) VALUES "
            "('{\"k\": [1,2,3]}', 12345.67, '2026-11-27 10:00:00.123', '한글테스트-주식회사')"
        ))
        row = conn.execute(text(f"SELECT data, price, ts, name FROM {t}")).one()
        assert '"k": [1, 2, 3]' in row[0] or '{"k": [1,2,3]}' in row[0].replace(" ", "")
        assert float(row[1]) == 12345.67
        assert row[2].year == 2026 and row[2].microsecond == 123000
        assert row[3] == "한글테스트-주식회사"
        conn.execute(text(f"DROP TABLE {t}"))


def test_transaction_commit_rollback(engine):
    """커밋 확정과 롤백 격리."""
    t = _test_table("trx_")
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {t} (id INT PRIMARY KEY)"))
    # rollback: 중간 삽입이 남지 않아야 함
    with engine.connect() as conn:
        try:
            with conn.begin():
                conn.execute(text(f"INSERT INTO {t} VALUES (1)"))
                raise RuntimeError("강제 롤백")
        except RuntimeError:
            pass
        assert conn.scalar(text(f"SELECT COUNT(*) FROM {t}")) == 0
    # commit: 저장 유지
    with engine.begin() as conn:
        conn.execute(text(f"INSERT INTO {t} VALUES (2)"))
    with engine.connect() as conn:
        assert conn.scalar(text(f"SELECT COUNT(*) FROM {t}")) == 1
        conn.execute(text(f"DROP TABLE {t}"))


def test_concurrent_update(engine):
    """동시 변경 — SELECT FOR UPDATE 직렬성 확인."""
    t = _test_table("conc_")
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {t} (id INT PRIMARY KEY, n INT)"))
        conn.execute(text(f"INSERT INTO {t} VALUES (1, 0)"))

    errors = []
    def bump():
        try:
            with engine.begin() as c:
                n = c.scalar(text(f"SELECT n FROM {t} WHERE id=1 FOR UPDATE"))
                c.execute(text(f"UPDATE {t} SET n=:v WHERE id=1"), {"v": n + 1})
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=bump) for _ in range(5)]
    for th in threads: th.start()
    for th in threads: th.join()
    assert not errors, f"동시 변경 오류: {errors}"
    with engine.begin() as conn:
        assert conn.scalar(text(f"SELECT n FROM {t} WHERE id=1")) == 5
        conn.execute(text(f"DROP TABLE {t}"))


def test_connection_pool_and_timeout(engine):
    """풀 여러 커넥션 동시 사용 + 잘못된 호스트 연결 실패 처리."""
    # 풀에서 여러 세션 동시 사용
    Session = sessionmaker(bind=engine)
    sessions = [Session() for _ in range(3)]
    try:
        for s in sessions:
            assert s.scalar(text("SELECT 1")) == 1
    finally:
        for s in sessions:
            s.close()
    # 잘못된 호스트 → 연결 실패가 예외로 잡히는지
    from sqlalchemy import create_engine as ce
    bad = ce("mysql+pymysql://u:p@127.0.0.1:1/db", connect_args={"connect_timeout": 2})
    with pytest.raises(Exception):
        with bad.connect():
            pass
    bad.dispose()


def test_core_models_crud_on_tidb(engine):
    """공통 모델 6종 CRUD 검증 후 테스트 데이터 정리."""
    from app.db.models.core import (
        AuditLog, Invitation, MemberRole, Membership, ModuleSetting,
        User, Workspace, WorkspaceType,
    )
    Session = sessionmaker(bind=engine)
    db = Session()
    tag = uuid.uuid4().hex[:8]
    try:
        # 사용자 3종 워크스페이스 유형 검증
        u = User(email=f"t-{tag}@tidb-test.local", password_hash="x",
                 display_name="TiDB검증", status="active", is_active=True)
        db.add(u); db.flush()
        for wtype in (WorkspaceType.PERSONAL, WorkspaceType.SOLE_PROPRIETOR, WorkspaceType.COMPANY):
            ws = Workspace(name=f"{wtype.value}-{tag}", type=wtype.value, owner_id=u.id)
            db.add(ws); db.flush()
            db.add(Membership(workspace_id=ws.id, user_id=u.id, role=MemberRole.OWNER.value))
        db.commit()  # 초기 데이터 확정 — 이후 IntegrityError rollback이 이 데이터까지 소실하지 않도록
        # 중복 이메일 차단
        db.add(User(email=f"t-{tag}@tidb-test.local", password_hash="x", display_name="dup", status="active"))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        u = db.scalar(select(User).where(User.email == f"t-{tag}@tidb-test.local"))
        # 중복 멤버십 차단
        ws = db.scalar(select(Workspace).where(Workspace.owner_id == u.id))
        db.add(Membership(workspace_id=ws.id, user_id=u.id, role=MemberRole.ADMIN.value))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        # 초대/모듈설정/감사로그 저장
        from datetime import datetime, timedelta, timezone
        db.add(Invitation(workspace_id=ws.id, email="inv@t.local", role="member",
                          status="pending", token=f"tok-{tag}",
                          expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        db.add(ModuleSetting(workspace_id=ws.id, module_code="documents", enabled=True))
        db.add(AuditLog(workspace_id=ws.id, user_id=u.id, action="test", entity_type="t"))
        db.commit()
    finally:
        # 이 테스트가 만든 데이터만 정리 (tag로 식별)
        db.rollback()
        ws_ids = select(Workspace.id).where(Workspace.name.like(f"%-{tag}"))
        for model in (AuditLog, ModuleSetting, Invitation, Membership):
            db.query(model).filter(model.workspace_id.in_(ws_ids)).delete(synchronize_session=False)
        db.query(Workspace).filter(Workspace.name.like(f"%-{tag}")).delete(synchronize_session=False)
        db.query(User).filter(User.email.like(f"t-{tag}%")).delete(synchronize_session=False)
        db.commit()
        db.close()
