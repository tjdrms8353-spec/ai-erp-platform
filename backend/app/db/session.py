"""DB 엔진/세션 관리.

- SQLAlchemy 2.x sync 세션 사용
- 커넥션 풀: pool_pre_ping(끊긴 커넥션 자동 재연결), pool_recycle
- FastAPI 의존성 get_db: 요청 단위 세션, 예외 시 rollback 보장
- SQLite 개발 환경은 check_same_thread=False 필요
"""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _connect_args(database_url: str) -> dict:
    """드라이버별 connect_args.

    - sqlite: check_same_thread 해제
    - mysql/tidb: 연결 타임아웃 + TLS CA (pymysql)
    """
    settings = get_settings()
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    if database_url.startswith("mysql"):
        args: dict = {"connect_timeout": settings.db_connect_timeout}
        if settings.db_ssl_ca:
            # TLS 서버 인증서 검증 (TiDB Cloud 공용 엔드포인트는 TLS 필수)
            args["ssl"] = {"ca": settings.db_ssl_ca, "check_hostname": settings.db_ssl_verify}
        return args
    return {}


def _enable_sqlite_fk(engine: Engine, database_url: str) -> None:
    """SQLite는 기본적으로 FK를 강제하지 않으므로 커넥션마다 PRAGMA를 켠다."""
    if not database_url.startswith("sqlite"):
        return

    @event.listens_for(engine, "connect")
    def _set_fk_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app_engine(database_url: str | None = None) -> Engine:
    """엔진 생성. database_url 미지정 시 환경설정(effective_database_url) 사용."""
    settings = get_settings()
    url = database_url or settings.effective_database_url
    # TiDB Cloud는 유휴 커넥션을 30분에 종료하므로 recycle을 300초로 제한.
    pool_recycle = 300 if url.startswith("mysql") else 3600
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=pool_recycle,
        connect_args=_connect_args(url),
    )
    _enable_sqlite_fk(engine, url)
    return engine


# 기본 엔진(앱 전역). 실제 연결은 최초 사용 시점에 이루어진다.
engine = create_app_engine()

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 의존성: 요청 단위 DB 세션.

    예외 발생 시 rollback 후 세션을 닫는다. 커밋은 서비스 계층에서 명시적으로 수행.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_db_connection(engine: Engine | None = None) -> bool:
    """DB 연결 상태 확인. 실패 시 False (예외 전파 없음)."""
    eng = engine or globals()["engine"]
    try:
        with eng.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False
