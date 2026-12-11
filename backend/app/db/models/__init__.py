"""SQLAlchemy 모델 패키지 (영역별: core/b2b/b2c/ai)."""

# 공통 파일(4단계-1) — Alembic/세션 인식용 import
from app.db.models.files import UploadedFile  # noqa: F401
from app.db.models.integration import IntegrationClient, IntegrationSnapshot  # noqa: F401
from app.db.models.notification import Notification  # noqa: F401
from app.db.models.ocr import OcrJob  # noqa: F401
from app.db.models.analysis import AiAnalysis  # noqa: F401
from app.db.models.mapping import DocumentType, MappingJob  # noqa: F401
from app.db.models.review import ReviewJob  # noqa: F401
from app.db.models.assistant import (  # noqa: F401
    AssistantActionExecution,
    AssistantConversation,
    AssistantMessage,
    AssistantPendingAction,
    AssistantToolRun,
)
