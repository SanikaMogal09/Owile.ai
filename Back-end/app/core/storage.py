"""Supabase Storage S3 access — SigV4 presigning + server-side multipart.

All AWS credentials stay server-side: the client only ever receives
short-lived presigned PUT and GET URLs; initiate/complete/verify are signed
server-side calls with dedicated S3 credentials.

Ponytail: boto3/botocore aren't installed and CLAUDE.md says don't add
deps when stdlib suffices — SigV4 presigning is ~80 lines of hmac/hashlib.

Supabase S3 endpoint: https://<ref>.storage.supabase.co/storage/v1/s3/<bucket>
  access key    = S3_ACCESS_KEY_ID
  secret key    = S3_SECRET_ACCESS_KEY
"""
import hashlib
import hmac
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.core.config import get_settings

SIGNED_HEADERS = "host;x-amz-content-sha256;x-amz-date"


def _signing_settings():
    s = get_settings()
    if not s.s3_access_key_id or not s.s3_secret_access_key:
        raise ValueError("Dedicated S3 credentials are required")
    if s.s3_access_key_id in (s.supabase_service_role_key, s.supabase_secret_key, s.s3_secret_access_key):
        raise ValueError("S3 access key ID must not contain a secret")
    return s


def _project_ref() -> str:
    """Host portion of the Supabase project URL."""
    return get_settings().supabase_url.rstrip("/").split("//", 1)[1]


def _s3_host() -> str:
    """Supabase S3 host: https://<ref>.storage.supabase.co."""
    return f"{_project_ref().split('.')[0]}.storage.supabase.co"


def _base_path() -> str:
    """Path prefix for the S3 API (path-style bucket addressing)."""
    return f"/storage/v1/s3/{get_settings().storage_bucket}"


def s3_endpoint() -> str:
    """Supabase S3 API base: https://<ref>.storage.supabase.co/storage/v1/s3/<bucket>."""
    return f"https://{_s3_host()}{_base_path()}"


def _object_path(storage_key: str) -> str:
    return "/" + "/".join(quote(seg, safe="") for seg in storage_key.split("/"))


def _s3_query(params: dict[str, str]) -> str:
    """S3 presign query encoding; returned verbatim for both signing and the URL."""
    def enc(v: str) -> str:
        return quote(v, safe="-_.~") if v != "" else ""
    return "&".join(f"{quote(k, safe='-_.~')}={enc(v)}" for k, v in sorted(params.items()))


def _derive_signing_key(secret: str, date: str, region: str, service: str = "s3") -> bytes:
    k_date = hmac.new(("AWS4" + secret).encode(), date.encode(), hashlib.sha256).digest()
    k_region = hmac.new(k_date, region.encode(), hashlib.sha256).digest()
    k_service = hmac.new(k_region, service.encode(), hashlib.sha256).digest()
    return hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()


def _scope(date: str, region: str) -> str:
    return f"{date}/{region}/s3/aws4_request"


def _sign(signing_key: bytes, string_to_sign: str) -> str:
    return hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()


def presigned_part_url(
    storage_key: str, part_number: int | None, upload_id: str = "",
    expires: int = 3600,
) -> str:
    """Presigned PUT for one multipart part. part_number=None → plain PUT."""
    return _presign("PUT", storage_key, expires, part_number, upload_id)


def presigned_download_url(storage_key: str, expires: int) -> str:
    return _presign("GET", storage_key, expires)


def _presign(method: str, storage_key: str, expires: int,
             part_number: int | None = None, upload_id: str = "") -> str:
    s = _signing_settings()
    host = _s3_host()
    amz_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date = amz_date[:8]
    scope = _scope(date, s.s3_region)
    creds = f"{s.s3_access_key_id}/{scope}"

    params: dict[str, str] = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": creds,
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(expires),
        "X-Amz-SignedHeaders": "host",
    }
    if part_number is not None:
        params["partNumber"] = str(part_number)
        if upload_id:
            params["uploadId"] = upload_id

    query = _s3_query(params)
    canonical = "\n".join([
        method, _base_path() + _object_path(storage_key), query,
        f"host:{host}\n", "host", "UNSIGNED-PAYLOAD",
    ])
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope,
        hashlib.sha256(canonical.encode()).hexdigest(),
    ])
    signing_key = _derive_signing_key(s.s3_secret_access_key, date, s.s3_region)
    sig = _sign(signing_key, string_to_sign)

    params["X-Amz-Signature"] = sig
    return f"https://{host}{_base_path()}{_object_path(storage_key)}?{_s3_query(params)}"


def _signed_request_url(
    method: str, storage_key: str, query: dict[str, str], payload_hash: str,
) -> tuple[str, dict]:
    """Server-side S3 call: returns (url, headers) signed with dedicated S3 credentials."""
    s = _signing_settings()
    host = _s3_host()
    amz_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date = amz_date[:8]
    scope = _scope(date, s.s3_region)
    creds = f"{s.s3_access_key_id}/{scope}"

    query_str = _s3_query(query)
    canonical = "\n".join([
        method, _base_path() + _object_path(storage_key), query_str,
        f"host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n",
        SIGNED_HEADERS, payload_hash,
    ])
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope,
        hashlib.sha256(canonical.encode()).hexdigest(),
    ])
    signing_key = _derive_signing_key(s.s3_secret_access_key, date, s.s3_region)
    sig = _sign(signing_key, string_to_sign)

    headers = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
        "Authorization": (
            f"AWS4-HMAC-SHA256 Credential={creds}, "
            f"SignedHeaders={SIGNED_HEADERS}, Signature={sig}"
        ),
    }
    base = f"https://{host}{_base_path()}{_object_path(storage_key)}"
    url = f"{base}?{query_str}" if query_str else base
    return url, headers


async def initiate_multipart(storage_key: str) -> str:
    """POST ?uploads → UploadId (server-side)."""
    payload_hash = hashlib.sha256(b"").hexdigest()
    url, headers = _signed_request_url("POST", storage_key, {"uploads": ""}, payload_hash)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=headers)
        resp.raise_for_status()
    root = ET.fromstring(resp.content)
    upload_id = root.findtext("{*}UploadId")
    if not upload_id:
        raise ValueError("Storage returned no upload ID")
    return upload_id


async def complete_multipart(storage_key: str, upload_id: str,
                            parts: list[dict[str, str]]) -> None:
    """POST ?uploadId=... with the part list; S3 merges into the object."""
    root = ET.Element("CompleteMultipartUpload", xmlns="http://s3.amazonaws.com/doc/2006-03-01/")
    for part in sorted(parts, key=lambda p: int(p["part_number"])):
        node = ET.SubElement(root, "Part")
        ET.SubElement(node, "PartNumber").text = str(part["part_number"])
        ET.SubElement(node, "ETag").text = part["etag"]
    xml_body = ET.tostring(root)
    payload_hash = hashlib.sha256(xml_body).hexdigest()
    url, headers = _signed_request_url("POST", storage_key, {"uploadId": upload_id}, payload_hash)
    headers["Content-Type"] = "application/xml"
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, content=xml_body, headers=headers)
        resp.raise_for_status()


async def object_size(storage_key: str) -> int:
    """HEAD → Content-Length (verification step 1)."""
    payload_hash = hashlib.sha256(b"").hexdigest()
    url, headers = _signed_request_url("HEAD", storage_key, {}, payload_hash)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.head(url, headers=headers)
        resp.raise_for_status()
        return int(resp.headers["Content-Length"])
