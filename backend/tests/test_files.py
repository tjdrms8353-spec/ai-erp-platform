"""공통 파일 관리(4단계-1) 통합 테스트 — 업로드 검증·중복·격리·문서함 연결."""
import hashlib
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

FX = Path(__file__).parent / "fixtures" / "files"


@pytest.fixture()
def client(db_session):
    from app.db.session import get_db

    def override():
        yield db_session

    app.dependency_overrides[get_db] = override
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def _register(client, email, ws_type="PERSONAL"):
    client.post("/api/v1/auth/register",
                json={"email": email, "password": "password123", "display_name": "테스터",
                      "workspace_type": ws_type})


def _auth(client, email):
    return client.post("/api/v1/auth/login",
                       json={"email": email, "password": "password123"}).json()["access_token"]


def _ws(client, token):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["workspaces"][0]["id"]


def _h(token, ws_id):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id)}


def _upload(client, h, fixture, filename=None):
    data = (FX / fixture).read_bytes()
    return client.post("/api/v1/files", headers=h,
                       files={"file": (filename or fixture, io.BytesIO(data))})


@pytest.fixture()
def user_a(client):
    _register(client, "a@example.com")
    t = _auth(client, "a@example.com")
    return _h(t, _ws(client, t))


@pytest.fixture()
def user_b(client):
    _register(client, "b@example.com")
    t = _auth(client, "b@example.com")
    return _h(t, _ws(client, t))


# ── 업로드 검증 ──

def test_upload_png_success(client, user_a):
    r = _upload(client, user_a, "receipt_sample.png")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["mime_type"] == "image/png"
    assert body["extension"] == "png"
    assert body["size"] == len((FX / "receipt_sample.png").read_bytes())
    assert body["sha256"] == hashlib.sha256((FX / "receipt_sample.png").read_bytes()).hexdigest()
    assert body["duplicate"] is False
    # 내부 경로·저장 키 미노출
    assert "storage_key" not in body and "storage_path" not in body


def test_upload_jpeg_and_pdf_success(client, user_a):
    assert _upload(client, user_a, "receipt_sample.jpg").status_code == 201
    r = _upload(client, user_a, "purchase_order_sample.pdf")
    assert r.status_code == 201
    assert r.json()["mime_type"] == "application/pdf"


def test_upload_korean_filename(client, user_a):
    r = _upload(client, user_a, "한글파일명 테스트(영수증).png")
    assert r.status_code == 201
    assert "한글파일명" in r.json()["original_name"]


def test_reject_empty_file(client, user_a):
    assert _upload(client, user_a, "empty.png").status_code == 422


def test_reject_unsupported_type(client, user_a):
    assert _upload(client, user_a, "script.sh").status_code == 422
    assert _upload(client, user_a, "document.txt").status_code == 422


def test_reject_signature_mismatch(client, user_a):
    """PDF 내용을 .png로 위장 — 시그니처 불일치 차단."""
    r = _upload(client, user_a, "fake.png")
    assert r.status_code == 422
    assert r.json()["code"] == "SIGNATURE_MISMATCH"


def test_reject_corrupt_png(client, user_a):
    assert _upload(client, user_a, "corrupt.png").status_code == 422


def test_reject_corrupt_pdf(client, user_a):
    assert _upload(client, user_a, "corrupt.pdf").status_code == 422


def test_reject_oversized_file(client, user_a):
    """20MB 초과 — 청크 계측으로 차단(Content-Length 무관)."""
    big = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * (21 * 1024 * 1024))
    r = client.post("/api/v1/files", headers=user_a, files={"file": ("big.png", big)})
    assert r.status_code == 413


def test_path_traversal_filename_sanitized(client, user_a):
    data = (FX / "receipt_sample.png").read_bytes()
    r = client.post("/api/v1/files", headers=user_a,
                    files={"file": ("../../../etc/passwd.png", io.BytesIO(data))})
    # 경로 요소 제거 후 파일명만 남음 — 저장 식별자는 서버 생성 UUID
    assert r.status_code == 201
    assert "/" not in r.json()["original_name"]


def test_duplicate_same_workspace_reuses(client, user_a):
    """동일 내용 다른 이름 — 해시 동일이면 기존 파일 재사용, 메타데이터 중복 생성 없음."""
    r1 = _upload(client, user_a, "receipt_sample.png")
    r2 = _upload(client, user_a, "same_content_diff_name.png")
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json()["duplicate"] is True


def test_same_name_diff_content_separate(client, user_a):
    """같은 파일명 다른 내용 — 별개 파일."""
    r1 = _upload(client, user_a, "receipt_sample.png", filename="same_name_diff_content.png")
    r2 = _upload(client, user_a, "same_name_diff_content.png")
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]


def test_same_file_different_workspaces_independent(client, user_a, user_b):
    """다른 워크스페이스 동일 파일 — 독립 저장, 존재 여부 비노출."""
    r1 = _upload(client, user_a, "receipt_sample.png")
    r2 = _upload(client, user_b, "receipt_sample.png")
    assert r1.status_code == 201 and r2.status_code == 201
    assert r2.json()["duplicate"] is False  # B는 A의 파일 존재를 알 수 없음


# ── 목록/상세/다운로드/삭제 ──

def test_list_and_detail(client, user_a):
    _upload(client, user_a, "receipt_sample.png")
    _upload(client, user_a, "purchase_order_sample.pdf")
    lst = client.get("/api/v1/files", headers=user_a).json()
    assert lst["total"] == 2
    fid = lst["items"][0]["id"]
    detail = client.get(f"/api/v1/files/{fid}", headers=user_a)
    assert detail.status_code == 200


