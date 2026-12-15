"""저장소 사용량 제한 — 무료 제공량 초과 방지(R2 등 외부 저장소 보호).

설계 원칙:
- 총 용량은 DB의 uploaded_files.size 합계로 산출 — 스토리지와 무관하게 정확한 애플리케이션 기준치.
- 월간 쓰기 횟수는 이번 달 업로드 건수로 근사(삭제 포함 보수적 상한).
- 읽기 횟수는 프로세스 내 근사 카운터 — 재시작 시 초기화되는 '애플리케이션 자체 제한'이며
  Cloudflare 실제 청구량과 다를 수 있음을 명시한다(정확한 청구량은 R2 대시보드 확인).
- 제한 도달 시 업로드/읽기를 차단하고 사용자에게 명확한 안내를 반환한다.
"""
import threading
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.models.files import UploadedFile


def _cap_bytes() -> int:
    gb = getattr(get_settings(), "storage_total_cap_gb", 8.0)
    return int(gb * 1024 ** 3)


def check_write_allowed(db: Session, incoming_bytes: int) -> None:
    """업로드 허용 여부 — 총 용량·월간 쓰기 횟수 동시 검사(초과 시 AppError).

    동시 업로드 경합은 DB 행 등록이 직렬화되며 재검사로 근사 방어한다(완전한 원자성은
    아니나 무료 한도 대비 여유를 두어 실용적 안전 확보).
    """
    total = db.scalar(
        select(func.coalesce(func.sum(UploadedFile.size), 0)).where(UploadedFile.deleted_at.is_(None))
    ) or 0
    cap = _cap_bytes()
    if total + incoming_bytes > cap:
        raise AppError(
            detail=f"저장소 총 용량 제한({cap // 1024 ** 3}GB)에 도달하여 업로드할 수 없습니다. "
                   "불필요한 파일을 삭제한 후 다시 시도해주세요",
            code="STORAGE_CAPACITY_EXCEEDED", status_code=507,
        )
    now = time.gmtime()
    month_start = time.strftime("%Y-%m-01T00:00:00", now)
    writes = db.scalar(
        select(func.count(UploadedFile.id)).where(UploadedFile.created_at >= month_start)
    ) or 0
    limit = int(getattr(get_settings(), "storage_write_ops_monthly_limit", 500000) or 500000)
    if writes >= limit:
        raise AppError(
            detail="이번 달 저장소 쓰기 요청 제한에 도달하여 업로드할 수 없습니다. 다음 달까지 기다리거나 관리자에게 문의해주세요",
            code="STORAGE_WRITE_OPS_EXCEEDED", status_code=507,
        )


def _hit_counter(db: Session, kind: str) -> int:
    """월간 카운터 원자적 증가 — 재시작 무관. INSERT 또는 UPDATE(동시성은 DB 원자 연산)."""
    from sqlalchemy import update
    from app.db.models.files import StorageUsageCounter
    month = time.strftime("%Y-%m")
    row = db.scalar(select(StorageUsageCounter).where(
        StorageUsageCounter.kind == kind, StorageUsageCounter.month == month))
    if row is None:
        try:
            row = StorageUsageCounter(kind=kind, month=month, count=1)
            db.add(row)
            db.commit()
            return 1
        except Exception:
            db.rollback()  # 동시 생성 경합 — UPDATE로 진행
    result = db.execute(
        update(StorageUsageCounter)
        .where(StorageUsageCounter.kind == kind, StorageUsageCounter.month == month)
        .values(count=StorageUsageCounter.count + 1)
    )
    db.commit()
    row = db.scalar(select(StorageUsageCounter).where(
        StorageUsageCounter.kind == kind, StorageUsageCounter.month == month))
    return int(row.count) if row else 0


def check_read_allowed(db: Session | None = None) -> None:
    """읽기(다운로드·미리보기·OCR) 요청 제한 — DB 영속 근사 카운터.

    프로세스 재시작과 무관하게 유지되는 애플리케이션 자체 상한이며
    Cloudflare 실제 청구량과 다를 수 있다(정확한 청구량은 R2 대시보드 확인).
    """
    limit = int(getattr(get_settings(), "storage_read_ops_monthly_limit", 5000000) or 5000000)
    close = False
    if db is None:
        from app.db.session import SessionLocal
        db = SessionLocal()
        close = True
    try:
        count = _hit_counter(db, "read")
    finally:
        if close:
            db.close()
    if count > limit:
        raise AppError(
            detail="이번 달 저장소 읽기 요청 제한에 도달했습니다. 잠시 후 다시 시도하거나 관리자에게 문의해주세요",
            code="STORAGE_READ_OPS_EXCEEDED", status_code=507,
        )
