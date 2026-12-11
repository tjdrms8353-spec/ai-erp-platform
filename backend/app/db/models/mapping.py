"""document_types / mapping_jobs — 문서 유형 마스터와 매핑 작업(4단계-4).

매핑 작업은 AI 분석 결과를 업무 입력 후보 데이터로 변환한 것이며,
실제 업무 테이블(거래처·상품·매출·매입·재고·경비·계좌·가계부)에는 어떤 데이터도 쓰지 않는다.
'validated'(기본 검증 통과)는 업무 등록 완료나 사용자 승인이 아니다 — 4단계-5에서 승인·등록.
"""
from sqlalchemy import Boolean, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin

# 문서 유형 코드 — LLM 출력의 doc_type 값과 1:1 대응
DOC_TYPE_CODES = (
    "receipt", "purchase_order", "statement", "quote", "tax_invoice",
    "receiving_report", "contract", "general", "unknown",
)

# 매핑 상태 전이(동기 처리이므로 terminal 상태 위주)
# pending/processing은 향후 비동기 확장 대비. validated는 '기본 검증 통과'일 뿐 승인이 아님
MAPPING_STATUSES = ("pending", "processing", "completed", "review", "failed", "validated")

# 거래 방향 — 발주서·명세서는 발행/수신 관계로만 판단하며 확정 불가 시 unknown
DIRECTIONS = ("purchase", "sale", "unknown")


class DocumentType(Base, TimestampMixin):
    """문서 유형 마스터 — workspace_id NULL이면 시스템 기본 유형(전체 공용, 수정 불가).

    사용자 정의 유형/매핑 오버라이드는 workspace_id를 가진 행으로 구분한다(화면은 후속 단계).
    """

    __tablename__ = "document_types"
    __table_args__ = (
        UniqueConstraint("workspace_id", "code", "version", name="uq_document_types_ws_code_ver"),
        Index("ix_document_types_ws", "workspace_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    workspace_types: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # 적용 ws 유형
    target_candidates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # 허용 target 코드
    required_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    optional_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    field_mapping: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_rules: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class MappingJob(Base, TimestampMixin):
    """매핑 작업 — 분석 결과의 업무 데이터 변환·검증 결과. 원본 분석은 덮어쓰지 않는다."""

    __tablename__ = "mapping_jobs"
    __table_args__ = (
        Index("ix_mapping_jobs_ws", "workspace_id", "created_at"),
        Index("ix_mapping_jobs_analysis", "ai_analysis_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id"), nullable=False)
    ai_analysis_id: Mapped[int] = mapped_column(ForeignKey("ai_analyses.id"), nullable=False)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    doc_type_code: Mapped[str] = mapped_column(String(30), nullable=False)
    target_code: Mapped[str | None] = mapped_column(String(40), nullable=True)  # target_registry 코드
    direction: Mapped[str | None] = mapped_column(String(10), nullable=True)  # purchase/sale/unknown
    doc_type_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    mapped_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 업무 입력 후보
    candidates: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 거래처/상품/계좌 후보
    validation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 필드별 검증
    duplicates: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 중복 검사
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    errors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # 재매핑 이력 — 이전 매핑 결과를 참조만 유지(덮어쓰지 않음)
    remap_of_id: Mapped[int | None] = mapped_column(ForeignKey("mapping_jobs.id"), nullable=True)
    # 동일 입력 재매핑 방지 키: analysis + doc_type/version + target
    mapping_key: Mapped[str] = mapped_column(String(200), nullable=False)
