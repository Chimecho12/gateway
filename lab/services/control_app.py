"""control: 관리망 제어(8087). 묶는 주소는 N2SF_CONTROL_BIND(기본 127.0.0.1, VM 에서는 관리망 주소)로 정한다.

관리자 토큰(OIDC, core 와 같은 검증기)을 받아 정책 묶음을 보여 주고 목적지를 정지·재개한다.
정지는 바로(닫는 방향), 재개는 작성자와 다른 관리자의 승인과 정책 서명 키 서명을 거쳐야 한다(FR-PTH-06, GOV-POL-01·03).
판정 기록은 core 의 읽기 API 를 그대로 중계한다. 시험 관측(실험자 전용, 실제 운영에서는 볼 수 없음)은 따로 둔다.

엔드포인트
  GET  /v1/policy                              정책 묶음 보기(현재 판, 목적지 실효 상태)
  POST /v1/destinations/{dest_id}/suspend      정지(관리자)
  POST /v1/destinations/{dest_id}/resume       재개 요청 만들기(작성자) -> 승인 대기
  GET  /v1/approvals                           재개 요청과 이력
  POST /v1/approvals/{proposal_id}/approve     승인(작성자와 다른 관리자, 정책 서명 키로 서명)
  POST /v1/approvals/{proposal_id}/reject      거절
  GET  /v1/verdicts, /v1/verdicts/{ref}        core 판정 기록 중계(읽기 전용)
  GET  /v1/pathmon/{flow|requests|ohttp|rules|actions|alerts}, /v1/pathmon/requests/{ref}  pathmon 읽기 중계
  POST /v1/observations                        호스트 수집기가 시험 관측 기록을 올림
  GET  /v1/observations                        시험 관측(배너 포함)
  GET  /healthz
"""
from __future__ import annotations

import base64
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.common import http as safe_http
from backend.common.oidc import AuthError, TokenVerifier
from backend.common.policy import load_bundle
from backend.common.policy_live import BUNDLE_FILE, STATUS_FILE, BundleWatcher
from backend.control.approvals import Actor, ApprovalBook, ApprovalError, actor_ref
from backend.control.observations import ObservationStore
from lab import config
from lab.services.runtime import oidc_config
from lab.store import load_ring, load_signing_key, read_json

MAX_UPLOAD = 1024 * 1024
app = FastAPI(title="control")
_parts: dict = {}


def parts() -> dict:
    if not _parts:
        state = config.STATE_DIR
        ring = load_ring(state / "rings" / "policy.json")
        bundle = load_bundle(read_json(state / "policy" / "policy_bundle.json"), ring)
        live = Path(config.POLICY_LIVE_DIR) if config.POLICY_LIVE_DIR else None
        watch = BundleWatcher(live / BUNDLE_FILE if live else None, ring, bundle)
        if live:
            status_path = live / STATUS_FILE
        elif config.CORE_STATE:
            status_path = Path(config.CORE_STATE) / "policy" / STATUS_FILE
        else:
            raise RuntimeError("N2SF_POLICY_LIVE_DIR 또는 N2SF_CORE_STATE 가 필요하다")
        key_path = Path(config.POLICY_SIGNING_KEY) if config.POLICY_SIGNING_KEY else state.parent / "admin" / "keys" / "policy_signing.json"
        data = Path(config.CONTROL_DATA)
        _parts.update(
            watch=watch,
            verifier=TokenVerifier(oidc_config(state)),
            actor_key=base64.b64decode(read_json(state / "keys" / "actor_hmac.json")["key"]),
            book=ApprovalBook(policy=watch.current, ring=ring, status_path=status_path, signer=lambda: load_signing_key(key_path),
                              history_path=data / "approvals.jsonl"),
            observations=ObservationStore(data / "observations.jsonl"),
        )
    return _parts


def _actor(request: Request) -> Actor:
    p = parts()
    principal = p["verifier"].verify(request.headers.get("authorization"))
    return Actor(actor_ref(p["actor_key"], principal.sub), principal.roles)


ADMIN_ROLE = "n2sf-admin"


def _admin(request: Request) -> JSONResponse | None:
    """관리 API 읽기·시험 관측은 관리자 역할 토큰만(관리망 한정은 망 배치가 맡는다, E07). 실패하면 응답을 돌려준다."""
    try:
        if ADMIN_ROLE not in _actor(request).roles:
            raise ApprovalError("role", "관리자 역할이 필요하다", 403)
    except (AuthError, ApprovalError) as exc:
        return _err(exc)
    return None


def _err(exc: Exception) -> JSONResponse:
    if isinstance(exc, AuthError):
        return JSONResponse({"error": {"code": "auth", "reason": exc.reason}}, status_code=401)
    assert isinstance(exc, ApprovalError)
    return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)


@app.get("/healthz")
async def healthz():
    p = parts()
    return {"ok": True, "policy_version": p["watch"].current().policy_version}


