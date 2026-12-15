"""공통 파일 API — /files (모든 워크스페이스 유형 공통, files 모듈).

네임스페이스: B2C 개인 문서함(/documents, 메타데이터)과 분리 — AI 문서 API와의 충돌 방지안 적용.
다운로드·미리보기는 인증 API로만 제공(공개 URL 없음).
"""
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.core.exceptions import AppError
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.files import FileResponse
from app.services import files as svc

router = APIRouter(prefix="/files", tags=["files"])

CanRead = require_module("files")
CanWrite = require_module("files", MemberRole.MEMBER)

# 허용 형식과 무관한 MIME 스니핑·스크립트 실행 방지 공통 헤더
SAFE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": "default-src 'none'",
}


def _safe_disposition(filename: str, kind: str) -> str:
    """Content-Disposition — ASCII fallback + RFC 5987 UTF-8 인코딩(한글 파일명)."""
    ascii_fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in filename) or "file"
    utf8 = quote(filename)
    return f"{kind}; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8}"


@router.post("", response_model=FileResponse, status_code=201)
async def upload(
    file: UploadFile,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """파일 업로드 — 형식·시그니처·무결성·크기 검증, 워크스페이스 내 해시 중복 검사."""
    if current_user.is_demo:
        from app.services.demo import demo_file_count_check
        demo_file_count_check(db, membership.workspace_id)
    uploaded, duplicate = await svc.upload_file_async(db, membership.workspace_id, current_user, file)
    res = FileResponse.model_validate(uploaded)
    res.duplicate = duplicate
    return res


@router.get("", response_model=Page[FileResponse])
def list_files(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    q: str | None = None,
    ext: str | None = None,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
):
    items, total = svc.list_files(db, membership.workspace_id, page, size, q, ext, from_, to)
    return Page(items=items, total=total, page=page, size=size)


@router.get("/{file_id}", response_model=FileResponse)
def get_file(
    file_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_file(db, membership.workspace_id, file_id)


@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """인증된 다운로드 — 공개 URL 없음. 원본 파일명은 RFC 5987로 안전 처리."""
    file, data = svc.read_file_bytes(db, membership.workspace_id, file_id)
    return Response(
        content=data,
        media_type=file.mime_type,
        headers={
            **SAFE_HEADERS,
            "Content-Disposition": _safe_disposition(file.original_name, "attachment"),
        },
    )


@router.get("/{file_id}/preview")
def preview_file(
    file_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """이미지(JPEG/PNG) 인라인 미리보기 — CSP로 스크립트 실행 차단.

    PDF는 인라인 미리보기를 제공하지 않는다: 브라우저 PDF 뷰어의 JavaScript 실행·외부 링크
    접근을 서버 정책으로 통제할 수 없어 동일 출처 렌더링을 허용하지 않는다(다운로드만 지원).
    """
    file, data = svc.read_file_bytes(db, membership.workspace_id, file_id)
    if file.extension == "pdf":
        raise AppError(
            detail="PDF는 미리보기를 지원하지 않습니다. 다운로드를 이용해주세요",
            code="PREVIEW_NOT_SUPPORTED", status_code=422,
        )
    return Response(
        content=data,
        media_type=file.mime_type,
        headers={
            **SAFE_HEADERS,
            "Content-Disposition": _safe_disposition(file.original_name, "inline"),
        },
    )


@router.delete("/{file_id}", status_code=204)
def delete_file(
    file_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """논리 삭제 — 참조 중(개인 문서 등)이면 409."""
    svc.delete_file(db, membership.workspace_id, current_user, file_id)
