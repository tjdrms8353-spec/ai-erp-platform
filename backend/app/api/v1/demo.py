"""원클릭 데모 로그인 — 방문자별 격리 데모 환경 발급.

인증 불필요(공개 엔드포인트)이나 생성 제한은 서버에서 강제한다.
"""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.auth import TokenResponse
from app.services.demo import create_demo

router = APIRouter(prefix="/demo", tags=["demo"])


class DemoLoginRequest(BaseModel):
    type: str  # personal / business / company


@router.post("/login", response_model=TokenResponse, status_code=201)
def demo_login(req: DemoLoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    """원클릭 데모 — 인증정보 입력 없이 방문자별 격리 환경을 즉시 발급.

    실제 운영 데이터와 완전히 분리된 신규 워크스페이스를 만들고 가상 샘플 데이터를 채운다.
    """
    ip = request.client.host if request.client else "unknown"
    return create_demo(db, req.type, ip)
