"""정책 묶음(DR-SCH-08) 서명·검증·적재와 목적지 상태 갱신 경계.

정책 묶음(승인 목록의 정본)은 정책 서명 키로 서명된 파일이다. 운영 중 바뀌는 목적지 상태는
별도 상태 파일(policy_status.json)에 차례로 덧붙인다.
  - 정지(suspended): 닫는 방향이라 서명 없이 덧붙일 수 있다(pathmon 자동 정지, FR-PTH-06).
  - 재개(active)   : 정책 서명 키의 서명이 있어야 효력이 있다(관리자 승인, FR-PTH-07).
core 는 요청마다 상태 파일의 수정 시각을 보고 바뀌었으면 다시 읽는다.

용도 영역(R1-L6): 정책 서명 키가 서명하는 두 객체에 서명 대상 안의 typ 필드를 둔다. 묶음은 "n2sf-policy-bundle"
(묶음 판 3), 상태 항목은 "n2sf-policy-status"(상태 판 2). 다른 typ 이거나 typ 이 없는 객체는 서명이 맞아도 받지 않는다.
판 이관: 묶음 판 2 는 받지 않는다(provision·lab.tools.policy 로 다시 서명). 상태 파일 판 1 은 읽되, 그 안의 서명된
재개(active) 항목은 typ 이 없으므로 효력이 없고(닫는 방향), 정지 항목은 그대로 효력이 있다. 새로 쓰면 판 2 로 바꾼다.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from .canonical import hash_obj
from .grade import Grade
from .schema import check as schema_check
from .filelock import atomic_write
from .signing import KeyRing, SigningKey, sign_object, strip_signature, verify_object

STATUS_VERSION = "2"
LEGACY_STATUS_VERSIONS = ("1",)
BUNDLE_TYP = "n2sf-policy-bundle"
STATUS_TYP = "n2sf-policy-status"


class PolicyError(Exception):
    """정책 묶음 서명·형식 오류. core 는 기동하지 않는다."""


@dataclass(frozen=True)
class ApprovedModel:
    model_id: str
    file_sha256: str
    deepprove_commitment: str | None


@dataclass(frozen=True)
class Destination:
    dest_id: str
    operator: str
    grade_ceiling: Grade
    status: str
    route: str  # ohttp | internal
    request_models: tuple[str, ...]
    approved_node_kids: tuple[str, ...]
    approved_models: tuple[ApprovedModel, ...]

    @property
    def via_ohttp(self) -> bool:
        return self.route == "ohttp"

    def node_ok(self, node_kid: str) -> bool:
        return node_kid in self.approved_node_kids

    def model_ok(self, model_id: str, model_hash: str) -> bool:
        return any(m.model_id == model_id and m.file_sha256 == model_hash for m in self.approved_models)


@dataclass(frozen=True)
class PolicyBundle:
    policy_version: str
    scope_version: str
    destinations: dict[str, Destination]
    transport: dict
    auto_rules: dict
    experiments: dict
    bundle_hash: str
    signer_key_id: str
    status_overrides: dict[str, str] = field(default_factory=dict)

    def destination_for(self, model: str) -> Destination | None:
        return next((d for d in self.destinations.values() if model in d.request_models), None)

    def status_of(self, dest_id: str) -> str:
        return self.status_overrides.get(dest_id, self.destinations[dest_id].status)

    def key_pin(self, dest_id: str) -> dict | None:
        return next((p for p in self.transport["key_pins"] if p["dest_id"] == dest_id), None)

    @property
    def ohttp_only_allowed(self) -> bool:
        return bool(self.experiments.get("ohttp_only"))

    @property
    def current_certificate_allowed(self) -> bool:
        """현행 확인서(FR-CRT-09 의 O1 구성) 실험 판인가. 실험자 역할과 함께여야 열린다(core 5단계)."""
        return bool(self.experiments.get("current_certificate"))


def finalize_source(source: dict, key_config_sha256: dict[str, str]) -> dict:
    """원본의 key_pins 에서 config_sha256 = "provision" 인 칸을 실제 키 설정 해시로 채운다."""
    bundle = json.loads(json.dumps(source))
    for pin in bundle["transport"]["key_pins"]:
        if pin["config_sha256"] == "provision":
            pin["config_sha256"] = key_config_sha256[pin["dest_id"]]
    return bundle


def sign_bundle(key: SigningKey, bundle: dict) -> dict:
    body = strip_signature(bundle)
    schema_check("policy_bundle", body)  # typ = n2sf-policy-bundle, bundle_version = 3
    if any(p["config_sha256"] == "provision" for p in body["transport"]["key_pins"]):
        raise PolicyError("key_pins 에 채우지 않은 값이 있음")
    return sign_object(key, body)


def load_bundle(signed: dict, ring: KeyRing) -> PolicyBundle:
    if not verify_object(ring, signed):
        raise PolicyError("정책 묶음 서명 불일치")
    if signed.get("typ") != BUNDLE_TYP:
        raise PolicyError("정책 묶음 용도(typ)가 아님")
    try:
        schema_check("policy_bundle", signed)
    except ValueError as exc:
        raise PolicyError(str(exc)) from exc
    dests = {}
    for d in signed["destinations"]:
        dests[d["dest_id"]] = Destination(
            dest_id=d["dest_id"],
            operator=d["operator"],
            grade_ceiling=Grade.parse(d["grade_ceiling"]),
            status=d["status"],
            route=d["route"],
            request_models=tuple(d["request_models"]),
            approved_node_kids=tuple(d["approved_node_kids"]),
            approved_models=tuple(ApprovedModel(m["model_id"], m["file_sha256"], m.get("deepprove_commitment")) for m in d["approved_models"]),
        )
    return PolicyBundle(
        policy_version=signed["policy_version"],
        scope_version=signed["scope_version"],
        destinations=dests,
        transport=signed["transport"],
        auto_rules=signed["auto_rules"],
        experiments=signed["experiments"],
        bundle_hash=hash_obj(signed),
        signer_key_id=signed["sig"]["key_id"],
    )


# 목적지 상태 파일 -------------------------------------------------------------
# 형식: {"status_version": "2", "entries": [항목, ...]}   (판 1 파일은 읽기만, 위 이관 규칙)
# 항목: {"typ": "n2sf-policy-status", "seq": 1, "dest_id": "ext-ai", "status": "suspended"|"active", "reason_code": "D-DRF",
#        "at": 1764800000, "by": "pathmon"|"control:<관리자 참조값>", "policy_version": "p-...",
#        "sig": {"key_id", "value"}  (active 일 때만 필요)}


def read_status(path: Path) -> list[dict]:
    if not path.exists():
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("status_version") not in (STATUS_VERSION, *LEGACY_STATUS_VERSIONS) or not isinstance(doc.get("entries"), list):
        raise PolicyError("목적지 상태 파일 형식 오류")
    return doc["entries"]


def append_status(
    path: Path,
    *,
    dest_id: str,
    status: str,
    reason_code: str,
    actor: str,
    policy_version: str,
    signer: SigningKey | None = None,
    clock=time.time,
    still_held=None,
) -> dict:
    """목적지 상태 갱신 함수 경계(pathmon·control 이 부른다). 정지는 서명 없이, 재개는 정책 서명 키로.
    still_held 를 주면 교체 직전에 잠금을 아직 가졌는지 확인하고, 회수당했으면 쓰지 않는다(LockLost, R1-L7)."""
    if status not in ("suspended", "active"):
        raise PolicyError("status 는 suspended 또는 active")
    if status == "active" and signer is None:
        raise PolicyError("재개에는 정책 서명 키의 서명이 필요하다")
    entries = read_status(path)
    entry = {
        "typ": STATUS_TYP,
        "seq": len(entries) + 1,
        "dest_id": dest_id,
        "status": status,
        "reason_code": reason_code,
        "at": int(clock()),
        "by": actor,
        "policy_version": policy_version,
    }
    if signer is not None:
        entry = sign_object(signer, entry)
    entries.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"status_version": STATUS_VERSION, "entries": entries}, ensure_ascii=False, indent=1).encode("utf-8")
    atomic_write(path, data, still_held=still_held)  # 임시 파일 + fsync + os.replace
    return entry


def effective_status(bundle: PolicyBundle, entries: list[dict], ring: KeyRing) -> dict[str, str]:
    """정책 묶음 상태 위에 상태 파일을 차례로 적용한다. 서명 없는 재개, 다른 정책 판의 항목은 무시한다."""
    status = {dest_id: d.status for dest_id, d in bundle.destinations.items()}
    for e in entries:
        dest_id = e.get("dest_id")
        if dest_id not in status or e.get("policy_version") != bundle.policy_version:
            continue
        if e.get("status") == "suspended":
            status[dest_id] = "suspended"
        elif e.get("status") == "active" and e.get("typ") == STATUS_TYP and verify_object(ring, e):
            status[dest_id] = "active"
    return status
