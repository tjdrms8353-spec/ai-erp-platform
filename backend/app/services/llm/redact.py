"""외부 AI 전송 전 민감정보 마스킹 — Gemini 등 외부 Provider 전송 경로에만 적용.

목적: 개인정보(이메일·전화·주민번호)·금융 식별자(계좌·카드)·사업자번호가
외부 AI로 그대로 전송되지 않도록 패턴 기반으로 치환한다.
한계: 이름·거래처명·금액 등 비정형 데이터는 마스킹 불가 — 외부 전송 승인 시
사용자가 이 잔여 위험을 알아야 하며, 이 모듈은 최소화 수단일 뿐 완전한 보호가 아니다.
"""
import re

_PATTERNS: list[tuple[re.Pattern, str]] = [
    # 주민등록번호 유사(6자리-7자리) — 사업자번호보다 먼저 검사
    (re.compile(r"\b\d{6}-[1-4]\d{6}\b"), "[주민번호]"),
    # 사업자등록번호(3-2-5)
    (re.compile(r"\b\d{3}-\d{2}-\d{5}\b"), "[사업자번호]"),
    # 이메일
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[이메일]"),
    # 휴대폰·일반전화(010-1234-5678 / 02-123-4567 등)
    (re.compile(r"\b0\d{1,2}-\d{3,4}-\d{4}\b"), "[전화번호]"),
    # 카드번호(4-4-4-4)
    (re.compile(r"\b(?:\d{4}-){3}\d{4}\b"), "[카드번호]"),
    # 계좌번호 유사(10~14자리 연속 숫자, 하이픈 포함 장단)
    (re.compile(r"\b\d{3,6}-\d{2,6}-\d{6,9}\b"), "[계좌번호]"),
    # API 키·토큰 유사 장문 문자열(32자 이상 영숫자 혼합)
    (re.compile(r"\b(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{32,}\b"), "[토큰]"),
]


def redact_sensitive(text: str) -> str:
    """민감정보 패턴을 치환한 사본을 반환한다. 원본은 변경하지 않는다."""
    if not text:
        return text
    out = text
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def redact_sensitive_with_count(text: str) -> tuple[str, int]:
    """마스킹 결과와 치환 건수를 함께 반환 — 외부 전송 시 민감 패턴 존재 여부 감사용."""
    if not text:
        return text, 0
    out = text
    count = 0
    for pattern, replacement in _PATTERNS:
        out, n = pattern.subn(replacement, out)
        count += n
    return out, count
