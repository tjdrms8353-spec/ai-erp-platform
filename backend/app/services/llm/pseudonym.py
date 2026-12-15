"""외부 AI 전송용 가명화 — 비정형 민감정보(금액·이름·거래처명)를 임시 식별자로 치환.

설계:
- 외부 LLM에는 가명화된 '구조'만 전달하고, 실제 값은 서버에만 보관한다.
- LLM이 추출한 파라미터의 플레이스홀더는 서버에서 원래 값으로 복원(unmap)한다.
- 패턴 기반 마스킹(redact)과 별개 계층 — 금액·인명·거래처명 등 비정형을 다룬다.
"""
import re

# 한국어 금액 표현 — 5,000원 / 50만원 / 3억 / 1000만 등
_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:만|억|천|백)?\s*원|\d[\d,]*\s*(?:만|억)(?!\s*원)")
# 따옴표로 감싼 이름 — "한빛상사" / '홍길동'
_QUOTED = re.compile(r"[\"'“‘]([^\"'“”‘’]{1,30})[\"'”’]")



# 한국어 엔티티 휴리스틱 — DB에 없는 '신규' 이름도 마스킹하기 위한 결정적 추출.
# ① 기업 접미사(상사·물산·주식회사 등)로 끝나는 토큰 ② 을/를/에게/께 조사 앞의 2자+ 한글 토큰.
# 과도한 치환은 안전(복원되므로 기능 손상 없음) — 누락만이 위험이라 넓게 잡는다.
_ORG_SUFFIX = re.compile(r"[가-힣A-Za-z0-9]{2,30}(?:주식회사|상사|물산|기업|공사|마트|상점|식당|학원|병원|약국|은행|건설|전자|제약|로지스|산업|네트웍스|네트워크|시스템|테크|랩|스튜디오|컴퍼니|코리아)")
# 인명+호칭 — 홍길동님/김대표/이팀장 등. 호칭이 붙은 이름은 고유명사로 간주
_PERSON_TITLE = re.compile(r"(?<![가-힣])([가-힣]{2,4})(?=님|씨|대표|팀장|과장|부장|이사|사장|실장|차장)")
_OBJ_PARTICLE = re.compile(r"(?<![가-힣])([가-힣]{2,15})(?=을|를|에게|께)")



# 업무 일반명사 — 의도를 결정하는 핵심 용어는 가명화하지 않는다(과잉 치환 시 의도 파괴)
_BUSINESS_TERMS = {
    "거래처", "고객", "공급처", "매출", "매입", "상품", "제품", "일정", "할일", "할 일",
    "지출", "수입", "직원", "거래", "문서", "계좌", "예산", "재고", "알림", "메모",
    "카테고리", "보고서", "미수금", "입금", "출금", "송금", "견적", "주문", "발주",
}


class Pseudonymizer:
    """요청 단위 가명화기 — 매핑은 서버 메모리에만 존재하며 외부로 나가지 않는다."""

    def __init__(self, entity_names: list[str] | None = None):
        self._map: dict[str, str] = {}
        self._amounts: list[str] = []
        self._names: list[str] = []
        # 워크스페이스 실제 엔티티 이름(거래처·상품) — 긴 이름부터 치환
        self._entities = sorted({n for n in (entity_names or []) if n and len(n) >= 2},
                                key=len, reverse=True)

    def _mask_particle_name(self, m) -> str:
        """목적격 조사 앞 명사 가명화 — 단 업무 일반명사는 의도 유지를 위해 보존."""
        word = m.group(1)
        if word in _BUSINESS_TERMS:
            return m.group(0)
        return self._put(word, "이름")

    def _put(self, value: str, prefix: str) -> str:
        for ph, v in self._map.items():
            if v == value:
                return ph
        idx = sum(1 for k in self._map if k.startswith(f"[{prefix}")) + 1
        ph = f"[{prefix}{idx}]"
        self._map[ph] = value
        return ph

    def mask(self, text: str) -> str:
        if not text:
            return text
        out = text
        for name in self._entities:
            if name in out:
                out = out.replace(name, self._put(name, "거래처"))
        out = _ORG_SUFFIX.sub(lambda m: self._put(m.group(0), "거래처"), out)
        out = _PERSON_TITLE.sub(lambda m: self._put(m.group(1), "이름"), out)
        out = _OBJ_PARTICLE.sub(self._mask_particle_name, out)
        out = _AMOUNT.sub(lambda m: self._put(m.group(0), "금액"), out)
        out = _QUOTED.sub(lambda m: self._put(m.group(1), "이름"), out)
        return out

    def unmap(self, text):
        """LLM 출력의 플레이스홀더를 원래 값으로 복원 — 문자열·dict·list 재귀 처리.

        LLM이 괄호를 깨뜨린 변형([거래처1] → 거래처1)도 값 전체가 플레이스홀더일 때만 복원한다
        (부분 문자열 치환은 하지 않아 오복원을 방지)."""
        if isinstance(text, str):
            out = text
            for ph, v in self._map.items():
                out = out.replace(ph, v)
                bare = ph.strip("[]")
                if out.strip() in (bare, ph):
                    out = v if out.strip() == bare else out
            if out in self._map.values():
                return out
            for ph, v in self._map.items():
                if out.strip() == ph.strip("[]"):
                    return v
            return out
        if isinstance(text, dict):
            return {k: self.unmap(v) for k, v in text.items()}
        if isinstance(text, list):
            return [self.unmap(v) for v in text]
        return text
