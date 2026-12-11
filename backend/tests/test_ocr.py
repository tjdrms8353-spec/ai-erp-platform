"""OCR(4단계-2) 테스트 — 실제 Tesseract 실행 통합 테스트와 서비스 단위 테스트.

실제 엔진 실행 테스트는 Tesseract 설치·언어팩이 필요 — 없으면 skip(기존 기능 중단 없음).
"""
import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.ocr.engine import ocr_available

FX = Path(__file__).parent / "fixtures" / "ocr"
FXF = Path(__file__).parent / "fixtures" / "files"

OCR_OK, OCR_SKIP_REASON = ocr_available()
needs_engine = pytest.mark.skipif(not OCR_OK, reason=f"OCR 엔진 미준비({OCR_SKIP_REASON})")


@pytest.fixture()
def client(db_session):
    from app.db.session import get_db

    def override():
        yield db_session

    app.dependency_overrides[get_db] = override
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def _setup(client, email="ocr@example.com", ws_type="PERSONAL"):
    client.post("/api/v1/auth/register",
                json={"email": email, "password": "password123", "display_name": "u",
                      "workspace_type": ws_type})
    t = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"}).json()["access_token"]
    ws = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t}"}).json()["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {t}", "X-Workspace-Id": str(ws)}


def _upload(client, h, path: Path, filename=None):
    return client.post("/api/v1/files", headers=h,
                       files={"file": (filename or path.name, io.BytesIO(path.read_bytes()))})


def _pump(db):
    """테스트용 동기 워커 — pending 작업을 같은 세션에서 즉시 처리(실제 서버는 백그라운드 스레드)."""
    from sqlalchemy import select

    from app.db.models.ocr import OcrJob
    from app.services.ocr.jobs import process_job

    for job in db.scalars(select(OcrJob).where(OcrJob.status == "pending")).all():
        process_job(db, job)


def _wait_job(client, h, job_id, db, timeout=120):
    for _ in range(timeout * 2):
        _pump(db)
        j = client.get(f"/api/v1/ocr/jobs/{job_id}", headers=h).json()
        if j["status"] in ("completed", "partial", "failed"):
            return j
        time.sleep(0.3)
    raise TimeoutError("OCR 작업 시간 초과")


# ── 환경 테스트 ──

def test_ocr_availability_report():
    """엔진 탐지 — 설치 여부와 무관하게 명확한 bool+코드 반환(백엔드 중단 없음)."""
    ok, code = ocr_available()
    assert isinstance(ok, bool)
    if not ok:
        assert code in ("OCR_DISABLED", "OCR_ENGINE_NOT_INSTALLED", "OCR_LANG_MISSING")


def test_ocr_config_from_env():
    from app.core.config import get_settings
    s = get_settings()
    assert s.ocr_page_timeout_seconds > 0 and s.ocr_max_pages > 0
    assert s.tesseract_cmd  # 하드코딩 경로가 아닌 환경변수 기반


# ── 실제 엔진 통합 테스트 ──

@needs_engine
def test_korean_receipt_ocr_e2e(client, db_session):
    h = _setup(client)
    fid = _upload(client, h, FX / "receipt_kr.png").json()["id"]
    r = client.post(f"/api/v1/ocr/files/{fid}", headers=h)
    assert r.status_code == 202, r.text
    job = _wait_job(client, h, r.json()["id"], db_session)
    assert job["status"] == "completed", job.get("error_detail")
    assert job["engine"] == "tesseract"
    assert "6,500" in (job["full_text"] or "").replace(" ", "")
    assert job["confidence"] and job["confidence"] > 60
    assert job["pages"][0]["method"] == "ocr"
    assert job["pages"][0]["char_count"] > 50


@needs_engine
def test_text_pdf_direct_extract(client, db_session):
    h = _setup(client, "pdf@example.com")
    fid = _upload(client, h, FX / "text_doc.pdf").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "completed"
    assert job["pages"][0]["method"] == "pdf_text"  # 직접 추출 — OCR 생략
    assert job["pages"][0]["confidence"] is None  # 직접 추출에 신뢰도 임의 부여 금지
    assert "PO-2026-001" in job["full_text"]


@needs_engine
def test_scan_pdf_ocr(client, db_session):
    h = _setup(client, "scan@example.com")
    fid = _upload(client, h, FX / "scan_doc.pdf").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "completed"
    assert job["pages"][0]["method"] == "ocr"
    assert "50,000" in (job["full_text"] or "").replace(" ", "")


@needs_engine
def test_mixed_pdf_per_page_method(client, db_session):
    h = _setup(client, "mix@example.com")
    fid = _upload(client, h, FX / "mixed_doc.pdf").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "completed"
    methods = [p["method"] for p in job["pages"]]
    assert methods[0] == "pdf_text" and methods[1] == "ocr"  # 페이지별 방식 기록
    assert job["engine"] == "mixed"


@needs_engine
def test_encrypted_pdf_rejected(client, db_session):
    h = _setup(client, "enc@example.com")
    fid = _upload(client, h, FX / "encrypted.pdf").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "failed"
    assert job["error_code"] in ("PDF_ENCRYPTED", "PDF_UNREADABLE")


@needs_engine
def test_page_limit_rejected(client, db_session):
    h = _setup(client, "limit@example.com")
    fid = _upload(client, h, FX / "over_limit.pdf").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "failed"
    assert job["error_code"] == "OCR_PAGE_LIMIT"  # 조용한 부분 처리 아님 — 명확한 실패


