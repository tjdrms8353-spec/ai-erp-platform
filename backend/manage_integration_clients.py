"""외부 ERP 연동 주체 관리 CLI.

보안 원칙:
- 원문 토큰은 생성 직후 한 번만 화면에 표시하고 DB에는 SHA-256 해시만 저장한다.
- 목록 조회는 토큰/해시를 출력하지 않는다.
- 허용 기업 ID를 명시하지 않은 주체는 생성할 수 없다.

실행 예시(backend 디렉터리 기준):
  python manage_integration_clients.py create --name dayribbon --company-ids 28 --expires-days 180
  python manage_integration_clients.py list
  python manage_integration_clients.py revoke --name dayribbon
"""
import argparse
import hashlib
import secrets
from datetime import timedelta

from app.db.models.integration import IntegrationClient, utcnow_naive
from app.db.session import SessionLocal


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _parse_ids(raw: str) -> list[int]:
    ids = sorted({int(part.strip()) for part in raw.split(",") if part.strip()})
    if not ids:
        raise SystemExit("company-ids는 최소 1개 이상 필요합니다")
    return ids


def create(args):
    token = secrets.token_urlsafe(32)
    expires_at = utcnow_naive() + timedelta(days=args.expires_days) if args.expires_days else None
    db = SessionLocal()
    try:
        if db.query(IntegrationClient).filter_by(name=args.name).first():
            raise SystemExit(f"이미 존재하는 연동 주체명입니다: {args.name}")
        row = IntegrationClient(
            name=args.name,
            token_hash=_hash(token),
            allowed_workspace_ids=_parse_ids(args.company_ids),
            expires_at=expires_at,
            rate_limit_per_minute=args.rate_limit,
        )
        db.add(row)
        db.commit()
        print("연동 주체 생성 완료")
        print(f"name={args.name}")
        print(f"token={token}")
        print("주의: 위 token은 지금만 표시됩니다. 안전한 비밀관리 저장소에 즉시 저장하세요.")
    finally:
        db.close()


def list_clients(_args):
    db = SessionLocal()
    try:
        rows = db.query(IntegrationClient).order_by(IntegrationClient.id).all()
        for row in rows:
            print({
                "id": row.id,
                "name": row.name,
                "allowed_workspace_ids": row.allowed_workspace_ids,
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
                "rate_limit_per_minute": row.rate_limit_per_minute,
                "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
            })
    finally:
        db.close()


def revoke(args):
    db = SessionLocal()
    try:
        row = db.query(IntegrationClient).filter_by(name=args.name).first()
        if not row:
            raise SystemExit("연동 주체를 찾을 수 없습니다")
        row.revoked_at = utcnow_naive()
        db.commit()
        print(f"폐기 완료: {args.name}")
    finally:
        db.close()


def unrevoke(args):
    db = SessionLocal()
    try:
        row = db.query(IntegrationClient).filter_by(name=args.name).first()
        if not row:
            raise SystemExit("연동 주체를 찾을 수 없습니다")
        row.revoked_at = None
        db.commit()
        print(f"폐기 해제 완료: {args.name}")
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="외부 ERP 연동 토큰 관리")
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("create")
    p.add_argument("--name", required=True)
    p.add_argument("--company-ids", required=True, help="쉼표 구분 허용 워크스페이스 ID")
    p.add_argument("--expires-days", type=int, default=180)
    p.add_argument("--rate-limit", type=int, default=60)
    p.set_defaults(func=create)
    p = sub.add_parser("list")
    p.set_defaults(func=list_clients)
    p = sub.add_parser("revoke")
    p.add_argument("--name", required=True)
    p.set_defaults(func=revoke)
    p = sub.add_parser("unrevoke")
    p.add_argument("--name", required=True)
    p.set_defaults(func=unrevoke)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
