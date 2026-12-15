"""S3 호환 객체 저장소 백엔드 — Cloudflare R2 등 영속 저장소용.

- 외부 SDK 없이 httpx + AWS SigV4 서명을 직접 구현(의존성 최소).
- 키는 서버 생성 안전 식별자만 사용(기존 StorageBackend 계약 동일).
- 자격 증명은 환경변수로만 주입 — 코드·로그에 노출하지 않는다.
"""
import hashlib
import hmac
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx


class S3StorageBackend:
    """S3 호환(R2 포함) 저장소 — PUT/GET/HEAD/DELETE 최소 구현."""

    def __init__(self, endpoint: str, bucket: str, access_key: str, secret_key: str,
                 region: str = "auto", timeout: float = 60.0):
        self.endpoint = endpoint.rstrip("/")
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.timeout = timeout

    def _sign(self, method: str, key: str, payload_hash: str, headers: dict) -> dict:
        """AWS SigV4 서명 — path-style /{bucket}/{key} 기준."""
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")
        host = self.endpoint.split("://", 1)[-1]
        uri = f"/{self.bucket}/{key}"
        signed_headers = {
            "host": host,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
        }
        signed_headers.update(headers or {})
        header_keys = sorted(signed_headers)
        canonical_headers = "".join(f"{k}:{signed_headers[k]}" + chr(10) for k in header_keys)
        signed_names = ";".join(header_keys)
        canonical_request = chr(10).join([
            method, uri, "", canonical_headers, signed_names, payload_hash,
        ])
        scope = f"{datestamp}/{self.region}/s3/aws4_request"
        string_to_sign = chr(10).join([
            "AWS4-HMAC-SHA256", amz_date, scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ])

        def _hmac(key_bytes, msg):
            return hmac.new(key_bytes, msg.encode(), hashlib.sha256).digest()

        k_date = _hmac(("AWS4" + self.secret_key).encode(), datestamp)
        k_region = _hmac(k_date, self.region)
        k_service = _hmac(k_region, "s3")
        k_signing = _hmac(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode(), hashlib.sha256).hexdigest()
        out = dict(signed_headers)
        out["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, "
            f"SignedHeaders={signed_names}, Signature={signature}"
        )
        out.pop("host", None)
        return out

    def _url(self, key: str) -> str:
        return f"{self.endpoint}/{self.bucket}/{key}"

    def save(self, key: str, chunks: Iterator[bytes]) -> int:
        body = b"".join(chunks)
        payload_hash = hashlib.sha256(body).hexdigest()
        headers = self._sign("PUT", key, payload_hash, {"content-type": "application/octet-stream"})
        r = httpx.put(self._url(key), content=body, headers=headers, timeout=self.timeout)
        if r.status_code not in (200, 201):
            raise OSError(f"저장소 업로드 실패({r.status_code})")
        return len(body)

    def open_read(self, key: str) -> bytes:
        payload_hash = hashlib.sha256(b"").hexdigest()
        headers = self._sign("GET", key, payload_hash, {})
        r = httpx.get(self._url(key), headers=headers, timeout=self.timeout)
        if r.status_code == 404:
            raise FileNotFoundError(key)
        if r.status_code != 200:
            raise OSError(f"저장소 읽기 실패({r.status_code})")
        return r.content

    def exists(self, key: str) -> bool:
        try:
            self.size(key)
            return True
        except FileNotFoundError:
            return False

    def delete(self, key: str) -> None:
        payload_hash = hashlib.sha256(b"").hexdigest()
        headers = self._sign("DELETE", key, payload_hash, {})
        httpx.delete(self._url(key), headers=headers, timeout=self.timeout)

    def size(self, key: str) -> int:
        payload_hash = hashlib.sha256(b"").hexdigest()
        headers = self._sign("HEAD", key, payload_hash, {})
        r = httpx.head(self._url(key), headers=headers, timeout=self.timeout)
        if r.status_code == 404:
            raise FileNotFoundError(key)
        if r.status_code != 200:
            raise OSError(f"저장소 조회 실패({r.status_code})")
        return int(r.headers.get("content-length", "0"))


def get_storage_backend():
    """설정 기반 저장소 선택 — 기본 local, s3 설정 시 S3 호환."""
    from app.core.config import get_settings
    settings = get_settings()
    if getattr(settings, "storage_backend", "local") == "s3":
        return S3StorageBackend(
            endpoint=settings.s3_endpoint, bucket=settings.s3_bucket,
            access_key=settings.s3_access_key, secret_key=settings.s3_secret_key,
            region=getattr(settings, "s3_region", "auto") or "auto",
        )
    from app.services.storage.local import LocalStorageBackend
    return LocalStorageBackend(settings.storage_local_path)