@needs_engine
def test_blank_image_no_text_warning(client, db_session):
    h = _setup(client, "blank@example.com")
    fid = _upload(client, h, FX / "blank.png").json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["pages"][0]["warning"] == "no_text"


@needs_engine
@pytest.mark.parametrize(("filename", "expected_rotation"), [
    ("rotated90_cw.png", 270),
    ("rotated180.png", 180),
    ("rotated270.png", 90),
])
def test_rotated_documents_are_corrected(client, db_session, filename, expected_rotation):
    """90·180·270도 회전 문서 — OSD 보정 후 핵심 필드가 복구되어야 한다."""
    h = _setup(client, f"rot-{expected_rotation}@example.com")
    fid = _upload(client, h, FX / filename).json()["id"]
    job = _wait_job(client, h, client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()["id"], db_session)
    assert job["status"] == "completed", job.get("error_detail")
    page = job["pages"][0]
    assert page["rotation_applied"] == expected_rotation
    assert page["rotation_method"] == "osd"
    assert page["confidence"] and page["confidence"] > 80
    assert page["original_confidence"] is not None and page["original_confidence"] < 60
    compact = (job["full_text"] or "").replace(" ", "")
    assert "123-45-67890" in compact
    assert "6,500" in compact


@needs_engine
def test_existing_rotated90_osd_improves_confidence():
    """기존 rotated90 fixture 회귀 — 보정 전후 신뢰도 비교 메타데이터 확인."""
    from PIL import Image
    from app.services.ocr.extract import ocr_image

    result = ocr_image(Image.open(FX / "rotated90.png"), 1)
    assert result.rotation_applied == 90
    assert result.rotation_method == "osd"
    assert result.original_confidence is not None and result.original_confidence < 60
    assert result.confidence is not None and result.confidence > result.original_confidence + 20
    assert "123-45-67890" in result.text.replace(" ", "")


# ── 작업 관리 ──

@needs_engine
def test_duplicate_request_reuses_completed(client, db_session):
    h = _setup(client, "dup@example.com")
    fid = _upload(client, h, FX / "receipt_en.png").json()["id"]
    j1 = client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()
    _wait_job(client, h, j1["id"], db_session)
    r2 = client.post(f"/api/v1/ocr/files/{fid}", headers=h)
    assert r2.json()["reused"] is True
    assert r2.json()["id"] == j1["id"]  # 중복 재처리 없이 기존 결과 재사용


@needs_engine
def test_settings_change_reprocesses(client, db_session):
    h = _setup(client, "set@example.com")
    fid = _upload(client, h, FX / "receipt_en.png").json()["id"]
    j1 = client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()
    _wait_job(client, h, j1["id"], db_session)
    r2 = client.post(f"/api/v1/ocr/files/{fid}?languages=eng", headers=h)
    assert r2.json().get("reused") is not True  # 설정 변경 — 새 작업
    assert r2.json()["id"] != j1["id"]


def test_ocr_nonexistent_file(client, db_session):
    h = _setup(client, "nf@example.com")
    r = client.post("/api/v1/ocr/files/99999", headers=h)
    assert r.status_code == 404


@needs_engine
def test_cross_workspace_ocr_blocked(client, db_session):
    h1 = _setup(client, "own@example.com")
    h2 = _setup(client, "other@example.com")
    fid = _upload(client, h1, FX / "receipt_en.png").json()["id"]
    assert client.post(f"/api/v1/ocr/files/{fid}", headers=h2).status_code == 404
    j = client.post(f"/api/v1/ocr/files/{fid}", headers=h1).json()
    job = _wait_job(client, h1, j["id"], db_session)
    assert client.get(f"/api/v1/ocr/jobs/{job['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/v1/ocr/jobs/{job['id']}/pages", headers=h2).status_code == 404


def test_unauthenticated_ocr_blocked(client, db_session):
    assert client.post("/api/v1/ocr/files/1").status_code in (401, 403)
    assert client.get("/api/v1/ocr/jobs/1").status_code in (401, 403)


@needs_engine
def test_file_delete_protected_during_ocr(client, db_session):
    h = _setup(client, "prot@example.com")
    fid = _upload(client, h, FX / "receipt_kr.png").json()["id"]
    j = client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()
    _wait_job(client, h, j["id"], db_session)
    # 완료된 OCR 결과가 참조 중 — 원본 파일 삭제 보호
    r = client.delete(f"/api/v1/files/{fid}", headers=h)
    assert r.status_code == 409


@needs_engine
def test_retry_failed_job(client, db_session):
    h = _setup(client, "retry@example.com")
    fid = _upload(client, h, FX / "encrypted.pdf").json()["id"]
    j = client.post(f"/api/v1/ocr/files/{fid}", headers=h).json()
    job = _wait_job(client, h, j["id"], db_session)
    assert job["status"] == "failed"
    r = client.post(f"/api/v1/ocr/jobs/{job['id']}/retry", headers=h)
    assert r.status_code == 202
    assert r.json()["retry_count"] == 1


def test_job_list_and_pages(client, db_session):
    h = _setup(client, "list@example.com")
    r = client.get("/api/v1/ocr/jobs", headers=h)
    assert r.status_code == 200
    assert "total" in r.json()
