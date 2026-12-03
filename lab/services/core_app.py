"""gateway-core: 등급 간 통제 지점(CDS의 내부 구성요소).

업무망(민감 등급)에서 온 요청을 받아 등급을 판정하고, 통과한 요청만 '확인서 + 재조립 본문' 봉투로 만들어
송신부(gateway-egress)에 넘긴다. 돌아온 응답은 노드 처리 증거를 확인서와 맞대어 본 뒤에만 업무망으로 들인다.
"""
from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.gateway.codes import CODES, action_of
from backend.gateway.verdict.evidence_check import check_evidence
from lab import config
from lab.services.runtime import CoreRuntime, build_core

STATUS = {"PASS": 200, "BLOCK": 403, "HOLD": 409}
runtime: CoreRuntime | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runtime
    runtime = build_core(config.STATE_DIR)
    config.AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="gateway-core", lifespan=lifespan)


def _audit(record: dict) -> None:
    with (config.AUDIT_DIR / "audit.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _explain(codes: list[str]) -> list[dict]:
    return [{"code": c, "meaning": CODES[c].meaning, "basis": CODES[c].basis} for c in codes if c in CODES]


async def _deliver(dest_via_ohttp: bool, envelope: dict, transport: str) -> dict:
    """봉투를 목적지로 보낸다. 반환: {status, payload, transport_code}."""
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT) as client:
            if dest_via_ohttp:
                r = await client.post(f"{config.EGRESS_URL}/send", json={**envelope, "transport": transport})
                return r.json()
            r = await client.post(f"{config.INTERNAL_NODE_URL}/plain", json=envelope)
            return {"status": r.status_code, "payload": r.json(), "transport_code": None}
    except (httpx.HTTPError, ValueError):
        return {"status": 0, "payload": None, "transport_code": "T-NET"}


@app.get("/healthz")
async def healthz():
    assert runtime is not None
    return {"ok": True, "baseline": runtime.baseline.version, "registry_snapshot": runtime.registry.snapshot_hash[:16]}


@app.get("/audit")
async def audit(n: int = 10):
    path = config.AUDIT_DIR / "audit.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()[-max(1, min(n, 200)):] if path.exists() else []
    return [json.loads(line) for line in lines]


@app.post("/v1/chat/completions")
async def chat(request: Request):
    assert runtime is not None
    raw = await request.body()
    transport = request.headers.get("x-n2sf-transport", "ohttp")
    decision = runtime.pipeline.evaluate(raw)
    codes = list(decision.codes)
    record = {"ts": int(time.time()), "transport": None, **decision.audit, "statement": decision.statement}
    content, detail = None, None

    if decision.action == "PASS":
        issued = decision.certificate
        cert = issued.cert
        dest = runtime.policy.destination_for(decision.outbound_body["model"])
        record["transport"] = transport if dest.via_ohttp else "internal"
        result = await _deliver(dest.via_ohttp, {"certificate": cert, "salt": issued.salt_hex, "body": decision.outbound_body}, transport)
        payload = result.get("payload") or {}
        if result.get("transport_code"):
            codes = ["B-TRN", result["transport_code"]]
        elif result.get("status") != 200:
            codes = ["B-TRN", str(payload.get("error", {}).get("code", "T-NET"))]
        else:
            try:
                content = payload["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                content = None
            ok, detail = check_evidence(runtime.node_keys, payload.get("n2sf_evidence"), cert, issued.cert_hash, content if isinstance(content, str) else "")
            if not ok:
                codes, content = ["D-EVI"], None
            else:
                commit_codes, _ = runtime.pipeline.commit_response(decision, content)
                if commit_codes != ["PASS"]:
                    codes, content = commit_codes, None

    action = action_of(codes)
    record.update({"action": action, "codes": codes, "evidence_check": detail})
    _audit(record)
    n2sf = {
        "action": action,
        "codes": codes,
        "explain": _explain(codes),
        "aggregate_grade": str(decision.aggregate_grade) if decision.aggregate_grade else None,
        "notices": decision.notices,
        "transport": record["transport"],
        "evidence_check": detail,
        "turn_ref": decision.certificate.cert_hash if (action == "PASS" and decision.certificate) else None,
        "rendered_user": decision.outbound_body["messages"][-1]["content"] if (action == "PASS" and decision.outbound_body) else None,
    }
    body = {"n2sf": n2sf}
    if action == "PASS":
        body["choices"] = [{"index": 0, "message": {"role": "assistant", "content": content}}]
    return JSONResponse(body, status_code=STATUS[action])
