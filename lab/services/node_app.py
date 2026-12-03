"""node: AI 추론 노드.

역할 ext = 기관 밖 공개 등급 AI(OHTTP 캡슐을 열어 처리), 역할 int = 기관 내부 민감 등급 AI(가정).
어느 쪽이든 추론 전에 확인서를 검증하고(사전 확인), 처리 뒤에는 처리 증거 v1 에 서명해 응답 본문에 넣는다.
기동 때 서빙 모델 파일(가중치 역할)의 SHA-256 을 계산해 증거의 model_hash 로 쓴다(FR-NOD-04).
경로 ②(OHTTP 단독) 실험은 N2SF_NODE_ACCEPT_UNCERTIFIED=1 일 때만 확인서 없는 요청을 처리한다(증거 없음).
"""
from __future__ import annotations

import base64
import json

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from backend.common.grade import Grade
from backend.node.evidence import attach, build_evidence
from backend.node.precheck import NodePrecheck
from backend.node.weights import weights_sha256
from backend.ohttp import bhttp
from backend.ohttp.capsule import MEDIA_RESPONSE, OhttpError, open_request
from lab import config
from lab.services import model
from lab.store import load_ring, load_signing_key, read_json

MODES = {"normal", "no_evidence", "swap_response"}
app = FastAPI(title="node")
state = {"mode": "normal"}
_parts: dict = {}


def parts() -> dict:
    if not _parts:
        role_ext = config.NODE_ROLE == "ext"
        key = load_signing_key(config.STATE_DIR / "evidence_signing.json")
        _parts["key"] = key
        _parts["dest_id"] = config.EXT_DEST if role_ext else config.INT_DEST
        _parts["precheck"] = NodePrecheck(_parts["dest_id"], Grade.O if role_ext else Grade.S, load_ring(config.STATE_DIR / "inst_cert_ring.json"))
        _parts["model_id"] = model.model_id()
        _parts["model_hash"] = weights_sha256(model.WEIGHTS_PATH)
        if role_ext:
            rec = read_json(config.STATE_DIR / "ohttp_private.json")
            _parts["ohttp"] = (rec["key_id"], base64.b64decode(rec["private"]))
    return _parts


def handle(cert: object, salt: object, body: object) -> tuple[int, dict]:
    """사전 확인 → 추론 → 증거 서명."""
    p = parts()
    if cert is None and config.NODE_ACCEPT_UNCERTIFIED and isinstance(body, dict):
        text = model.generate(body["messages"])
        return 200, {"choices": [{"index": 0, "message": {"role": "assistant", "content": text}}], "model": p["model_id"]}
    try:
        result = p["precheck"].check(cert, salt, body)
    except Exception:
        return 403, {"error": {"code": "N-SIG"}}
    if not result.ok:
        return 403, {"error": {"code": result.code}}
    text = model.generate(body["messages"])
    response = {"choices": [{"index": 0, "message": {"role": "assistant", "content": text}}], "model": p["model_id"]}
    evidence = build_evidence(p["key"], cert=cert, salt_hex=salt, body=body, response=response, model_id=p["model_id"], model_hash=p["model_hash"])
    payload = attach(response, evidence)
    if state["mode"] == "no_evidence":
        payload = response
    elif state["mode"] == "swap_response":
        payload["choices"][0]["message"]["content"] = text + " (노드가 서명 뒤에 바꾼 내용)"
    return 200, payload


@app.get("/healthz")
async def healthz():
    p = parts()
    return {"ok": True, "role": config.NODE_ROLE, "dest_id": p["dest_id"], "node_kid": p["key"].key_id, "model_id": p["model_id"], "model_hash": p["model_hash"]}


@app.get("/admin/state")
async def admin_state():
    return state


@app.post("/admin/mode/{mode}")
async def admin_mode(mode: str):
    if mode not in MODES:
        return JSONResponse({"error": f"모드는 {sorted(MODES)} 중 하나"}, status_code=400)
    state["mode"] = mode
    return {"mode": mode}


@app.post("/plain")
async def plain(request: Request):
    try:
        env = await request.json()
        status, payload = handle(env.get("certificate"), env.get("salt"), env.get("body"))
    except Exception:
        status, payload = 403, {"error": {"code": "N-SIG"}}
    return JSONResponse(payload, status_code=status)


@app.post("/gateway")
async def gateway(request: Request):
    p = parts()
    if "ohttp" not in p:
        return Response(status_code=404)
    key_id, sk = p["ohttp"]
    try:
        inner, ctx = open_request(key_id, sk, await request.body())
        req = bhttp.decode_request(inner)
        cert_header = req.header("n2sf-certificate")
        cert = json.loads(base64.b64decode(cert_header)) if cert_header else None
        body = json.loads(req.content.decode("utf-8"))
        salt = req.header("n2sf-salt")
    except (OhttpError, bhttp.BhttpError, ValueError):
        return Response(content=b"T-REQ", status_code=400)
    status, payload = handle(cert, salt, body)
    out = bhttp.Response(status, [("content-type", "application/json")], json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return Response(content=ctx.seal_response(bhttp.encode_response(out)), media_type=MEDIA_RESPONSE)
