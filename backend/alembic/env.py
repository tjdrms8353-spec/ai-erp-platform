"""Alembic 환경 설정.

- DB URL은 app.core.config.Settings.database_url(환경변수 DATABASE_URL) 사용
- target_metadata는 app.db.base.Base.metadata (모델 임포트로 등록)
- 마이그레이션 파일은 versions/ 에 영역 prefix(core_, b2b_, b2c_, ai_)로 관리
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.base import Base

# 모델 등록을 위해 영역별 모델 패키지를 임포트한다.
import app.db.models.b2b  # noqa: F401
import app.db.models.b2c  # noqa: F401
import app.db.models.files  # noqa: F401
import app.db.models.analysis  # noqa: F401
import app.db.models.ocr  # noqa: F401
import app.db.models.core  # noqa: F401
import app.db.models.assistant  # noqa: F401
import app.db.models.integration  # noqa: F401
import app.db.models.notification  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().effective_database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