def test_list_filter_and_search(client, user_a):
    _upload(client, user_a, "receipt_sample.png")
    _upload(client, user_a, "purchase_order_sample.pdf")
    pdfs = client.get("/api/v1/files?ext=pdf", headers=user_a).json()
    assert pdfs["total"] == 1 and pdfs["items"][0]["extension"] == "pdf"
    searched = client.get("/api/v1/files?q=receipt", headers=user_a).json()
    assert searched["total"] == 1


def test_download_content_integrity(client, user_a):
    raw = (FX / "receipt_sample.png").read_bytes()
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    r = client.get(f"/api/v1/files/{fid}/download", headers=user_a)
    assert r.status_code == 200
    assert hashlib.sha256(r.content).hexdigest() == hashlib.sha256(raw).hexdigest()
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in r.headers["content-disposition"]


def test_download_korean_filename_header(client, user_a):
    fid = _upload(client, user_a, "한글파일명 테스트(영수증).png").json()["id"]
    r = client.get(f"/api/v1/files/{fid}/download", headers=user_a)
    assert "filename*=UTF-8''" in r.headers["content-disposition"]


def test_preview_image_ok_pdf_rejected(client, user_a):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    r = client.get(f"/api/v1/files/{fid}/preview", headers=user_a)
    assert r.status_code == 200 and "inline" in r.headers["content-disposition"]
    assert "default-src 'none'" in r.headers["content-security-policy"]
    pid = _upload(client, user_a, "purchase_order_sample.pdf").json()["id"]
    assert client.get(f"/api/v1/files/{pid}/preview", headers=user_a).status_code == 422


def test_delete_and_access_blocked(client, user_a):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    assert client.delete(f"/api/v1/files/{fid}", headers=user_a).status_code == 204
    assert client.get(f"/api/v1/files/{fid}", headers=user_a).status_code == 404
    assert client.get(f"/api/v1/files/{fid}/download", headers=user_a).status_code == 404
    # 삭제 후 동일 파일 재업로드는 새 파일로 처리(삭제본과 무관)
    r = _upload(client, user_a, "receipt_sample.png")
    assert r.status_code == 201 and r.json()["duplicate"] is False


# ── 보안·격리 ──

def test_unauthenticated_blocked(client):
    data = (FX / "receipt_sample.png").read_bytes()
    assert client.post("/api/v1/files", files={"file": ("a.png", io.BytesIO(data))}).status_code in (401, 403)
    assert client.get("/api/v1/files/1/download").status_code in (401, 403)


def test_cross_workspace_blocked(client, user_a, user_b):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    assert client.get(f"/api/v1/files/{fid}", headers=user_b).status_code == 404
    assert client.get(f"/api/v1/files/{fid}/download", headers=user_b).status_code == 404
    assert client.delete(f"/api/v1/files/{fid}", headers=user_b).status_code == 404
    # 목록에도 노출되지 않음
    assert client.get("/api/v1/files", headers=user_b).json()["total"] == 0


def test_nonexistent_file_id(client, user_a):
    """파일 ID 직접 입력 우회 차단."""
    assert client.get("/api/v1/files/99999", headers=user_a).status_code == 404
    assert client.get("/api/v1/files/99999/download", headers=user_a).status_code == 404


# ── 개인 문서함 연결 ──

def test_document_file_link(client, user_a):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    r = client.post("/api/v1/documents", headers=user_a,
                    json={"title": "영수증 보관", "file_id": fid})
    assert r.status_code in (200, 201), r.text
    doc = r.json()
    assert doc["file_id"] == fid


def test_document_link_cross_workspace_blocked(client, user_a, user_b):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    r = client.post("/api/v1/documents", headers=user_b,
                    json={"title": "타인 파일 연결 시도", "file_id": fid})
    assert r.status_code == 403


def test_document_link_nonexistent_blocked(client, user_a):
    r = client.post("/api/v1/documents", headers=user_a,
                    json={"title": "없는 파일", "file_id": 99999})
    assert r.status_code == 422


def test_referenced_file_delete_protected(client, user_a):
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    client.post("/api/v1/documents", headers=user_a, json={"title": "연결 문서", "file_id": fid})
    r = client.delete(f"/api/v1/files/{fid}", headers=user_a)
    assert r.status_code == 409  # 참조 중 삭제 차단
    # 문서 삭제 후에는 파일 삭제 가능
    docs = client.get("/api/v1/documents", headers=user_a).json()
    doc_id = docs["items"][0]["id"] if isinstance(docs, dict) else docs[0]["id"]
    client.delete(f"/api/v1/documents/{doc_id}", headers=user_a)
    assert client.delete(f"/api/v1/files/{fid}", headers=user_a).status_code == 204


def test_document_file_unlink(client, user_a):
    """연결 해제 — file_id를 명시적 null로 수정하면 해제되고 파일은 유지."""
    fid = _upload(client, user_a, "receipt_sample.png").json()["id"]
    r = client.post("/api/v1/documents", headers=user_a, json={"title": "문서", "file_id": fid})
    doc_id = r.json()["id"]
    r2 = client.patch(f"/api/v1/documents/{doc_id}", headers=user_a, json={"file_id": None})
    assert r2.status_code == 200
    assert client.delete(f"/api/v1/files/{fid}", headers=user_a).status_code == 204


# ── B2B 워크스페이스에서도 공통 사용 ──

def test_b2b_workspace_upload(client):
    _register(client, "biz@example.com", ws_type="COMPANY")
    t = _auth(client, "biz@example.com")
    h = _h(t, _ws(client, t))
    r = _upload(client, h, "purchase_order_sample.pdf")
    assert r.status_code == 201
