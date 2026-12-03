"""gateway-core: 등급 간 통제 지점(경계 VM, CDS의 내부 구성요소).

업무망에서 온 요청을 고정 단계(인증 → 단말 상태 → 형식 → 내용 판정 → 확인서 → 송신 → 반입 판정 → 전달 → 기록)로
처리한다. 통과한 요청만 '확인서 + 재조립 본문' 봉투로 송신부(gateway-egress) 또는 내부 노드에 넘기고,
돌아온 응답은 처리 증거를 보낸 확인서와 맞대어 본 뒤에만 업무망으로 들인다.

엔드포인트
  POST /v1/chat/completions        업무 단말(zone_a). Authorization: Bearer <OIDC 토큰>,
                                   x-n2sf-transport: plain | ohttp-only | ohttp(기본), x-n2sf-terminal-id
  GET  /v1/verdicts                판정 기록 목록(읽기 전용, 경계 VM 내부). limit, action, code, dest_id, path_mode, since
  GET  /v1/verdicts/{request_ref}  판정 기록 단건
  GET  /v1/codes                   판정 코드 사전(DR-SCH-10)
  GET  /healthz
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.common.codes import dictionary, explain
from backend.common.policy import Destination
from backend.common.schema import versions as schema_versions
from backend.gateway.core.pipeline import RequestMeta, SendResult
from lab import config
from lab.services.runtime import CoreRuntime, build_core

STATUS = {"PASS": 200, "BLOCK": 403, "HOLD": 409}
runtime: CoreRuntime | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runtime
    config.AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    runtime = build_core(config.STATE_DIR, config.AUDIT_DIR)
    yield


app = FastAPI(title="gateway-core", lifespan=lifespan)


async def send(dest: Destination, envelope: dict, path_mode: str) -> SendResult:
    """송신 단계: OHTTP 목적지는 egress 로, 내부 목적지는 내부 노드로 보낸다."""
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
            if dest.via_ohttp:
                r = await client.post(f"{config.EGRESS_URL}/send", json={**envelope, "transport": path_mode, "dest_id": dest.dest_id})
                data = r.json()
                return SendResult(int(data.get("status", 0)), data.get("payload"), data.get("transport_code"), data.get("relay_id"), data.get("resp_kind", "json"))
            r = await client.post(f"{config.INTERNAL_NODE_URL}/plain", json=envelope)
            return SendResult(r.status_code, r.json(), None, None, "json")
    except (httpx.HTTPError, ValueError):
        return SendResult(0, None, "T-NET", None, "error")


@app.get("/healthz")
async def healthz():
    assert runtime is not None
    policy = runtime.policy.current()
    return {
        "ok": True,
        "policy_version": policy.policy_version,
        "scope_version": policy.scope_version,
        "registry_snapshot": runtime.registry.snapshot_hash[:16],
        "schemas": schema_versions(),
        "telemetry": runtime.telemetry.stats(),
    }


@app.get("/v1/codes")
async def codes():
    return dictionary()


@app.get("/v1/verdicts")
async def verdicts(limit: int = 50, action: str | None = None, code: str | None = None, dest_id: str | None = None, path_mode: str | None = None, since: float | None = None):
    assert runtime is not None
    records = runtime.store.query(limit=limit, action=action, code=code, dest_id=dest_id, path_mode=path_mode, since=since)
    return {"record_version": "1", "count": len(records), "records": records}


@app.get("/v1/verdicts/{request_ref}")
async def verdict(request_ref: str):
    assert runtime is not None
    record = runtime.store.get(request_ref)
    if record is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return record


@app.get("/audit")
async def audit(n: int = 10):
    """이전 판 호환(최근 판정 기록). 새 화면은 /v1/verdicts 를 쓴다."""
    assert runtime is not None
    return list(reversed(runtime.store.query(limit=n)))


@app.post("/v1/chat/completions")
async def chat(request: Request):
    assert runtime is not None
    started = time.perf_counter()
    meta = RequestMeta(
        authorization=request.headers.get("authorization"),
        terminal_id=request.headers.get("x-n2sf-terminal-id"),
        transport=request.headers.get("x-n2sf-transport"),
    )
    outcome = await runtime.pipeline.handle(await request.body(), meta, send)
    decision, record = outcome.decision, outcome.record
    n2sf = {
        "action": outcome.action,
        "codes": outcome.codes,
        "explain": explain(outcome.codes),
        "aggregate_grade": record["aggregate_grade"],
        "notices": decision.notices,
        "transport": record["path_mode"],
        "experimental": record["experimental"],
        "request_ref": record["request_ref"],
        "stages": [{"stage": s["stage"], "result": s["result"], "codes": s["codes"]} for s in record["stages"]],
        "evidence_check": outcome.import_result.detail if outcome.import_result else None,
        "policy_version": record["policy_version"],
        "scope_version": record["scope_version"],
        "turn_ref": decision.certificate.cert_hash if (outcome.action == "PASS" and decision.certificate) else None,
        "rendered_user": decision.outbound_body["messages"][-1]["content"] if (outcome.action == "PASS" and decision.outbound_body) else None,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }
    body = {"n2sf": n2sf}
    if outcome.action == "PASS":
        body["choices"] = [{"index": 0, "message": {"role": "assistant", "content": outcome.content}}]
    return JSONResponse(body, status_code=STATUS[outcome.action])
