"""OCR 엔진 추상화 — Tesseract 구현 + PDF 텍스트 직접 추출.

엔진 교체(PaddleOCR 등) 시 동일 인터페이스 구현으로 확장. 이번 작업에서는 추가 엔진 미구현.
"""
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.core.exceptions import AppError


@dataclass
class PageResult:
    page: int
    method: str  # ocr | pdf_text
    text: str
    char_count: int
    confidence: float | None  # 직접 추출 텍스트는 신뢰도 산출 불가 — null(100% 임의 부여 금지)
    warning: str | None = None
    error: str | None = None
    elapsed_ms: int = 0
    rotation_applied: int = 0  # 시계 방향 보정 각도(0/90/180/270)
    rotation_method: str | None = None  # osd | fallback_compare | None
    rotation_confidence: float | None = None  # OSD 방향 추정 신뢰도
    original_confidence: float | None = None  # 회전 보정 전 OCR 신뢰도
    rotation_candidates: list = field(default_factory=list)  # 제한된 후보 비교 결과(각도·신뢰도·문자수)


@dataclass
class OcrOutput:
    pages: list[PageResult] = field(default_factory=list)
    engine: str = ""
    engine_version: str = ""


def ocr_available() -> tuple[bool, str | None]:
    """Tesseract 사용 가능 여부 — 미설치 PC에서도 백엔드 전체가 중단되지 않고 명확한 오류 반환."""
    import shutil
    import subprocess

    settings = get_settings()
    if not settings.ocr_enabled:
        return False, "OCR_DISABLED"
    cmd = settings.tesseract_cmd
    if shutil.which(cmd) is None and not __import__("pathlib").Path(cmd).is_file():
        return False, "OCR_ENGINE_NOT_INSTALLED"
    try:
        subprocess.run([cmd, "--version"], capture_output=True, timeout=10)  # shell 미사용
    except (OSError, subprocess.TimeoutExpired):
        return False, "OCR_ENGINE_NOT_INSTALLED"
    # 언어팩 확인
    from pathlib import Path
    tessdata = Path(settings.tessdata_dir)
    for lang in settings.ocr_languages.split("+"):
        if not (tessdata / f"{lang}.traineddata").is_file():
            return False, "OCR_LANG_MISSING"
    return True, None


def tesseract_version() -> str:
    import subprocess
    settings = get_settings()
    out = subprocess.run([settings.tesseract_cmd, "--version"], capture_output=True, timeout=10)
    return out.stdout.decode(errors="replace").splitlines()[0].replace("tesseract ", "").strip() or "unknown"


def run_tesseract_osd(image, timeout: int) -> dict | None:
    """Tesseract OSD로 문서 방향 추정.

    반환 Rotate 값은 '시계 방향으로 몇 도 회전해야 바로 세워지는가'를 의미한다.
    OSD는 보조 신호이므로 실패해도 OCR 전체를 실패시키지 않고 None을 반환한다.
    """
    import os
    import re
    import subprocess
    import tempfile

    settings = get_settings()
    env = dict(os.environ)
    env["TESSDATA_PREFIX"] = str(__import__("pathlib").Path(settings.tessdata_dir).resolve())
    try:
        with tempfile.TemporaryDirectory(prefix="osd_") as td:
            png_path = f"{td}/input.png"
            image.save(png_path, format="PNG")
            proc = subprocess.run(
                [settings.tesseract_cmd, png_path, "stdout", "--psm", "0", "-l", "osd"],
                capture_output=True, timeout=max(1, timeout), env=env,
            )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    out = proc.stdout.decode(errors="replace")
    rotate = re.search(r"^Rotate:\s*(\d+)", out, re.M)
    orientation = re.search(r"^Orientation in degrees:\s*(\d+)", out, re.M)
    confidence = re.search(r"^Orientation confidence:\s*([\d.]+)", out, re.M)
    script = re.search(r"^Script:\s*(.+)$", out, re.M)
    if rotate is None:
        return None
    deg = int(rotate.group(1))
    if deg not in (0, 90, 180, 270):
        return None
    return {
        "rotate": deg,
        "orientation": int(orientation.group(1)) if orientation else None,
        "confidence": float(confidence.group(1)) if confidence else None,
        "script": script.group(1).strip() if script else None,
    }


def run_tesseract_ocr(image, lang: str, timeout: int) -> tuple[str, float | None]:
    """PIL 이미지 → (텍스트, 평균 신뢰도).

    - shell=True 미사용, 인수는 서버 관리 값만
    - 신뢰도: TSV의 conf>0 단어 평균(단어 없으면 null)
    - OCR 신뢰도는 실제 정답률이 아닌 엔진 자체 추정치 — 문서화 대상
    """
    import io
    import os
    import subprocess
    import tempfile

    settings = get_settings()
    env = dict(os.environ)
    env["TESSDATA_PREFIX"] = str(__import__("pathlib").Path(settings.tessdata_dir).resolve())

    with tempfile.TemporaryDirectory(prefix="ocr_") as td:  # 임시 파일 자동 정리
        png_path = f"{td}/input.png"
        image.save(png_path, format="PNG")
        # TSV 출력으로 단어별 신뢰도 확보
        try:
            proc = subprocess.run(
                [settings.tesseract_cmd, png_path, "stdout", "-l", lang, "--psm", "6", "tsv"],
                capture_output=True, timeout=timeout, env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise AppError(detail="페이지 OCR 처리 시간이 초과되었습니다", code="OCR_TIMEOUT", status_code=422) from exc
        if proc.returncode != 0:
            err = proc.stderr.decode(errors="replace")[:300]
            raise AppError(detail="OCR 엔진 실행에 실패했습니다", code="OCR_ENGINE_ERROR", status_code=500)

        text_parts: list[str] = []
        confs: list[float] = []
        lines: dict[tuple, list] = {}
        rows = proc.stdout.decode(errors="replace").splitlines()
        for row in rows[1:]:
            cols = row.split("\t")
            if len(cols) < 12:
                continue
            try:
                conf = float(cols[10])
            except ValueError:
                continue
            word = cols[11]
            key = (cols[2], cols[3], cols[4])  # block/par/line
            lines.setdefault(key, []).append((int(cols[6]), word, conf))  # left 순 정렬용
        for key in sorted(lines):
            words = sorted(lines[key], key=lambda w: w[0])
            line_text = " ".join(w[1] for w in words if w[1].strip())
            if line_text:
                text_parts.append(line_text)
            confs.extend(w[2] for w in words if w[2] >= 0 and w[1].strip())
        avg = round(sum(confs) / len(confs), 1) if confs else None
        return "\n".join(text_parts), avg
