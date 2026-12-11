"""역할 기반 접근 제어(RBAC).

역할 4종: owner > admin > member > viewer.
API_SPEC 규칙:
- viewer: 조회(GET)만 허용, 쓰기 403
- member: 본인 담당 범위 내 CRUD
- admin: 워크스페이스 설정·멤버 관리 제외 전체 관리
- owner: 최상위 권한
"""
from app.db.models.core import MemberRole

# 역할 서열 — 숫자가 클수록 상위 권한
ROLE_RANK: dict[str, int] = {
    MemberRole.VIEWER.value: 0,
    MemberRole.MEMBER.value: 1,
    MemberRole.ADMIN.value: 2,
    MemberRole.OWNER.value: 3,
}


def role_at_least(role: str, min_role: MemberRole) -> bool:
    """role이 min_role 이상인지 확인. 알 수 없는 역할은 viewer 이하로 취급."""
    return ROLE_RANK.get(role, -1) >= ROLE_RANK[min_role.value]
