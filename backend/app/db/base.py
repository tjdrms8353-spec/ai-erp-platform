"""SQLAlchemy declarative base. 모델은 영역별 패키지(core/b2b/b2c/ai)에 정의."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
