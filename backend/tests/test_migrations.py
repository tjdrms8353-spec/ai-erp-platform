"""Alembic 마이그레이션 테스트 (임시 SQLite DB 대상)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

BACKEND_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "users",
    "workspaces",
    "memberships",
    "invitations",
    "module_settings",
    "audit_logs",
    "alembic_version",
}


def _run_alembic(db_url: str, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["PYTHONPATH"] = str(BACKEND_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_alembic_upgrade_and_tables(test_db_url):
    result = _run_alembic(test_db_url, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    engine = create_engine(test_db_url)
    tables = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES <= tables
    engine.dispose()


def test_alembic_downgrade_and_reupgrade(test_db_url):
    assert _run_alembic(test_db_url, "upgrade", "head").returncode == 0
    down = _run_alembic(test_db_url, "downgrade", "base")
    assert down.returncode == 0, down.stderr
    engine = create_engine(test_db_url)
    tables = set(inspect(engine).get_table_names())
    assert "users" not in tables
    engine.dispose()
    # 재적용
    assert _run_alembic(test_db_url, "upgrade", "head").returncode == 0


def test_alembic_current_head(test_db_url):
    assert _run_alembic(test_db_url, "upgrade", "head").returncode == 0
    result = _run_alembic(test_db_url, "current")
    assert result.returncode == 0
    assert "402a8115d906" in result.stdout or "head" in result.stdout
