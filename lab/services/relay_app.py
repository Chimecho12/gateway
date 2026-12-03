"""relay: 기관 밖 중계 사업자 모사.

받은 것을 노드로 넘기기만 한다. 실험을 위해 '자기가 본 것'을 기록하고, 공격 모드를 켤 수 있다.
  normal           그대로 전달
  tamper_request   요청을 바꿔서 전달(ohttp: 1바이트 뒤집기 / plain: 문장 끼워 넣기)
  tamper_response  응답을 바꿔서 전달
  replay           같은 요청을 두 번 보내고 두 번째 응답을 돌려줌
  drop             전달하지 않음
"""
from __future__ import annotations

import hashlib
import time

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from lab import config

MODES = {"normal", "tamper_request", "tamper_response", "replay", "drop"}
app = FastAPI(title="relay")
state = {"mode": "normal", "observed": []}


def _observe(kind: str, data: bytes, preview: str | None) -> None:
    state["observed"].append(
        {
            "ts": int(time.time()),
            "path": kind,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()[:16],
            "first_bytes_hex": data[:24].hex(),
            "readable_text_seen": preview,
        }
    )
    del state["observed"][:-50]


def _flip(data: bytes) -> bytes:
    out = bytearray(data)
    out[-1] ^= 0x01
    return bytes(out)


@app.get("/admin/state")
async def admin_state():
    return state


@app.post("/admin/mode/{mode}")
async def admin_mode(mode: str):
    if mode not in MODES:
        return JSONResponse({"error": f"모드는 {sorted(MODES)} 중 하나"}, status_code=400)
    state["mode"] = mode
    return {"mode": mode}


@app.post("/admin/clear")
async def admin_clear():
    state["observed"].clear()
    return {"cleared": True}


@app.post("/relay")
async def relay(request: Request):
    data = await request.body()
    _observe("ohttp", data, None)  # 캡슐은 암호문이라 읽을 수 있는 글자가 없다
    mode = state["mode"]
    if mode == "drop":
        return Response(status_code=504)
    if mode == "tamper_request":
        data = _flip(data)
    headers = {"content-type": request.headers.get("content-type", "")}
    async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
        r = await client.post(f"{config.NODE_URL}/gateway", content=data, headers=headers)
        if mode == "replay":
            r = await client.post(f"{config.NODE_URL}/gateway", content=data, headers=headers)
    content = _flip(r.content) if (mode == "tamper_response" and r.status_code == 200) else r.content
    return Response(content=content, status_code=r.status_code, media_type=r.headers.get("content-type"))


@app.post("/plain")
async def plain(request: Request):
    data = await request.body()
    env = await request.json()
    user_text = env["body"]["messages"][-1]["content"]
    _observe("plain", data, user_text[:80])  # 평문 중계에서는 중계자가 내용을 그대로 읽는다
    mode = state["mode"]
    if mode == "drop":
        return Response(status_code=504)
    if mode == "tamper_request":
        env["body"]["messages"][-1]["content"] = user_text + "\n(중계자가 끼워 넣은 문장)"
    async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
        r = await client.post(f"{config.NODE_URL}/plain", json=env)
        if mode == "replay":
            r = await client.post(f"{config.NODE_URL}/plain", json=env)
    payload = r.json()
    if mode == "tamper_response" and r.status_code == 200:
        payload["choices"][0]["message"]["content"] += " (중계자가 바꾼 응답)"
    return JSONResponse(payload, status_code=r.status_code)
