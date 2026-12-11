"""문서 텍스트 추출 서비스 — 형식별 처리 방식 자동 선택.

- 텍스트 PDF: 내장 텍스트 직접 추출(pypdfium2, Apache-2.0/BSD 계열 — AGPL PyMuPDF 회피)
- 스캔 PDF: 페이지 렌더링(300dpi) → 전처리 → Tesseract OCR
- 혼합 PDF: 페이지별 판별(텍스트 충분하면 직접 추출, 아니면 OCR) — 방식 기록
- JPEG/PNG: EXIF 보정 → 전처리 → OCR

전처리는 모든 이미지에 강제 적용하지 않고 최소(그레이스케일·EXIF)만 기본 적용 —
작은 글자·쉼표·소수점 손실 방지. 원본 파일은 절대 덮어쓰지 않음.
"""
import io
import time

from PIL import Image, ImageOps

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.ocr.engine import PageResult, run_tesseract_ocr, run_tesseract_osd, tesseract_version

# 페이지 텍스트 판별 임계값 — 이보다 적으면 스캔으로 간주하되 이미지 포함 여부도 확인
MIN_TEXT_CHARS = 30


def preprocess(image: Image.Image) -> Image.Image:
    """최소 전처리 — EXIF 방향 보정 + grayscale. 이진화·노이즈 제거는 글자 손상 위험으로 미적용."""
    img = ImageOps.exif_transpose(image)  # EXIF 방향 보정
    if img.mode not in ("L", "RGB"):
        img = img.convert("RGB")
    return img.convert("L")


def _check_pixels(img: Image.Image) -> None:
    settings = get_settings()
    if img.width * img.height > settings.ocr_max_image_pixels:
        raise AppError(detail="이미지 픽셀 수가 처리 제한을 초과했습니다", code="OCR_IMAGE_TOO_LARGE", status_code=422)


def _rotate_clockwise(img: Image.Image, degrees: int) -> Image.Image:
    """시계 방향 회전 — 원본 객체는 변경하지 않고 새 이미지를 반환."""
    if degrees == 90:
        return img.transpose(Image.Transpose.ROTATE_270)
    if degrees == 180:
        return img.transpose(Image.Transpose.ROTATE_180)
    if degrees == 270:
        return img.transpose(Image.Transpose.ROTATE_90)
    return img.copy()


def _remaining_timeout(deadline: float) -> int:
    remaining = int(deadline - time.monotonic())
    if remaining <= 0:
        raise AppError(detail="페이지 OCR 처리 시간이 초과되었습니다", code="OCR_TIMEOUT", status_code=422)
    return max(1, remaining)


def _rotation_score(text: str, confidence: float | None) -> float:
    """회전 후보 비교 점수 — 신뢰도 중심, 문자 수는 보조. 실제 정답률로 해석 금지."""
    if not text.strip():
        return 0.0
    return (confidence or 0.0) + min(len(text.strip()), 200) * 0.02


def _is_clear_rotation(candidate: dict, base: dict) -> bool:
    if candidate["confidence"] is None or candidate["confidence"] < 55:
        return False
    if not candidate["text"].strip():
        return False
    return candidate["score"] >= base["score"] + 8


def ocr_image(image: Image.Image, page_no: int) -> PageResult:
    """이미지 OCR — EXIF 보정 후 필요 시 OSD/제한 후보 비교로 90·180·270도 회전 보정.

    원본 파일은 변경하지 않는다. 회전 판단이 불확실하면 임의 보정하지 않고
    rotation_uncertain 경고를 남겨 검토 필요 상태로 처리한다.
    """
    settings = get_settings()
    start = time.monotonic()
    deadline = start + settings.ocr_page_timeout_seconds
    img = preprocess(image)
    _check_pixels(img)

    base_text, base_conf = run_tesseract_ocr(img, settings.ocr_languages, _remaining_timeout(deadline))
    base = {
        "rotation": 0, "text": base_text, "confidence": base_conf,
        "score": _rotation_score(base_text, base_conf), "method": None,
    }
    best = dict(base)
    candidates: list[dict] = []
    osd_info = None
    rotation_attempted = False
    rotation_uncertain = False
    saw_rotated_text = False

    needs_rotation_check = not base_text.strip() or base_conf is None or base_conf < 60
    if needs_rotation_check:
        osd_timeout = min(10, _remaining_timeout(deadline))
        osd_info = run_tesseract_osd(img, osd_timeout)
        ordered: list[tuple[int, str]] = []
        if osd_info and osd_info.get("rotate") in (90, 180, 270):
            ordered.append((int(osd_info["rotate"]), "osd"))
        elif osd_info and osd_info.get("rotate") == 0:
            ordered = []  # OSD가 정방향으로 판단 — 저품질 문서를 억지로 돌리지 않음
        if not osd_info:
            ordered.extend((deg, "fallback_compare") for deg in (90, 180, 270))

        for degrees, method in ordered:
            if time.monotonic() >= deadline:
                rotation_uncertain = True
                break
            rotated = _rotate_clockwise(img, degrees)
            try:
                text, conf = run_tesseract_ocr(rotated, settings.ocr_languages, _remaining_timeout(deadline))
            except AppError as exc:
                if exc.code == "OCR_TIMEOUT":
                    rotation_uncertain = True
                    break
                raise
            rotation_attempted = True
            if text.strip():
                saw_rotated_text = True
            candidate = {
                "rotation": degrees, "text": text, "confidence": conf,
                "score": _rotation_score(text, conf), "method": method,
            }
            candidates.append({"angle": degrees, "confidence": conf, "char_count": len(text.strip()),
                               "method": method})
            if candidate["score"] > best["score"]:
                best = candidate
            # OSD 후보가 명확히 개선되면 추가 후보 실행을 생략해 처리 시간 증가를 제한
            if method == "osd" and _is_clear_rotation(candidate, base):
                break

        if best["rotation"] and _is_clear_rotation(best, base):
            pass  # 명확한 개선 — 보정 결과 채택
        else:
            # 회전 후보에서 텍스트가 나왔지만 채택 기준에는 미치지 못한 경우만 불확실로 남긴다.
            # 모든 후보가 무텍스트인 빈 문서는 회전 불확실이 아니라 no_text로 유지한다.
            if saw_rotated_text or (osd_info is None and rotation_attempted and base_text.strip()):
                rotation_uncertain = rotation_uncertain or True
            best = dict(base)

    elapsed = int((time.monotonic() - start) * 1000)
    warning = None
    if not best["text"].strip():
        warning = "no_text"
    elif best["confidence"] is not None and best["confidence"] < 60:
        warning = "low_confidence"
    if rotation_uncertain and needs_rotation_check:
        warning = f"{warning};rotation_uncertain" if warning else "rotation_uncertain"

    return PageResult(
        page=page_no, method="ocr", text=best["text"], char_count=len(best["text"].strip()),
        confidence=best["confidence"], warning=warning, elapsed_ms=elapsed,
        rotation_applied=best["rotation"] if best["rotation"] != base["rotation"] else 0,
        rotation_method=best["method"] if best["rotation"] else None,
        rotation_confidence=osd_info.get("confidence") if osd_info else None,
        original_confidence=base_conf if needs_rotation_check else None,
        rotation_candidates=candidates,
    )


