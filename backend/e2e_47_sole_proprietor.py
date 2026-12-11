"""4단계-7 SOLE_PROPRIETOR 실서버 통합 검증 — AI 문서 등록·권한·멱등성.

실제 실행 중인 backend(127.0.0.1:8000)와 dev.db를 사용한다.
외부 LLM API는 사용하지 않으며, 서버가 ollama 모드이면 로컬 qwen3:4b만 호출한다.
생성되는 데이터는 test.dev 메일의 테스트 워크스페이스에 한정된다.
"""
import io
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import httpx as requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:8000/api/v1"
ROOT = Path(__file__).parent
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" — {detail}" if detail and not cond else ""), flush=True)


pw = "password123"
ts = int(time.time())


def mkuser(tag, ws_type=None):
    email = f"sp47_{tag}_{ts}@test.dev"
    body = {"email": email, "password": pw, "display_name": tag}
    if ws_type:
        body["workspace_type"] = ws_type
    r = requests.post(f"{BASE}/auth/register", json=body, timeout=10)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"register failed {r.status_code}: {r.text[:200]}")
    tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": pw}, timeout=10).json()["access_token"]
    me = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}, timeout=10).json()
    ws = me["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}, ws, me, email


def wait_ocr(H, job_id, timeout=150):
    for _ in range(timeout * 2):
        j = requests.get(f"{BASE}/ocr/jobs/{job_id}", headers=H, timeout=10).json()
        if j["status"] in ("completed", "partial", "failed"):
            return j
        time.sleep(0.5)
    raise TimeoutError("OCR timeout")


def wait_analysis(H, analysis_id, timeout=180):
    for _ in range(timeout * 2):
        j = requests.get(f"{BASE}/analysis/jobs/{analysis_id}", headers=H, timeout=10).json()
        if j["status"] in ("completed", "review", "failed"):
            return j
        time.sleep(0.5)
    raise TimeoutError("analysis timeout")


def upload_ocr_analyze(H, filename, data):
    r = requests.post(f"{BASE}/files", headers=H, files={"file": (filename, io.BytesIO(data))}, timeout=30)
    if r.status_code not in (200, 201):
        return None, None, f"upload {r.status_code}: {r.text[:160]}"
    fid = r.json()["id"]
    ro = requests.post(f"{BASE}/ocr/files/{fid}", headers=H, timeout=20)
    if ro.status_code not in (200, 201, 202):
        return fid, None, f"ocr start {ro.status_code}: {ro.text[:160]}"
    ocr = wait_ocr(H, ro.json()["id"])
    if ocr["status"] not in ("completed", "partial"):
        return fid, None, f"ocr status={ocr['status']} {ocr.get('error_detail')}"
    ra = requests.post(f"{BASE}/analysis/ocr-jobs/{ocr['id']}", headers=H, timeout=20)
    if ra.status_code != 202:
        return fid, None, f"analysis start {ra.status_code}: {ra.text[:160]}"
    analysis = wait_analysis(H, ra.json()["id"])
    # 로컬 모델 첫 로딩/일시 오류는 사용자가 재시도할 수 있는 흐름이므로 한 번만 서버 재시도 API를 사용한다.
    if analysis["status"] == "failed":
        retry = requests.post(f"{BASE}/analysis/jobs/{analysis['id']}/retry", headers=H, timeout=20)
        if retry.status_code == 202:
            analysis = wait_analysis(H, analysis["id"])
    return fid, analysis, ""


print("=== SOLE_PROPRIETOR AI 문서 등록·권한 검증 ===")
H, ws, me, owner_email = mkuser("owner", "SOLE_PROPRIETOR")
check("SOLE_PROPRIETOR 워크스페이스 생성", me["workspaces"][0].get("type") == "SOLE_PROPRIETOR", str(me["workspaces"][0]))

# 워크스페이스 유형별 AI 등록 대상 — business 대상은 허용, personal 대상은 자동 제외
rt = requests.get(f"{BASE}/mapping/targets", headers=H, timeout=10)
targets = [x.get("code") for x in rt.json()] if rt.status_code == 200 else []
check("AI 등록 대상 API", rt.status_code == 200, rt.text[:160])
check("B2B 지출 대상 허용", "b2b_expense" in targets, str(targets))
check("B2B 매출 대상 허용", "b2b_sale_quote_draft" in targets, str(targets))
check("B2C 개인 거래 대상 자동 차단", "b2c_transaction" not in targets, str(targets))
check("B2C 개인 문서함 대상 자동 차단", "b2c_document" not in targets, str(targets))

# 지출 분류 준비 — 시스템 분류가 없으면 테스트 분류 생성
rc = requests.get(f"{BASE}/expense-categories", headers=H, timeout=10)
cat = None
if rc.status_code == 200:
    items = rc.json()
    if isinstance(items, dict):
        items = items.get("items", [])
    cat = items[0] if items else None
if cat is None:
    cr = requests.post(f"{BASE}/expense-categories", headers=H, json={"name": "sp47검증비용"}, timeout=10)
    cat = cr.json() if cr.status_code in (200, 201) else None
check("지출 분류 준비", cat is not None and "id" in cat, rc.text[:160])

# 실제 파일 업로드 → Tesseract OCR → 현재 서버 Provider 분석 → 매핑
png = (ROOT / "tests/fixtures/ocr/receipt_kr.png").read_bytes()
fid, analysis, err = upload_ocr_analyze(H, "sp47_receipt.png", png)
check("문서 업로드·OCR·AI 분석 완료", analysis is not None and analysis.get("status") in ("completed", "review"), err or str(analysis))
mid = None
job = {"_error": "analysis unavailable"}
if analysis is not None and analysis.get("status") in ("completed", "review"):
    rm = requests.post(f"{BASE}/mapping/analyses/{analysis['id']}", headers=H, timeout=20)
    check("매핑 생성", rm.status_code in (200, 201), rm.text[:200])
    if rm.status_code in (200, 201):
        mapping = rm.json()
        mid = mapping["id"]
        check("SOLE receipt는 B2B 지출 대상 선택", mapping.get("target_code") == "b2b_expense", str(mapping))
        detail = requests.get(f"{BASE}/mapping/jobs/{mid}", headers=H, timeout=10).json()
        check("B2C 계정 후보 생성 안 함", "account" not in (detail.get("candidates") or {}), str((detail.get("candidates") or {}).keys()))
        rr = requests.post(f"{BASE}/reviews", headers=H, json={"mapping_id": mid}, timeout=20)
        if rr.status_code != 201:
            job = {"_error": f"review create {rr.status_code}: {rr.text[:200]}"}
        else:
            job = rr.json()

check("검토 작업 생성", "id" in job, str(job.get("_error", job)))
review_id = job.get("id")
expense_id = None
if review_id:
    # 사용자 검토 수정 — LLM/OCR 추출값과 무관하게 필수 업무값을 서버 검증에 맞게 보정
    edits = {
        "category_id": cat["id"],
        "amount": "6500",
        "expense_date": "2026-01-15",
        "payee": "sp47검증상점",
        "payment_method": "현금",
    }
    re_ = requests.patch(f"{BASE}/reviews/{review_id}", headers=H,
                         json={"edits": edits, "version": job["version"], "reason": "원문 영수증 확인"}, timeout=20)
    check("사용자 검토 수정", re_.status_code == 200, re_.text[:200])
    if re_.status_code == 200:
        job = re_.json()
        rv = requests.post(f"{BASE}/reviews/{review_id}/revalidate", headers=H, timeout=20)
        check("최신 서버 검증 실행", rv.status_code == 200, rv.text[:200])
        if rv.status_code == 200:
            job = rv.json()
            verrors = (job.get("validation") or {}).get("errors") or []
            check("필수값 검증 오류 없음", len(verrors) == 0, str(verrors))
            ra = requests.post(f"{BASE}/reviews/{review_id}/approve", headers=H,
                               json={"version": job["version"]}, timeout=20)
            check("검토 승인", ra.status_code == 200 and ra.json().get("status") == "approved", ra.text[:200])
            if ra.status_code == 200:
                idem = f"sp47-{ts}"
                rr = requests.post(f"{BASE}/reviews/{review_id}/register",
                                   headers={**H, "Idempotency-Key": idem},
                                   json={"version": ra.json()["version"]}, timeout=30)
                check("실제 지출 등록", rr.status_code == 200 and rr.json().get("status") == "registered", rr.text[:240])
                if rr.status_code == 200:
                    body = rr.json()
                    expense_id = body.get("registered_record_id")
                    check("등록 레코드 유형 expense", body.get("registered_record_type") == "expense", str(body))
                    # HTTP API 반영 확인
                    le = requests.get(f"{BASE}/expenses", headers=H, timeout=10)
                    items = le.json()
                    if isinstance(items, dict):
                        items = items.get("items", [])
                    mine = next((x for x in items if x.get("id") == expense_id), None)
                    check("경비 목록 API 반영", mine is not None and float(mine.get("amount", 0)) == 6500.0,
                          str(mine)[:200])
                    # 실제 dev.db 반영 확인 — HTTP 응답만으로 판단하지 않음
                    con = sqlite3.connect(ROOT / "dev.db")
                    row = con.execute(
                        "SELECT amount, expense_date, category_id, workspace_id FROM expenses WHERE id=?",
                        (expense_id,),
                    ).fetchone()
                    con.close()
                    check("dev.db 지출 row 존재", row is not None, f"expense_id={expense_id}")
                    if row:
                        check("dev.db 금액·날짜·워크스페이스 정합", float(row[0]) == 6500.0 and row[1] == "2026-01-15" and row[3] == ws,
                              str(row))
                    # 동일 멱등키 재시도 — 기존 결과 재사용/중복 등록 없음
                    rr2 = requests.post(f"{BASE}/reviews/{review_id}/register",
                                        headers={**H, "Idempotency-Key": idem},
                                        json={"version": rr.json()["version"]}, timeout=20)
                    con = sqlite3.connect(ROOT / "dev.db")
                    cnt = con.execute(
                        "SELECT COUNT(*) FROM expenses WHERE workspace_id=? AND amount=6500 AND expense_date='2026-01-15'",
                        (ws,),
                    ).fetchone()[0]
                    con.close()
                    check("동일 멱등키 재시도 중복 등록 없음", rr2.status_code in (200, 409) and cnt == 1,
                          f"status={rr2.status_code}, count={cnt}")
                    rr3 = requests.post(f"{BASE}/reviews/{review_id}/register",
                                        headers={**H, "Idempotency-Key": f"sp47-other-{ts}"},
                                        json={"version": rr.json()["version"]}, timeout=20)
                    check("다른 멱등키 충돌 차단", rr3.status_code == 409, f"got {rr3.status_code}")

# viewer 권한 — 조회는 허용, 승인·등록은 차단
VH, _, _, viewer_email = mkuser("viewer")
inv = requests.post(f"{BASE}/workspaces/{ws}/invites", headers={"Authorization": H["Authorization"]},
                    json={"email": viewer_email, "role": "viewer"}, timeout=10)
if inv.status_code in (200, 201):
    token = inv.json().get("token")
    acc = requests.post(f"{BASE}/invites/{token}/accept", headers={"Authorization": VH["Authorization"]}, timeout=10)
    check("viewer 초대 수락", acc.status_code in (200, 201), acc.text[:160])
    VH["X-Workspace-Id"] = str(ws)
    lr = requests.get(f"{BASE}/reviews", headers=VH, timeout=10)
    check("viewer 검토 목록 조회 허용", lr.status_code == 200, lr.text[:120])
    if review_id:
        va = requests.post(f"{BASE}/reviews/{review_id}/approve", headers=VH, json={"version": 1}, timeout=10)
        vr = requests.post(f"{BASE}/reviews/{review_id}/register", headers=VH, json={"version": 1}, timeout=10)
        check("viewer 승인 차단", va.status_code == 403, f"got {va.status_code}")
        check("viewer 등록 차단", vr.status_code == 403, f"got {vr.status_code}")
else:
    check("viewer 초대 생성", False, inv.text[:160])

# 브라우저 검증용 최소 메타데이터 — 비밀번호는 출력하지 않고 로컬 TEMP에만 저장
if review_id:
    meta = {
        "email": owner_email,
        "password": pw,
        "workspace_id": ws,
        "review_id": review_id,
        "expense_id": expense_id,
    }
    meta_path = Path(os.environ.get("TEMP", str(ROOT))) / "aierp_sole_validation.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"browser_meta_saved={meta_path}")

passed = sum(1 for _, ok in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
