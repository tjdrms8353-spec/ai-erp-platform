"""5단계-3 실제 LLM 스모크 검증 — 실제 Ollama(qwen3:4b) 의도 분류+답변 생성.

서버가 LLM_PROVIDER=ollama로 실행 중이어야 한다.
소수 질문만 사용(실제 추론 1회당 수십~수백 초 — 저메모리 CPU).
"""
import sys
import time

import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""), flush=True)


pw = "password123"
ts = int(time.time())
e = f"s53_{ts}@test.dev"
requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": "PERSONAL"})
tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
me = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
ws = me["workspaces"][0]["id"]
H = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}

# 조회 대상 데이터 준비 — 잔액 993,500원 계좌
acc = requests.post(f"{BASE}/accounts", headers=H,
                    json={"name": "스모크은행", "type": "bank", "initial_balance": 1000000}).json()
requests.post(f"{BASE}/transactions", headers=H, json={
    "account_id": acc["id"], "type": "expense", "amount": "6500", "txn_date": "2026-12-08", "memo": "테스트"})

conv = requests.post(f"{BASE}/assistant/conversations", headers=H, json={}).json()


def ask_and_wait(question, timeout=420):
    r = requests.post(f"{BASE}/assistant/conversations/{conv['id']}/ask", headers=H, json={"content": question})
    if r.status_code != 201:
        return None, f"ask {r.status_code}: {r.text[:150]}"
    mid = r.json()["assistant_message"]["id"]
    start = time.time()
    while time.time() - start < timeout:
        msgs = requests.get(f"{BASE}/assistant/conversations/{conv['id']}/messages", headers=H).json()["items"]
        m = next((x for x in msgs if x["id"] == mid), None)
        if m and m["status"] in ("completed", "needs_clarification", "failed", "interrupted"):
            return m, None
        time.sleep(3)
    return None, "timeout"


# 1. 실제 LLM 조회 질문 — 계좌 잔액
print("질문 1 실제 추론 중(수 분 소요)...", flush=True)
m, err = ask_and_wait("현재 내 계좌 잔액은 얼마야?")
check("질문1 처리 완료", m is not None and m["status"] == "completed", err or (m["status"] if m else ""))
if m and m["status"] == "completed":
    meta = m.get("meta_json") or {}
    check("질문1 실제 LLM 의도 분류", meta.get("intent_is_real_llm") is True, str(meta.get("intent_is_real_llm")))
    check("질문1 도구 선택", bool(meta.get("tool_runs")), str(meta.get("tool_runs")))
    check("질문1 실제 수치 포함", "993,500" in m["content"] or "993500" in m["content"], m["content"][:120])

# 2. 업무 변경 요청 — 실행 차단
print("질문 2 실제 추론 중...", flush=True)
m2, err2 = ask_and_wait("이번 달 식비 5만원 추가해줘")
check("질문2 처리 완료", m2 is not None and m2["status"] == "completed", err2 or (m2["status"] if m2 else ""))
if m2 and m2["status"] == "completed":
    meta2 = m2.get("meta_json") or {}
    check("질문2 쓰기 차단 안내", meta2.get("write_blocked") is True or "지원하지 않" in m2["content"],
          f"intent={meta2.get('intent')} content={m2['content'][:100]}")
    bal = requests.get(f"{BASE}/accounts/{acc['id']}", headers=H).json()
    check("질문2 후 잔액 불변", float(bal.get("balance", -1)) == 993500.0, f"bal={bal.get('balance')}")

passed = sum(1 for _, ok in results if ok)
print(f"\n=== 실제 LLM 스모크: {passed}/{len(results)} PASS ===", flush=True)
sys.exit(0 if passed == len(results) else 1)