def extract_pdf(data: bytes) -> list[PageResult]:
    """PDF — 페이지별 텍스트/OCR 자동 선택."""
    import pypdfium2 as pdfium

    settings = get_settings()
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypt" in msg:
            raise AppError(detail="암호화된 PDF는 처리할 수 없습니다", code="PDF_ENCRYPTED", status_code=422) from exc
        raise AppError(detail="PDF를 열 수 없습니다", code="PDF_UNREADABLE", status_code=422) from exc

    total = len(pdf)
    if total < 1:
        raise AppError(detail="페이지가 없는 PDF입니다", code="PDF_EMPTY", status_code=422)
    if total > settings.ocr_max_pages:
        raise AppError(
            detail=f"PDF 페이지 수({total})가 처리 제한({settings.ocr_max_pages})을 초과했습니다",
            code="OCR_PAGE_LIMIT", status_code=422)

    results: list[PageResult] = []
    scale = settings.ocr_render_dpi / 72
    try:
        for i in range(total):
            start = time.monotonic()
            page = pdf[i]
            # 내장 텍스트 시도
            embedded = ""
            try:
                tp = page.get_textpage()
                embedded = tp.get_text_range().strip()
            except Exception:
                embedded = ""
            elapsed = int((time.monotonic() - start) * 1000)
            if len(embedded) >= MIN_TEXT_CHARS:
                results.append(PageResult(page=i + 1, method="pdf_text", text=embedded,
                                          char_count=len(embedded), confidence=None, elapsed_ms=elapsed))
                continue
            # 텍스트 부족 — 스캔/혼합 페이지로 OCR. 내용이 이미지에 있을 수 있으므로 무조건 OCR 적용
            try:
                bitmap = page.render(scale=scale)
                img = bitmap.to_pil()
            except Exception:
                results.append(PageResult(page=i + 1, method="ocr", text="", char_count=0,
                                          confidence=None, error="render_failed"))
                continue
            try:
                res = ocr_image(img, i + 1)
                if embedded:  # 일부 텍스트+이��지 혼합 — 직접 텍스트를 결과에 병기
                    res.text = embedded + "\n" + res.text if res.text else embedded
                    res.warning = (res.warning or "") + (";mixed" if res.warning else "mixed")
                results.append(res)
            except AppError as exc:
                results.append(PageResult(page=i + 1, method="ocr", text="", char_count=0,
                                          confidence=None, error=exc.code))
    finally:
        pdf.close()
    return results


def extract_image(data: bytes) -> list[PageResult]:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise AppError(detail="이미지를 열 수 없습니다", code="CORRUPT_IMAGE", status_code=422) from exc
    return [ocr_image(img, 1)]


def extract_document(data: bytes, extension: str) -> tuple[list[PageResult], str, str]:
    """파일 바이트 → 페이지 결과, 엔진명, 엔진 버전."""
    if extension == "pdf":
        pages = extract_pdf(data)
    else:
        pages = extract_image(data)
    methods = {p.method for p in pages}
    engine = "pdf_text" if methods == {"pdf_text"} else "tesseract"
    version = "" if engine == "pdf_text" else tesseract_version()
    if "ocr" in methods and "pdf_text" in methods:
        engine = "mixed"
        version = tesseract_version()
    return pages, engine, version
