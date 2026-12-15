"""인증 관련 요청/응답 스키마."""
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    # 계정 유형 선택 (PERSONAL | SOLE_PROPRIETOR | COMPANY) — 기본 PERSONAL
    workspace_type: str = Field(default="PERSONAL", pattern="^(PERSONAL|SOLE_PROPRIETOR|COMPANY)$")
    workspace_name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class WorkspaceBrief(BaseModel):
    id: int
    name: str
    type: str
    role: str


class UserResponse(BaseModel):
    id: int
    email: str
    display_name: str
    status: str
    workspaces: list[WorkspaceBrief] = []
    is_demo: bool = False
