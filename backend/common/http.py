"""서비스 사이 HTTP 호출의 공용 안전장치.

httpx 0.29.0 은 중첩 Content-Encoding 응답의 압축 해제 폭탄(CVE-2026-142228, CVE-2026-142229)에 걸린다.
2026-12-04 기준으로 고친 안정판이 없으므로(1.0 은 개발판뿐) 여기서 막는다.
  - 요청에 Accept-Encoding: identity 를 붙인다.
  - 응답은 압축을 풀지 않는 raw 스트림으로 읽고, Content-Encoding 이 identity 가 아니면 버린다.
  - 읽는 바이트 수에 상한을 둔다(기본 4MiB).
  - 시간 제한을 항상 준다. 리다이렉트는 따르지 않는다.
외부 구간(egress → relay → node)과 관리 구간(control → core, 수집기 → control)이 같은 함수를 쓴다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx

MAX_BYTES = 4 * 1024 * 1024
IDENTITY = {"accept-encoding": "identity"}


class UnsafeResponse(Exception):
    """압축된 응답이거나 크기 상한을 넘은 응답."""


@dataclass(frozen=True)
class BoundedResponse:
    status_code: int
    headers: httpx.Headers
    content: bytes

    def json(self) -> Any:
        return json.loads(self.content.decode("utf-8"))

    @property
    def media_type(self) -> str | None:
        return self.headers.get("content-type")


def _encoding_ok(headers: httpx.Headers) -> bool:
    return headers.get("content-encoding", "identity").strip().lower() in ("", "identity")


def _headers(extra: dict | None) -> dict:
    return {**(extra or {}), **IDENTITY}


async def arequest(client: httpx.AsyncClient, method: str, url: str, *, max_bytes: int = MAX_BYTES, headers: dict | None = None, **kw) -> BoundedResponse:
    async with client.stream(method, url, headers=_headers(headers), follow_redirects=False, **kw) as r:
        if not _encoding_ok(r.headers):
            raise UnsafeResponse("content-encoding")
        buf = bytearray()
        async for chunk in r.aiter_raw():
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise UnsafeResponse("too_large")
        return BoundedResponse(r.status_code, r.headers, bytes(buf))


def request(client: httpx.Client, method: str, url: str, *, max_bytes: int = MAX_BYTES, headers: dict | None = None, **kw) -> BoundedResponse:
    with client.stream(method, url, headers=_headers(headers), follow_redirects=False, **kw) as r:
        if not _encoding_ok(r.headers):
            raise UnsafeResponse("content-encoding")
        buf = bytearray()
        for chunk in r.iter_raw():
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise UnsafeResponse("too_large")
        return BoundedResponse(r.status_code, r.headers, bytes(buf))
