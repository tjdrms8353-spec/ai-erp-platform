"""사업자등록번호 결정적 후보 추출·검증 — OCR 원문 스캔용.

안전 원칙:
- 원문에 없는 번호를 생성하지 않는다.
- 체크섬 불합격 번호를 합격으로 수정하지 않는다 — 불합격 후보는 별도 표시한다.
- 체크섬 통과만으로 실제 등록 사업자를 확정하지 않는다(형식 유효성일 뿐).
"""
import re

# 숫자 10자리 — 하이픈·공백 혼합 허용(000-00-00000, 000 00 00000, 0000000000)
_CANDIDATE_RE = re.compile(r"(?<!\d)(\d{3})[- ]?(\d{2})[- ]?(\d{5})(?!\d)")
_LABEL_RE = re.compile(r"(사업자\s*등록\s*번호|사업자번호|등록번호|사업자\s*번호)")
_VENDOR_ROLE_RE = re.compile(r"(공급자|공급하는자|판매자|발행인)")
_CUSTOMER_ROLE_RE = re.compile(r"(공급받는자|공급 받는 자|구매자|수신자|매수자)")

_WEIGHTS = [1, 3, 7, 1, 3, 7, 1, 3, 5]


def normalize_bizno(text: str) -> str | None:
    """하이픈·공백을 제거한 10자리 숫자만 반환 — 형식이 아니면 None."""
    digits = re.sub(r"[^\d]", "", text or "")
    return digits if len(digits) == 10 else None


def checksum_valid(digits: str) -> bool:
    """국세청 사업자등록번호 체크섬 검증(10자리 숫자 문자열)."""
    if len(digits) != 10 or not digits.isdigit():
        return False
    nums = [int(c) for c in digits]
    total = sum(n * w for n, w in zip(nums[:9], _WEIGHTS))
    total += (nums[8] * _WEIGHTS[8]) // 10
    check = (10 - (total % 10)) % 10
    return check == nums[9]


def format_bizno(digits: str) -> str:
    return f"{digits[:3]}-{digits[3:5]}-{digits[5:]}"


def scan_bizno_candidates(ocr_text: str) -> list[dict]:
    """OCR 원문에서 사업자등록번호 후보를 결정적으로 스캔.

    반환 항목: digits(정규화), formatted, checksum(통과 여부), labeled(라벨 인접 여부),
    position(원문 위치), raw(원문 표현). 중복 번호는 첫 발견 위치만 유지한다.
    """
    if not ocr_text:
        return []
    candidates: list[dict] = []
    seen: set[str] = set()
    for m in _CANDIDATE_RE.finditer(ocr_text):
        digits = m.group(1) + m.group(2) + m.group(3)
        if digits in seen:
            continue
        seen.add(digits)
        # 라벨 인접성 — 후보 앞 40자 내에 라벨이 있는지
        window = ocr_text[max(0, m.start() - 40):m.start()]
        labeled = bool(_LABEL_RE.search(window))
        # 역할 인식 — 후보 앞 80자 내에서 가장 가까운 역할 라벨(공급자/공급받는 자 구분)
        role_window = ocr_text[max(0, m.start() - 80):m.start()]
        role = None
        vendor_m = list(_VENDOR_ROLE_RE.finditer(role_window))
        customer_m = list(_CUSTOMER_ROLE_RE.finditer(role_window))
        if vendor_m and not customer_m:
            role = "vendor"
        elif customer_m and not vendor_m:
            role = "customer"
        elif vendor_m and customer_m:
            role = "vendor" if vendor_m[-1].start() > customer_m[-1].start() else "customer"
        candidates.append({
            "digits": digits,
            "formatted": format_bizno(digits),
            "checksum": checksum_valid(digits),
            "labeled": labeled,
            "role": role,
            "position": m.start(),
            "raw": m.group(0),
        })
    # 라벨 인접 → 체크섬 통과 순 우선 정렬(결정적)
    candidates.sort(key=lambda c: (not c["labeled"], not c["checksum"], c["position"]))
    return candidates
