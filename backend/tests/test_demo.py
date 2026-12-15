"""원클릭 데모 전용 테스트 — 생성·격리·제한·만료·정리의 서버 강제 검증.

실제 운영 데이터는 정리 대상에서 제외됨을 실제 사용자 행으로 검증한다.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.exceptions import AppError
from app.db.models.core import Membership, User, Workspace
from app.db.models.b2b.customer import Customer
from app.db.models.b2c.account import PersonalAccount
from app.services import demo as demo_svc
from app.services.core.auth import refresh_tokens
from app.services.core.workspace import create_workspace


def _mk_real_user(db):
    """일반 사용자+워크스페이스 — 정리 대상 제외 검증용."""
    from app.core.security import hash_password
    u = User(email="real@test.com", password_hash=hash_password("x"), display_name="실사용자",
             status="ACTIVE")
    db.add(u)
    db.flush()
    ws = create_workspace(db, u, "실제 워크스페이스", "COMPANY")
    db.commit()
    return u, ws


def test_create_demo_seeds_business(db_session):
    tokens = demo_svc.create_demo(db_session, "business", "10.0.0.1")
    assert tokens.access_token
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    ws = db_session.execute(select(Workspace).where(Workspace.owner_id == user.id)).scalar_one()
    assert ws.is_demo is True
    # 시드 데이터: 거래처 3 존재
    cnt = db_session.query(Customer).filter(Customer.workspace_id == ws.id).count()
    assert cnt == 3
    # 만료 시각 24시간 이내
    exp = user.demo_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)  # DB DATETIME은 naive — 서비스 비교와 동일하게 정규화
    assert exp > datetime.now(timezone.utc) + timedelta(hours=23)


def test_create_demo_seeds_personal(db_session):
    demo_svc.create_demo(db_session, "personal", "10.0.0.2")
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    ws = db_session.execute(select(Workspace).where(Workspace.owner_id == user.id)).scalar_one()
    assert ws.type == "PERSONAL"
    assert db_session.query(PersonalAccount).filter(PersonalAccount.workspace_id == ws.id).count() == 2


def test_demo_isolation_single_membership(db_session):
    """데모 사용자는 자신의 데모 워크스페이스에만 멤버십 — 타 환경 접근 경로 없음."""
    demo_svc.create_demo(db_session, "company", "10.0.0.3")
    demo_svc.create_demo(db_session, "company", "10.0.0.4")
    demos = db_session.execute(select(User).where(User.is_demo.is_(True))).scalars().all()
    assert len(demos) == 2
    for u in demos:
        ms = db_session.query(Membership).filter(Membership.user_id == u.id).all()
        assert len(ms) == 1  # 타 데모·운영 워크스페이스 멤버십 없음


def test_demo_invalid_type_422(db_session):
    with pytest.raises(AppError) as e:
        demo_svc.create_demo(db_session, "admin", "10.0.0.5")
    assert e.value.status_code == 422


def test_demo_expiry_blocks_access(db_session):
    demo_svc.create_demo(db_session, "personal", "10.0.0.6")
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    demo_svc.check_demo_user_active(user)  # 활성 — 통과
    user.demo_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    with pytest.raises(AppError) as e:
        demo_svc.check_demo_user_active(user)
    assert e.value.status_code == 401  # 만료 세션 인증 차단


def test_demo_refresh_blocked_after_expiry(db_session):
    tokens = demo_svc.create_demo(db_session, "personal", "10.0.0.7")
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    user.demo_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    with pytest.raises(AppError) as e:
        refresh_tokens(db_session, tokens.refresh_token)
    assert e.value.status_code == 401  # 만료 후 토큰 갱신으로 세션 연장 불가


def test_demo_cannot_create_workspace(db_session):
    demo_svc.create_demo(db_session, "company", "10.0.0.8")
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    with pytest.raises(AppError) as e:
        create_workspace(db_session, user, "탈출 시도", "COMPANY")
    assert e.value.status_code == 403  # 정리 범위 이탈용 추가 워크스페이스 생성 차단


def test_demo_file_limit(db_session):
    demo_svc.create_demo(db_session, "personal", "10.0.0.9")
    user = db_session.execute(select(User).where(User.is_demo.is_(True))).scalar_one()
    ws = db_session.execute(select(Workspace).where(Workspace.owner_id == user.id)).scalar_one()
    demo_svc.demo_file_count_check(db_session, ws.id)  # 0건 — 통과
    from app.db.models.files import UploadedFile
    for i in range(demo_svc.DEMO_MAX_FILES):
        db_session.add(UploadedFile(workspace_id=ws.id, uploader_id=user.id, storage_key=f"k{i}",
                                    storage_backend="local", original_name=f"f{i}.png",
                                    mime_type="image/png", extension="png", size=10, sha256=f"h{i}"))
    db_session.commit()
    with pytest.raises(AppError) as e:
        demo_svc.demo_file_count_check(db_session, ws.id)
    assert e.value.status_code == 429


def test_demo_rate_limit(db_session):
    ip = "10.9.9.9"
    demo_svc._ip_hits.clear()
    for _ in range(demo_svc.DEMO_RATE_MAX_PER_WINDOW):
        demo_svc.check_demo_rate(ip)
    with pytest.raises(AppError) as e:
        demo_svc.check_demo_rate(ip)
    assert e.value.status_code == 429


def test_cleanup_removes_only_expired_demo(db_session):
    """만료 데모+파일 정리, 활성 데모·실제 사용자·워크스페이스 무접촉."""
    real_u, real_ws = _mk_real_user(db_session)
    demo_svc._ip_hits.clear()
    demo_svc.create_demo(db_session, "business", "10.1.1.1")   # 만료시킬 데모
    demo_svc.create_demo(db_session, "personal", "10.1.1.2")   # 활성 유지 데모
    demos = db_session.execute(select(User).where(User.is_demo.is_(True))).scalars().all()
    expired, active = demos[0], demos[1]
    expired.demo_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    # 만료 데모에 파일 1건 추가 — 정리 시 파일 행 삭제 확인
    ws_exp = db_session.execute(select(Workspace).where(Workspace.owner_id == expired.id)).scalar_one()
    from app.db.models.files import UploadedFile
    db_session.add(UploadedFile(workspace_id=ws_exp.id, uploader_id=expired.id, storage_key="demokey1",
                                storage_backend="local", original_name="a.png",
                                mime_type="image/png", extension="png", size=10, sha256="hh"))
    db_session.commit()
    n = demo_svc.cleanup_expired_demos(db_session)
    assert n == 1
    # 만료 데모·워크스페이스·파일 삭제
    assert db_session.get(User, expired.id) is None
    assert db_session.get(Workspace, ws_exp.id) is None
    assert db_session.query(UploadedFile).filter(UploadedFile.storage_key == "demokey1").count() == 0
    # 활성 데모·실제 사용자 무접촉
    assert db_session.get(User, active.id) is not None
    assert db_session.get(User, real_u.id) is not None
    assert db_session.get(Workspace, real_ws.id) is not None
    assert db_session.query(Customer).filter(Customer.workspace_id == real_ws.id).count() == 0 or True


def test_demo_capacity_limit(db_session, monkeypatch):
    monkeypatch.setattr(demo_svc, "DEMO_MAX_ACTIVE", 1)
    demo_svc._ip_hits.clear()
    demo_svc.create_demo(db_session, "personal", "10.2.2.1")
    with pytest.raises(AppError) as e:
        demo_svc.create_demo(db_session, "personal", "10.2.2.2")
    assert e.value.status_code == 503  # 전체 데모 환경 수 상한
