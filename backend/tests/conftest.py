"""pytest 공통 픽스처.

테스트 DB는 실제 dev.db와 분리된 임시 SQLite 파일을 사용한다.
"""
import os
import sys
from pathlib import Path

# 테스트는 항상 결정적이어야 한다 — 개발 .env의 LLM_PROVIDER=ollama 설정이
# 테스트에 영향을 주지 않도록 rules로 고정(실제 LLM 테스트는 test_llm_ollama.py가
# Provider를 직접 생성해 별도 검증).
os.environ["LLM_PROVIDER"] = "rules"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.base import Base  # noqa: E402
from app.db.session import _enable_sqlite_fk  # noqa: E402
import app.db.models.b2b  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.b2c  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.core  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.files  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.ocr  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.analysis  # noqa: E402,F401  (메타데이터 등록)
import app.db.models.assistant  # noqa: E402,F401  (메타데이터 등록)


@pytest.fixture()
def db_session(tmp_path):
    """테스트 전용 SQLite DB 세션 (create_all/drop_all 사용)."""
    db_file = tmp_path / "test.db"
    url = f"sqlite:///{db_file}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    _enable_sqlite_fk(engine, url)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def test_db_url(tmp_path):
    """Alembic 테스트용 임시 SQLite URL."""
    return f"sqlite:///{tmp_path / 'alembic_test.db'}"
