"""pathmon: 경로 관제(8086, 경계 VM 내부망 전용). 판정 경로가 아니다(받는 쪽이 죽어도 요청 처리는 계속된다).

core·egress 의 텔레메트리 이벤트 v1 을 받아 집계하고 위험 규칙(PC01·PC02)을 평가한다.
자동 동작은 닫는 방향만 적용한다: PC02 는 상태 파일에 정지를 쓰고 core 는 다음 요청부터 B-APV 로 막는다.
재개·릴레이 전환·핀 갱신은 제안만 만들고 적용하지 않는다(control 의 관리자 승인·서명).

엔드포인트(모두 원문·식별자 원값 없음)
  POST /v1/events                  이벤트 v1 받기(core·egress)
  GET  /v1/flow                    흐름도: 구간·릴레이·목적지 집계와 상태색, 구간별 '누가 무엇을 보는가'
  GET  /v1/requests                최근 요청 참조값 목록(request_ref, 마지막 판정, 코드)
  GET  /v1/requests/{request_ref}  요청 추적: 단계별 결과·코드·통제 ID·key_id·릴레이
  GET  /v1/ohttp                   OHTTP 상태: key_id, KEM·KDF·AEAD, 핀 상태, message/ohttp-req·res 건수, 비캡슐 응답 수
  GET  /v1/rules                   위험 규칙 PC01~PC09 상태
  GET  /v1/actions                 자동 동작 기록(닫는 방향만)과 제안(여는 방향, 미적용)
  GET  /v1/alerts                  규칙 발화 기록(요청 참조값·코드·정책 버전)
  GET  /v1/pathmon/...             위 읽기 API 의 별칭(control 중계와 같은 경로, 경로 관제 화면용)
  GET  /ui/pathctl/                경로 관제 화면(frontend/dist 정적 파일, N2SF_UI_DIR). 관리 대시보드는 내지 않는다.
  GET  /healthz
"""
from __future__ import annotations

import base64
import os
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.common.canonical import sha256_hex
from backend.common.policy import load_bundle
from backend.common.policy_live import BUNDLE_FILE, STATUS_FILE, BundleWatcher
from backend.common.telemetry import SIGNATURE_HEADER, SOURCE_HEADER, EventAuthenticator
from backend.common.webui import StaticUI
from backend.pathmon.monitor import Pathmon
from lab import config
from lab.services.runtime import load_event_keys
from lab.store import load_ring, read_json

MAX_EVENT_BYTES = 16 * 1024
app = FastAPI(title="pathmon")
_parts: dict = {}
ui = StaticUI(Path(os.environ["N2SF_UI_DIR"]) if os.environ.get("N2SF_UI_DIR") else None, ("pathctl",))


@lru_cache(maxsize=1)
def event_authenticator(state: Path) -> EventAuthenticator:
    return EventAuthenticator(load_event_keys(state))


def monitor() -> Pathmon:
    if not _parts:
        ring = load_ring(config.STATE_DIR / "rings" / "policy.json")
        bundle = load_bundle(read_json(config.STATE_DIR / "policy" / "policy_bundle.json"), ring)
        live = Path(config.POLICY_LIVE_DIR) if config.POLICY_LIVE_DIR else None
        watch = BundleWatcher(live / BUNDLE_FILE if live else None, ring, bundle)
        status_path = (live / STATUS_FILE) if live else (Path(config.CORE_STATE) / "policy" / STATUS_FILE if config.CORE_STATE else None)
        kc = read_json(config.STATE_DIR / "ohttp_key_config.json")
        key = {"key_id": kc.get("key_id", config.OHTTP_KEY_ID), "key_config_sha256": sha256_hex(base64.b64decode(kc["key_config"]))}
        _parts["mon"] = Pathmon(watch.current, ring, status_path, key)
    return _parts["mon"]


@app.get("/healthz")
async def healthz():
    m = monitor()
    return {"ok": True, "policy_version": m.policy().policy_version, "status_file": m.rules.status_path is not None, **m.stats()}


@app.post("/v1/events")
async def events(request: Request):
    source = request.headers.get(SOURCE_HEADER, "")
    signature = request.headers.get(SIGNATURE_HEADER, "")
    if source not in ("core", "egress") or len(signature) != 64:
        return JSONResponse({"accepted": False}, status_code=401)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_EVENT_BYTES:
            return JSONResponse({"accepted": False}, status_code=413)
        raw.extend(chunk)
    event = event_authenticator(config.STATE_DIR).verify(source, signature, bytes(raw))
    if event is None:
        return JSONResponse({"accepted": False}, status_code=401)
    ok = monitor().ingest(event)
    return JSONResponse({"accepted": ok}, status_code=202 if ok else 400)


@app.get("/v1/flow")
async def flow():
    return monitor().flow()


@app.get("/v1/requests")
async def requests(limit: int = 50):
    agg = monitor().aggregator
    refs = list(agg.requests.items())[-max(1, min(limit, 500)):]
    out = []
    for ref, evs in reversed(refs):
        last = max(enumerate(evs), key=lambda p: (p[1]["ts"], p[0]))[1]  # 같은 시각이면 늦게 들어온 것
        codes = sorted({c for e in evs for c in e["codes"]})
        verdict = "block" if any(e["verdict"] == "block" for e in evs) else last["verdict"]
        out.append({"request_ref": ref, "last_stage": last["stage"], "verdict": verdict, "codes": codes,
                    "dest_id": last.get("dest_id"), "transport": last.get("transport"), "policy_version": last.get("policy_version"), "ts": last["ts"]})
    return {"count": len(out), "requests": out}


@app.get("/v1/requests/{request_ref}")
async def trace(request_ref: str):
    steps = monitor().aggregator.trace(request_ref)
    if steps is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return {"request_ref": request_ref, "steps": steps}


@app.get("/v1/ohttp")
async def ohttp():
    return monitor().ohttp_status()


@app.get("/v1/rules")
async def rules():
    m = monitor()
    return {"policy_version": m.policy().policy_version, "rules": m.rules.rules_view(), "destinations": m.rules.dest_status()}


@app.get("/v1/actions")
async def actions():
    r = monitor().rules
    return {"auto_actions": [asdict(a) for a in r.actions], "proposals": [asdict(p) for p in r.proposals]}


@app.get("/v1/alerts")
async def alerts(limit: int = 100):
    return {"alerts": list(monitor().rules.hit_log)[-max(1, min(limit, 500)):]}


ALIASES = {"flow": flow, "ohttp": ohttp, "rules": rules, "actions": actions}


@app.get("/v1/pathmon/{view}")
async def alias_view(view: str, limit: int = 50):
    """경로 관제 화면이 control 중계(/v1/pathmon/*)와 같은 경로로 읽게 하는 별칭. 읽기 전용."""
    if view == "requests":
        return await requests(limit)
    if view == "alerts":
        return await alerts(limit)
    handler = ALIASES.get(view)
    if handler is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return await handler()


@app.get("/v1/pathmon/requests/{request_ref}")
async def alias_trace(request_ref: str):
    return await trace(request_ref)


@app.get("/ui")
async def ui_root():
    return ui.response("")


@app.get("/ui/{rel:path}")
async def ui_file(rel: str):
    return ui.response(rel)
