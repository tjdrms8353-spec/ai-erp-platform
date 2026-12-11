"""워크스페이스/멤버/초대/모듈 관련 요청·응답 스키마."""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

WORKSPACE_TYPE_PATTERN = "^(PERSONAL|SOLE_PROPRIETOR|COMPANY)$"
# 초대·역할 변경 시 owner 지정 불가(소유권 이전은 별도 플로우)
ASSIGNABLE_ROLE_PATTERN = "^(admin|member|viewer)$"


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(pattern=WORKSPACE_TYPE_PATTERN)
    industry: str | None = Field(default=None, max_length=100)
    purpose: str | None = Field(default=None, max_length=255)


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=100)
    purpose: str | None = Field(default=None, max_length=255)
    settings: dict | None = None


class WorkspaceResponse(BaseModel):
    id: int
    name: str
    type: str
    industry: str | None
    purpose: str | None
    settings: dict
    owner_id: int
    role: str  # 요청 사용자의 역할
    member_count: int
    created_at: datetime


class MemberResponse(BaseModel):
    user_id: int
    email: str
    display_name: str
    role: str
    joined_at: datetime


class MemberUpdateRequest(BaseModel):
    """역할 변경(role) 또는 제거(remove=true). 둘 중 하나를 지정."""
    role: str | None = Field(default=None, pattern=ASSIGNABLE_ROLE_PATTERN)
    remove: bool = False


class InviteCreateRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern=ASSIGNABLE_ROLE_PATTERN)


class InviteResponse(BaseModel):
    id: int
    workspace_id: int
    email: str
    role: str
    token: str
    expires_at: datetime
    status: str
    created_at: datetime


class InviteAcceptResponse(BaseModel):
    workspace_id: int
    workspace_name: str
    role: str


class ModuleResponse(BaseModel):
    module_code: str
    label: str
    enabled: bool
    config: dict


class ModuleUpdateRequest(BaseModel):
    enabled: bool
    config: dict = Field(default_factory=dict)
