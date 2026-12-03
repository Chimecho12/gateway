"""node: AI 추론 노드.

역할 ext = 기관 밖 공개 등급 AI(OHTTP 캡슐을 열어 처리), 역할 int = 기관 내부 민감 등급 AI(가정).
어느 쪽이든 추론 전에 확인서를 검증하고(사전 확인), 처리 뒤에는 증거에 서명한다.
"""
from __future__ import annotations

import base64
import json

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from backend.common.grade import Grade
from backend.node.evidence import build_evidence
from backend.node.precheck import NodePrecheck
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
        _parts["precheck"] = NodePrecheck(key.key_id, Grade.O if role_ext else Grade.S, load_ring(config.STATE_DIR / "gateway_ring.json"))
        if role_ext:
            rec = read_json(config.STATE_DIR / "ohttp_private.json")
            _parts["ohttp"] = (rec["key_id"], base64.b64decode(rec["private"]))
    return _parts


def handle(cert: object, salt: object, body: object) -> tuple[int, dict]:
    """사전 확인 → 추론 → 증거 서명."""
    p = parts()
    try:
        result = p["precheck"].check(cert, salt, body)
    except Exception:
        return 403, {"error": {"code": "N-SIG"}}
    if not result.ok:
        return 403, {"error": {"code": result.code}}
    text = model.generate(body["messages"])
    evidence = build_evidence(p["key"], cert, text, model.MODEL_ID)
    payload = {"choices": [{"index": 0, "message": {"role": "assistant", "content": text}}], "n2sf_evidence": evidence}
    if state["mode"] == "no_evidence":
        del payload["n2sf_evidence"]
    elif state["mode"] == "swap_response":
        payload["choices"][0]["message"]["content"] = text + " (노드가 서명 뒤에 바꾼 내용)"
    return 200, payload


@app.get("/healthz")
async def healthz():
    p = parts()
    return {"ok": True, "role": config.NODE_ROLE, "node_key_id": p["key"].key_id}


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
        cert = json.loads(base64.b64decode(req.header("n2sf-certificate") or ""))
        body = json.loads(req.content.decode("utf-8"))
        salt = req.header("n2sf-salt")
    except (OhttpError, bhttp.BhttpError, ValueError):
        return Response(content=b"T-REQ", status_code=400)
    status, payload = handle(cert, salt, body)
    out = bhttp.Response(status, [("content-type", "application/json")], json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return Response(content=ctx.seal_response(bhttp.encode_response(out)), media_type=MEDIA_RESPONSE)
