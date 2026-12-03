"""gateway-egress: 외부로 나가는 유일한 송신부(CDS의 외부 노출 구성요소).

core가 넘긴 봉투만 다룬다. 등록부·기준집·서명 키에는 접근하지 못한다.
ohttp 방식에서는 봉투를 OHTTP 캡슐로 봉인해 릴레이로 보내고, plain 방식(비교용)에서는 그대로 보낸다.
"""
from __future__ import annotations

import base64
import json

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from backend.common.canonical import canonical_json
from backend.ohttp import bhttp
from backend.ohttp.capsule import MEDIA_REQUEST, OhttpError, seal_request
from lab import config
from lab.store import read_json

app = FastAPI(title="gateway-egress")
_key_config: bytes | None = None


def key_config() -> bytes:
    global _key_config
    if _key_config is None:
        _key_config = base64.b64decode(read_json(config.STATE_DIR / "ohttp_key_config.json")["key_config"])
    return _key_config


class Envelope(BaseModel):
    certificate: dict
    salt: str
    body: dict
    transport: str = "ohttp"


def _fail(code: str) -> dict:
    return {"status": 0, "payload": None, "transport_code": code}


@app.get("/healthz")
async def healthz():
    return {"ok": True, "key_config_bytes": len(key_config())}


@app.post("/send")
async def send(env: Envelope):
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
            if env.transport == "plain":
                r = await client.post(f"{config.RELAY_URL}/plain", json={"certificate": env.certificate, "salt": env.salt, "body": env.body})
                if r.status_code >= 500:
                    return _fail("T-NET")
                return {"status": r.status_code, "payload": r.json(), "transport_code": None}

            inner = bhttp.Request(
                "POST", "https", "node.n2sf.lab", "/v1/chat/completions",
                [("content-type", "application/json"), ("n2sf-certificate", base64.b64encode(canonical_json(env.certificate)).decode("ascii")), ("n2sf-salt", env.salt)],
                canonical_json(env.body),
            )
            capsule, ctx = seal_request(key_config(), bhttp.encode_request(inner))
            r = await client.post(f"{config.RELAY_URL}/relay", content=capsule, headers={"content-type": MEDIA_REQUEST})
            if r.status_code == 400:
                return _fail("T-REQ")
            if r.status_code != 200:
                return _fail("T-NET")
            try:
                resp = bhttp.decode_response(ctx.open_response(r.content))
            except (OhttpError, bhttp.BhttpError):
                return _fail("T-RES")
            return {"status": resp.status, "payload": json.loads(resp.content.decode("utf-8")), "transport_code": None}
    except (httpx.HTTPError, ValueError):
        return _fail("T-NET")
