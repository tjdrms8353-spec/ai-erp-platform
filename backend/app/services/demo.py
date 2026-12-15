"""원클릭 데모 환경 — 방문자별 격리 데모 계정/워크스페이스 생성·제한·만료 정리.

보안 원칙:
- 모든 제한은 서버에서 강제(프론트엔드 표시는 안내용)
- 데모 사용자는 실제 운영 데이터·다른 데모 데이터에 접근 불가(기존 워크스페이스 격리 그대로)
- 초대/연동 토큰/관리자 기능 차단, 파일 업로드·AI 호출 횟수 제한
- 만료된 데모는 자동 정리 — 운영 데이터와 무관하게 데모 행만 삭제
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.db.models.core import MemberRole, Membership, User, UserStatus, Workspace
from app.schemas.auth import TokenResponse
from app.services.core.workspace import seed_default_modules

# 데모 제한 상수 — 무료 인프라 보호
DEMO_TTL_HOURS = 24           # 데모 세션 유효 시간
DEMO_MAX_ACTIVE = 30          # 동시 활성 데모 환경 상한
DEMO_MAX_FILES = 5            # 데모 파일 업로드 상한(개)
DEMO_MAX_AI_CALLS = 30        # 데모 AI 질문 상한(회)
DEMO_RATE_WINDOW_MIN = 10     # IP당 데모 생성 제한 창(분)
DEMO_RATE_MAX_PER_WINDOW = 3  # 창당 IP별 생성 상한

# IP별 생성 레이트 제한 — 인메모리 근사치(재시작 시 리셋, 최악 경우에도 DB 상한이 방어)
_ip_hits: dict[str, list[float]] = {}


def _err(detail: str, code: str, status: int) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def check_demo_rate(ip: str) -> None:
    """IP별 데모 생성 반복 요청 제한."""
    now = datetime.now(timezone.utc).timestamp()
    hits = [t for t in _ip_hits.get(ip, []) if now - t < DEMO_RATE_WINDOW_MIN * 60]
    if len(hits) >= DEMO_RATE_MAX_PER_WINDOW:
        raise _err(
            f"데모 체험은 {DEMO_RATE_WINDOW_MIN}분에 최대 {DEMO_RATE_MAX_PER_WINDOW}회까지 시작할 수 있습니다. 잠시 후 다시 시도해주세요",
            "DEMO_RATE_LIMITED", 429,
        )
    hits.append(now)
    _ip_hits[ip] = hits


def check_demo_capacity(db: Session) -> None:
    """활성 데모 환경 수 상한 — 무료 DB·저장소 보호."""
    now = datetime.now(timezone.utc)
    cnt = db.scalar(
        select(func.count(User.id)).where(User.is_demo.is_(True), User.demo_expires_at > now)
    ) or 0
    if cnt >= DEMO_MAX_ACTIVE:
        raise _err(
            "현재 체험 중인 데모가 많아 새 데모를 시작할 수 없습니다. 잠시 후 다시 시도해주세요",
            "DEMO_CAPACITY_EXCEEDED", 503,
        )


def check_demo_user_active(user: User) -> None:
    """데모 계정 만료 차단 — 인증 후 매 요청 전 확인 지점에서 사용."""
    if user.is_demo and user.demo_expires_at:
        exp = user.demo_expires_at
        if getattr(exp, "tzinfo", None) is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            raise _err(
                "데모 체험 시간이 만료되었습니다. 새 데모를 시작하거나 회원가입해주세요",
                "DEMO_EXPIRED", 401,
            )


def demo_file_count_check(db: Session, workspace_id: int) -> None:
    """데모 워크스페이스 파일 업로드 상한."""
    from app.db.models.files import UploadedFile
    cnt = db.scalar(
        select(func.count(UploadedFile.id)).where(
            UploadedFile.workspace_id == workspace_id, UploadedFile.deleted_at.is_(None))
    ) or 0
    if cnt >= DEMO_MAX_FILES:
        raise _err(
            f"데모 체험에서는 파일을 최대 {DEMO_MAX_FILES}개까지 업로드할 수 있습니다. 회원가입하면 제한 없이 사용할 수 있습니다",
            "DEMO_FILE_LIMIT", 429,
        )


def _seed_personal(db: Session, ws: Workspace) -> None:
    """개인 데모 시드 — 계좌·수입지출·일정·할 일."""
    from decimal import Decimal
    from app.db.models.b2c.account import PersonalAccount, PersonalCategory, PersonalTransaction
    from app.db.models.b2c.schedule import PersonalSchedule, PersonalTodo

    bank = PersonalAccount(workspace_id=ws.id, name="생활비 통장(샘플)", type="bank",
                           initial_balance=Decimal("1500000"), balance=Decimal("1500000"))
    card = PersonalAccount(workspace_id=ws.id, name="체크카드(샘플)", type="card",
                           initial_balance=Decimal("0"), balance=Decimal("0"))
    db.add_all([bank, card])
    db.flush()
    cats = {}
    for name, typ in (("급여", "income"), ("식비", "expense"), ("교통", "expense"), ("생활용품", "expense")):
        c = PersonalCategory(name=name, type=typ, is_system=False)
        db.add(c)
        db.flush()
        cats[name] = c
    today = date.today()
    month_start = today.replace(day=1)
    txns = [
        (bank, "급여", "income", "2500000", month_start, "이번 달 급여(샘플)"),
        (card, "식비", "expense", "52000", today - timedelta(days=1), "점심·저녁(샘플)"),
        (card, "교통", "expense", "15000", today - timedelta(days=2), "교통카드 충전(샘플)"),
        (card, "생활용품", "expense", "38000", today - timedelta(days=3), "마트 장보기(샘플)"),
        (card, "식비", "expense", "27000", today, "카페·점심(샘플)"),
    ]
    for acc, cat, typ, amt, d, memo in txns:
        db.add(PersonalTransaction(workspace_id=ws.id, account_id=acc.id, category_id=cats[cat].id,
                                   txn_date=d, type=typ, amount=Decimal(amt), memo=memo))
    now = datetime.now(timezone.utc)
    db.add(PersonalSchedule(workspace_id=ws.id, title="주간 가계부 정리(샘플)",
                            start_at=now + timedelta(days=2), all_day=False))
    for title, st in (("전기세 납부(샘플)", "pending"), ("건강검진 예약(샘플)", "pending"), ("통신비 확인(샘플)", "done")):
        db.add(PersonalTodo(workspace_id=ws.id, title=title, status=st, priority="medium"))


def _seed_business(db: Session, ws: Workspace) -> None:
    """사업자/기업 데모 시드 — 거래처·상품·매입(입고)→재고→매출→부분입금→미수금."""
    from decimal import Decimal
    from app.db.models.b2b.customer import Customer
    from app.db.models.b2b.product import Product
    from app.db.models.b2b.sale import Sale, SaleItem
    from app.db.models.b2b.purchase import Purchase, PurchaseItem
    from app.db.models.b2b.inventory import Inventory

    c1 = Customer(workspace_id=ws.id, name="한빛상사(샘플)", type="corp", ceo="김샘플", relation="customer")
    c2 = Customer(workspace_id=ws.id, name="미래유통(샘플)", type="corp", ceo="이예시", relation="customer")
    c3 = Customer(workspace_id=ws.id, name="정우물산(샘플)", type="corp", relation="supplier")
    db.add_all([c1, c2, c3])
    db.flush()
    p1 = Product(workspace_id=ws.id, name="머그컵 350ml(샘플)", sku="DEMO-MUG-350", price=Decimal("12000"))
    p2 = Product(workspace_id=ws.id, name="텀블러 500ml(샘플)", sku="DEMO-TMB-500", price=Decimal("25000"))
    db.add_all([p1, p2])
    db.flush()
    today = date.today()
    # 매입(입고 완료) — 재고 형성의 근거
    po = Purchase(workspace_id=ws.id, customer_id=c3.id, doc_no=f"PO-DEMO-{today:%Y%m%d}",
                  order_date=today - timedelta(days=10), status="completed",
                  supply_amount=Decimal("500000"), tax_amount=Decimal("50000"), total_amount=Decimal("550000"))
    db.add(po)
    db.flush()
    db.add_all([
        PurchaseItem(purchase_id=po.id, product_id=p1.id, qty=Decimal("50"), unit_price=Decimal("6000"), amount=Decimal("300000"), received_qty=Decimal("50")),
        PurchaseItem(purchase_id=po.id, product_id=p2.id, qty=Decimal("10"), unit_price=Decimal("20000"), amount=Decimal("200000"), received_qty=Decimal("10")),
    ])
    db.flush()
    # 매출 2건 — 1건 완납, 1건 부분 입금(미수금 35만원)
    s1 = Sale(workspace_id=ws.id, customer_id=c1.id, doc_no=f"SL-DEMO-{today:%Y%m%d}-1",
              issue_date=today - timedelta(days=5), status="confirmed",
              supply_amount=Decimal("240000"), tax_amount=Decimal("24000"), total_amount=Decimal("264000"),
              paid_amount=Decimal("264000"), receivable_amount=Decimal("0"), shipped_at=datetime.now(timezone.utc))
    s2 = Sale(workspace_id=ws.id, customer_id=c2.id, doc_no=f"SL-DEMO-{today:%Y%m%d}-2",
              issue_date=today - timedelta(days=2), status="confirmed",
              supply_amount=Decimal("500000"), tax_amount=Decimal("50000"), total_amount=Decimal("550000"),
              paid_amount=Decimal("200000"), receivable_amount=Decimal("350000"), shipped_at=datetime.now(timezone.utc))
    db.add_all([s1, s2])
    db.flush()
    db.add_all([
        SaleItem(sale_id=s1.id, product_id=p1.id, qty=Decimal("20"), unit_price=Decimal("12000"), amount=Decimal("240000")),
        SaleItem(sale_id=s2.id, product_id=p2.id, qty=Decimal("20"), unit_price=Decimal("25000"), amount=Decimal("500000")),
    ])
    db.flush()
    for p, qty in ((p1, "30"), (p2, "10")):
        db.add(Inventory(workspace_id=ws.id, product_id=p.id, quantity=Decimal(qty)))
    db.flush()


def create_demo(db: Session, demo_type: str, ip: str) -> TokenResponse:
    """방문자별 격리 데모 생성 — 사용자+워크스페이스+시드 데이터+토큰 발급."""
    if demo_type not in ("personal", "business", "company"):
        raise _err("지원하지 않는 데모 유형입니다", "DEMO_TYPE_INVALID", 422)
    cleanup_expired_demos(db)
    check_demo_rate(ip)
    check_demo_capacity(db)

    uid = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc)
    user = User(
        email=f"demo-{uid}@demo.local",
        password_hash=hash_password(uuid.uuid4().hex),  # 랜덤 — 직접 로그인 불가
        display_name={"personal": "개인 체험", "business": "개인사업자 체험", "company": "기업 체험"}[demo_type],
        status=UserStatus.ACTIVE.value,
        is_demo=True,
        demo_expires_at=now + timedelta(hours=DEMO_TTL_HOURS),
    )
    db.add(user)
    db.flush()
    ws_type = {"personal": "PERSONAL", "business": "SOLE_PROPRIETOR", "company": "COMPANY"}[demo_type]
    ws = Workspace(
        name={"personal": "개인 데모", "business": "개인사업자 데모", "company": "기업 데모"}[demo_type],
        type=ws_type, owner_id=user.id, is_demo=True,
    )
    db.add(ws)
    db.flush()
    db.add(Membership(workspace_id=ws.id, user_id=user.id, role=MemberRole.OWNER.value))
    seed_default_modules(db, ws)
    if demo_type == "personal":
        _seed_personal(db, ws)
    else:
        _seed_business(db, ws)
    db.commit()
    return TokenResponse(
        access_token=create_access_token(user.id, user.token_version),
        refresh_token=create_refresh_token(user.id, user.token_version),
    )


def cleanup_expired_demos(db: Session) -> int:
    """만료 데모 정리 — 데모 사용자·워크스페이스만, 운영 데이터 무접촉."""
    now = datetime.now(timezone.utc)
    rows = db.execute(
        select(User, Workspace)
        .join(Workspace, Workspace.owner_id == User.id)
        .where(User.is_demo.is_(True), User.demo_expires_at <= now)
    ).all()
    if not rows:
        return 0
    for user, ws in rows:
        try:
            _purge_workspace_data(db, ws.id)
        except Exception:
            pass  # 정리 실패해도 계정·워크스페이스 삭제는 진행(잔여 업무 행은 고아 — 후속 정리)
        db.query(Membership).filter(Membership.workspace_id == ws.id).delete()
        db.delete(ws)
        db.delete(user)
    db.commit()
    return len(rows)


def _purge_workspace_data(db: Session, ws_id: int) -> None:
    """데모 워크스페이스의 업무 데이터 정리 — 명시적 데모 ws_id만 대상.

    메타데이터의 FK 의존성 역순으로 workspace_id 보유 테이블을 일괄 정리한다.
    향후 테이블이 추가되어도 누락 없이 정리되며, 운영 데이터는 워크스페이스 격리로 무접촉.
    """
    from app.db.base import Base
    from app.db.models.files import UploadedFile
    from app.db.models.b2b.sale import Sale, SaleItem
    from app.db.models.b2b.purchase import Purchase, PurchaseItem
    from app.services.storage import get_storage

    # 파일·저장 객체 — 물리 객체(R2/local)까지 삭제해 저장소 누수 방지
    files = db.query(UploadedFile).filter(UploadedFile.workspace_id == ws_id).all()
    if files:
        storage = get_storage()
        for f in files:
            try:
                storage.delete(f.storage_key)
            except Exception:
                pass  # 객체 정리 실패해도 DB 정리는 진행

    # workspace_id가 없는 자식 테이블 — 부모 경유로 명시 삭제
    sale_ids = [r[0] for r in db.execute(select(Sale.id).where(Sale.workspace_id == ws_id)).all()]
    if sale_ids:
        db.execute(delete(SaleItem).where(SaleItem.sale_id.in_(sale_ids)))
    po_ids = [r[0] for r in db.execute(select(Purchase.id).where(Purchase.workspace_id == ws_id)).all()]
    if po_ids:
        db.execute(delete(PurchaseItem).where(PurchaseItem.purchase_id.in_(po_ids)))

    # workspace_id 보유 테이블 전체 — FK 의존성 역순(자식 먼저) 일괄 삭제
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in ("workspaces", "users", "memberships"):
            continue  # 워크스페이스·계정·멤버십은 cleanup_expired_demos에서 처리
        col = table.c.get("workspace_id")
        if col is not None:
            db.execute(delete(table).where(col == ws_id))
    db.flush()

def block_demo_restricted(user: User, action: str = "이 기능") -> None:
    """데모 계정의 제한 기능 차단 — 초대·연동 토큰·관리 기능 등.

    데모 체험 범위를 벗어나는 기능은 회원가입 안내와 함께 차단한다(서버 강제).
    """
    if user.is_demo:
        raise _err(
            f"데모 체험에서는 {action}을(를) 사용할 수 없습니다. 회원가입하면 모든 기능을 사용할 수 있습니다",
            "DEMO_RESTRICTED", 403,
        )

