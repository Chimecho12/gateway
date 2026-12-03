"""gateway-egress: 외부로 나가는 유일한 송신부(경계 VM, CDS의 외부 노출 구성요소).

core 가 넘긴 봉투만 다룬다. 등록부·기준집·서명 키에는 접근하지 못한다.
경로(FR-ENC-09)
  ohttp       ③ OHTTP + 게이트웨이(기본): 확인서를 캡슐 안 헤더에 넣어 OHTTP 로 봉인해 릴레이로 보낸다
  ohttp-only  ② OHTTP 단독(실험 정책): 확인서 없이 봉인해 보낸다(core 가 실험 정책을 확인한 뒤에만 온다)
  plain       ① 평문 중계(비교용): 봉투를 그대로 릴레이로 보낸다
보내기 직전에 TransportGuard(backend/gateway/egress/guard)를 부르고, 코드가 나오면 보내지 않는다.
단계 이벤트(egress_sent, egress_failed)를 pathmon 으로 보낸다(없으면 버린다).
"""
from __future__ import annotations

import base64
import json
import time

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from backend.common.binding import bytes_bucket
from backend.common.canonical import canonical_json, sha256_hex
from backend.common.policy import load_bundle
from backend.common.telemetry import TelemetryEmitter
from backend.gateway.egress.guard import PassThroughGuard, TransportGuard
from backend.ohttp import bhttp
from backend.ohttp.capsule import MEDIA_REQUEST, OhttpError, seal_request
from lab import config
from lab.store import load_ring, read_json

app = FastAPI(title="gateway-egress")
_parts: dict = {}
guard: TransportGuard = PassThroughGuard()
telemetry = TelemetryEmitter(config.PATHMON_URL, "egress")
RELAY_ID = "relay-lab-1"


def parts() -> dict:
    if not _parts:
        raw = base64.b64decode(read_json(config.STATE_DIR / "ohttp_key_config.json")["key_config"])
        _parts["key_config"] = raw
        _parts["key_config_sha256"] = sha256_hex(raw)
        bundle = load_bundle(read_json(config.STATE_DIR / "policy" / "policy_bundle.json"), load_ring(config.STATE_DIR / "rings" / "policy.json"))
        _parts["policy"] = bundle
    return _parts


class Envelope(BaseModel):
    certificate: dict | None = None
    salt: str | None = None
    body: dict
    transport: str = "ohttp"
    dest_id: str | None = None


def _result(status: int, payload: dict | None, code: str | None, resp_kind: str) -> dict:
    return {"status": status, "payload": payload, "transport_code": code, "relay_id": RELAY_ID, "resp_kind": resp_kind}


def _emit(env: Envelope, result: dict, started: float) -> None:
    p = parts()
    ok = result["transport_code"] is None and result["status"] == 200
    telemetry.emit(
        "egress_sent" if ok else "egress_failed",
        "pass" if ok else "block",
        request_ref=None,
        transport=env.transport,
        relay_id=RELAY_ID,
        dest_id=env.dest_id,
        key_id=config.OHTTP_KEY_ID if env.transport != "plain" else None,
        key_config_sha256=p["key_config_sha256"] if env.transport != "plain" else None,
        req_bytes_bucket=bytes_bucket(len(canonical_json(env.body))),
        resp_kind=result["resp_kind"],
        latency_ms=(time.perf_counter() - started) * 1000,
        codes=[result["transport_code"]] if result["transport_code"] else [],
        policy_version=p["policy"].policy_version,
    )


@app.get("/healthz")
async def healthz():
    p = parts()
    return {"ok": True, "key_config_bytes": len(p["key_config"]), "policy_version": p["policy"].policy_version, "telemetry": telemetry.stats()}


@app.post("/send")
async def send(env: Envelope):
    started = time.perf_counter()
    result = await _send(env)
    _emit(env, result, started)
    return result


async def _send(env: Envelope) -> dict:
    p = parts()
    if env.transport not in ("plain", "ohttp-only", "ohttp") or (env.transport != "ohttp-only" and (env.certificate is None or env.salt is None)):
        return _result(0, None, "T-REQ", "error")
    try:
        code = guard.check({"dest_id": env.dest_id, "transport": env.transport, "relay_id": RELAY_ID, "key_id": config.OHTTP_KEY_ID, "headers": []}, p["key_config_sha256"], p["policy"].transport)
    except Exception:
        return _result(0, None, "B-ERR", "error")
    if code is not None:
        return _result(0, None, code, "none")
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
            if env.transport == "plain":
                r = await client.post(f"{config.RELAY_URL}/plain", json={"certificate": env.certificate, "salt": env.salt, "body": env.body})
                if r.status_code >= 500:
                    return _result(0, None, "T-NET", "error")
                return _result(r.status_code, r.json(), None, "json")

            headers = [("content-type", "application/json")]
            if env.certificate is not None:
                headers += [("n2sf-certificate", base64.b64encode(canonical_json(env.certificate)).decode("ascii")), ("n2sf-salt", env.salt or "")]
            inner = bhttp.Request("POST", "https", "node.n2sf.lab", "/v1/chat/completions", headers, canonical_json(env.body))
            capsule, ctx = seal_request(p["key_config"], bhttp.encode_request(inner))
            r = await client.post(f"{config.RELAY_URL}/relay", content=capsule, headers={"content-type": MEDIA_REQUEST})
            if r.status_code == 400:
                return _result(0, None, "T-REQ", "error")
            if r.status_code != 200:
                return _result(0, None, "T-NET", "error")
            try:
                resp = bhttp.decode_response(ctx.open_response(r.content))
            except (OhttpError, bhttp.BhttpError):
                return _result(0, None, "T-RES", "error")
            return _result(resp.status, json.loads(resp.content.decode("utf-8")), None, "ohttp")
    except (httpx.HTTPError, ValueError):
        return _result(0, None, "T-NET", "error")
