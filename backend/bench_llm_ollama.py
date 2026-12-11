"""4단계-3C 실제 로컬 LLM(qwen3:4b, Ollama) 문서 분석 벤치마크.

Mock/규칙과 달리 실제 LLM 추론 결과만 측정한다. 정답은 테스트 문서의 기대값이며
LLM이 반환한 값과 비교한다 - 사전 정답을 LLM 출력으로 사용하지 않는다.
"""
import json
import sys
import time

sys.path.insert(0, ".")
from app.services.llm.ollama import OllamaProvider

# 실제 OCR 결과를 사용 - 테스트용 가상 문서를 실제 Tesseract로 OCR한 텍스트
CASES = [
    {
        "name": "receipt_kr",
        "ocr_text_file": "tests/fixtures/ocr/bench/receipt_kr.ocr.txt",
        "expect": {
            "doc_type": "receipt",
            "total_amount": 6500,
            "business_number": "123-45-67890",
            "doc_date": "2026-12-15",
            "vendor_name_contains": "가상마트",
        },
    },
    {
        "name": "receipt_en",
        "ocr_text_file": "tests/fixtures/ocr/bench/receipt_en.ocr.txt",
        "expect": {"doc_type": "receipt"},
    },
    {
        "name": "mixed_kr_en",
        "ocr_text_file": "tests/fixtures/ocr/bench/mixed_kr_en.ocr.txt",
        "expect": {
            "doc_type_in": ["statement", "receipt", "general"],
            "total_amount": 137505,
        },
    },
]


def norm_amount(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    import re
    digits = re.sub(r"[^\d]", "", str(v))
    return int(digits) if digits else None


def main():
    provider = OllamaProvider()
    ok, reason = provider.available()
    if not ok:
        print(f"OLLAMA UNAVAILABLE: {reason}")
        sys.exit(2)
    print(f"ollama model: {provider.model_version or provider.model}")

    results = []
    for case in CASES:
        text = open(case["ocr_text_file"], encoding="utf-8").read()
        expect = case["expect"]
        start = time.monotonic()
        try:
            res = provider.analyze(text, [])
        except Exception as exc:
            results.append({"name": case["name"], "error": f"{type(exc).__name__}: {exc}"})
            print(f"{case['name']}: ERROR {type(exc).__name__}")
            continue
        elapsed = int((time.monotonic() - start) * 1000)

        row = {
            "name": case["name"],
            "elapsed_ms": elapsed,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "doc_type": res.doc_type,
            "checks": {},
        }
        if "doc_type" in expect:
            row["checks"]["doc_type_exact"] = res.doc_type == expect["doc_type"]
        if "doc_type_in" in expect:
            row["checks"]["doc_type_in"] = res.doc_type in expect["doc_type_in"]
        fields = res.extracted or {}
        if "total_amount" in expect:
            got = norm_amount(fields.get("total_amount"))
            row["checks"]["total_amount"] = got == expect["total_amount"]
            row["total_amount_extracted"] = got
        if "business_number" in expect:
            got = (fields.get("business_number") or "").strip()
            row["checks"]["business_number"] = got == expect["business_number"]
            row["business_number_extracted"] = got
        if "doc_date" in expect:
            got = (fields.get("doc_date") or "").strip()
            row["checks"]["doc_date"] = got == expect["doc_date"]
            row["doc_date_extracted"] = got
        if "vendor_name_contains" in expect:
            got = fields.get("vendor_name") or ""
            row["checks"]["vendor_name"] = expect["vendor_name_contains"] in got
            row["vendor_name_extracted"] = got
        passed = sum(1 for v in row["checks"].values() if v)
        total = len(row["checks"])
        row["score"] = f"{passed}/{total}"
        print(f"{case['name']}: {row['score']} - type={res.doc_type} {elapsed}ms in={res.input_tokens} out={res.output_tokens}")
        results.append(row)

    out = {"model": provider.model_version or provider.model, "results": results}
    open("tests/fixtures/ocr/bench/llm_bench_result.json", "w", encoding="utf-8").write(
        json.dumps(out, ensure_ascii=False, indent=1))
    print("saved: tests/fixtures/ocr/bench/llm_bench_result.json")


if __name__ == "__main__":
    main()
