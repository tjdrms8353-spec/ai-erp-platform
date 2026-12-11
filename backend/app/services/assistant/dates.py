"""한국어 자연어 날짜·기간 표현의 결정적 서버 해석.

LLM이 임의로 현재 날짜를 생성하지 못하도록, 상대 날짜 표현은 반드시 이 모듈로
서버 기준 실제 날짜 범위로 변환한다.

시간대 정책: 기존 조회 도구와 동일하게 서버 로컬 날짜(date.today())를 사용한다.
현재 개발·운영 대상이 한국 사용자이고 서버가 Asia/Seoul 환경에서 동작한다는
기존 정책을 따르며, 별도 타임존 변환은 도입하지 않는다(기존 도구와의 일관성).

주간 기준: ISO 관례에 따라 월요일 시작~일요일 종료.
"""
import re
from datetime import date, timedelta

# 지원하는 상대 기간 표현 → 정규 키
PERIOD_ALIASES = {
    "오늘": "today",
    "금일": "today",
    "어제": "yesterday",
    "이번 주": "this_week",
    "이번주": "this_week",
    "금주": "this_week",
    "지난주": "last_week",
    "지난 주": "last_week",
    "저번주": "last_week",
    "저번 주": "last_week",
    "이번 달": "this_month",
    "이번달": "this_month",
    "금월": "this_month",
    "이번 월": "this_month",
    "지난달": "last_month",
    "지난 달": "last_month",
    "저번달": "last_month",
    "저번 달": "last_month",
    "전월": "last_month",
    "올해": "this_year",
    "금년": "this_year",
    "작년": "last_year",
    "지난해": "last_year",
    "최근 일주일": "recent_7d",
    "최근 7일": "recent_7d",
    "최근 30일": "recent_30d",
    "최근 한 달": "recent_30d",
}

_RECENT_N = re.compile(r"^최근\s*(\d+)\s*일$")
_EXPLICIT_RANGE = re.compile(
    r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\s*[~\-–]\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$"
)
_EXPLICIT_SINGLE = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_MONTH_EXPR = re.compile(r"^(\d{4})년\s*(\d{1,2})월$")


def _month_range(year: int, month: int) -> tuple[date, date]:
    first = date(year, month, 1)
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    return first, nxt - timedelta(days=1)


def resolve_period(expr: str | None, today: date | None = None) -> tuple[date | None, date | None, str | None]:
    """한국어 기간 표현을 (from_date, to_date, 정규화된 표현)으로 변환.

    인식할 수 없는 표현이면 (None, None, None) — 임의 추측하지 않는다.
    today는 테스트 주입용이며 기본은 서버 로컬 날짜.
    """
    if not expr or not expr.strip():
        return None, None, None
    today = today or date.today()
    key = re.sub(r"\s+", " ", expr.strip())

    # 최근 N일 — N은 1~370일로 제한(기존 조회 기간 상한과 일치)
    m = _RECENT_N.match(key)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 370:
            return today - timedelta(days=n - 1), today, f"최근 {n}일"
        return None, None, None

    # 명시적 범위 2026-01-01~2026-01-31
    m = _EXPLICIT_RANGE.match(key)
    if m:
        try:
            f = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            t = date(int(m.group(4)), int(m.group(5)), int(m.group(6)))
        except ValueError:
            return None, None, None
        if f <= t:
            return f, t, f"{f.isoformat()}~{t.isoformat()}"
        return None, None, None

    # 명시적 단일 날짜
    m = _EXPLICIT_SINGLE.match(key)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None, None, None
        return d, d, d.isoformat()

    # 2026년 3월
    m = _MONTH_EXPR.match(key)
    if m:
        try:
            f, t = _month_range(int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None, None, None
        return f, t, f"{m.group(1)}년 {int(m.group(2))}월"

    normalized = PERIOD_ALIASES.get(key) or PERIOD_ALIASES.get(key.replace(" ", ""))
    if normalized == "today":
        return today, today, "오늘"
    if normalized == "yesterday":
        return today - timedelta(days=1), today - timedelta(days=1, ), "어제"
    if normalized == "this_week":
        monday = today - timedelta(days=today.weekday())
        return monday, monday + timedelta(days=6), "이번 주"
    if normalized == "last_week":
        monday = today - timedelta(days=today.weekday() + 7)
        return monday, monday + timedelta(days=6), "지난주"
    if normalized == "this_month":
        f, t = _month_range(today.year, today.month)
        return f, t, "이번 달"
    if normalized == "last_month":
        year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        f, t = _month_range(year, month)
        return f, t, "지난달"
    if normalized == "this_year":
        return date(today.year, 1, 1), date(today.year, 12, 31), "올해"
    if normalized == "last_year":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31), "작년"
    if normalized == "recent_7d":
        return today - timedelta(days=6), today, "최근 7일"
    if normalized == "recent_30d":
        return today - timedelta(days=29), today, "최근 30일"
    return None, None, None


def extract_period_expression(text: str) -> str | None:
    """사용자 질문에서 기간 표현 후보를 탐지 — LLM 출력 검증과 규칙 기반 폴백에 사용.

    가장 구체적인(긴) 표현을 우선 매칭한다. 없으면 None.
    """
    if not text:
        return None
    # 명시적 범위 최우선
    m = re.search(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s*[~\-–]\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", text)
    if m:
        return m.group(0)
    m = re.search(r"\d{4}년\s*\d{1,2}월", text)
    if m:
        return m.group(0)
    m = re.search(r"최근\s*\d+\s*일", text)
    if m:
        return m.group(0)
    # 긴 표현 우선 정렬
    for alias in sorted(PERIOD_ALIASES, key=len, reverse=True):
        if alias in text:
            return alias
    return None