@app.get("/v1/policy")
async def policy(request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    p = parts()
    b = p["watch"].current()
    status = p["book"].destinations()
    return {
        "policy_version": b.policy_version, "scope_version": b.scope_version, "bundle_hash": b.bundle_hash, "signer_key_id": b.signer_key_id,
        "transport": {"mode": b.transport.get("mode"), "relays": b.transport.get("relays", []), "key_pins": b.transport.get("key_pins", []),
                      "padding": b.transport.get("padding"), "unencapsulated_response": b.transport.get("unencapsulated_response")},
        "experiments": b.experiments, "auto_rules": b.auto_rules,
        "destinations": [{"dest_id": d.dest_id, "operator": d.operator, "grade_ceiling": str(d.grade_ceiling), "route": d.route,
                          "status": status.get(d.dest_id), "approved_node_kids": list(d.approved_node_kids),
                          "approved_models": [{"model_id": m.model_id, "file_sha256": m.file_sha256} for m in d.approved_models]}
                         for d in b.destinations.values()],
    }


@app.post("/v1/destinations/{dest_id}/suspend")
async def suspend(dest_id: str, request: Request):
    try:
        return parts()["book"].suspend(_actor(request), dest_id, "MANUAL")
    except (AuthError, ApprovalError) as exc:
        return _err(exc)


@app.post("/v1/destinations/{dest_id}/resume")
async def resume(dest_id: str, request: Request):
    try:
        raw = await request.body()
        body = await request.json() if raw else {}
        reason = body.get("reason", "") if isinstance(body, dict) else ""
        return JSONResponse(parts()["book"].request_resume(_actor(request), dest_id, str(reason)), status_code=202)
    except (AuthError, ApprovalError) as exc:
        return _err(exc)
    except ValueError:
        return JSONResponse({"error": "bad_request"}, status_code=400)


@app.get("/v1/approvals")
async def approvals(request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    book = parts()["book"]
    return {"proposals": sorted(book.proposals.values(), key=lambda p: p["proposal_id"]), "history": book.history[-200:]}


@app.post("/v1/approvals/{proposal_id}/approve")
async def approve(proposal_id: int, request: Request):
    try:
        return parts()["book"].approve(proposal_id, _actor(request))
    except (AuthError, ApprovalError) as exc:
        return _err(exc)


@app.post("/v1/approvals/{proposal_id}/reject")
async def reject(proposal_id: int, request: Request):
    try:
        return parts()["book"].reject(proposal_id, _actor(request))
    except (AuthError, ApprovalError) as exc:
        return _err(exc)


async def _get(base: str, path: str, params: dict | None = None) -> JSONResponse:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await safe_http.arequest(client, "GET", f"{base.rstrip('/')}{path}", params=params)
        return JSONResponse(r.json(), status_code=r.status_code)
    except (httpx.HTTPError, ValueError, safe_http.UnsafeResponse):
        return JSONResponse({"error": "upstream_unavailable"}, status_code=502)


async def _core(path: str, params: dict | None = None) -> JSONResponse:
    return await _get(config.CORE_URL, path, params)


@app.get("/v1/verdicts")
async def verdicts(request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    allowed = {"limit", "action", "code", "dest_id", "path_mode", "since"}
    return await _core("/v1/verdicts", {k: v for k, v in request.query_params.items() if k in allowed})


@app.get("/v1/verdicts/{request_ref}")
async def verdict(request_ref: str, request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    if len(request_ref) != 64 or any(c not in "0123456789abcdef" for c in request_ref):
        return JSONResponse({"error": "bad_ref"}, status_code=400)
    return await _core(f"/v1/verdicts/{request_ref}")


PATHMON_VIEWS = ("flow", "requests", "ohttp", "rules", "actions", "alerts")


@app.get("/v1/pathmon/{view}")
async def pathmon_view(view: str, request: Request):
    """pathmon 읽기 API 를 관리망으로 중계한다(경계 VM 내부 8086 을 바깥에 열지 않는다)."""
    if (denied := _admin(request)) is not None:
        return denied
    if view not in PATHMON_VIEWS or not config.PATHMON_URL:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return await _get(config.PATHMON_URL, f"/v1/{view}", {k: v for k, v in request.query_params.items() if k == "limit"})


@app.get("/v1/pathmon/requests/{request_ref}")
async def pathmon_trace(request_ref: str, request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    if len(request_ref) != 64 or any(c not in "0123456789abcdef" for c in request_ref) or not config.PATHMON_URL:
        return JSONResponse({"error": "bad_ref"}, status_code=400)
    return await _get(config.PATHMON_URL, f"/v1/requests/{request_ref}")


@app.post("/v1/observations")
async def upload_observations(request: Request):
    if (denied := _admin(request)) is not None:
        return denied
    raw = await request.body()
    if len(raw) > MAX_UPLOAD:
        return JSONResponse({"error": "too_large"}, status_code=413)
    try:
        body = await request.json()
        records = body["records"]
        if not isinstance(records, list):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return JSONResponse({"error": "bad_request"}, status_code=400)
    accepted, rejected = parts()["observations"].add(records)
    return {"accepted": accepted, "rejected": rejected}


@app.get("/v1/observations")
async def observations(request: Request, observer: str | None = None, limit: int = 200):
    if (denied := _admin(request)) is not None:
        return denied
    return parts()["observations"].view(observer, limit)
