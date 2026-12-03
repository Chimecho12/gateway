"""검사 확인서 발급.

확인서는 '무엇을, 어떤 등급으로, 누구 근거로 판정해 어디로 보냈는가'를 서명으로 묶는다.
노드는 처리 증거에 확인서 해시를 넣어 서명하므로, 등급 매핑이 실제 처리까지 이어진다.
본문 해시는 기관 키 HMAC으로 만든 salt를 섞는다(요구사항 정의서 결합 규칙).
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Callable

from backend.common.canonical import canonical_json, hash_obj, hmac_hex, salted_digest
from backend.common.grade import Grade
from backend.common.signing import SigningKey, sign_object
from backend.gateway.grading.resolver import Resolution
from backend.gateway.inspection.engine import InspectionResult
from backend.gateway.policy.egress import Destination

CERT_VERSION = "1"


@dataclass(frozen=True)
class IssuedCertificate:
    cert: dict
    cert_hash: str
    salt_hex: str


def body_digest(salt_hex: str, body: dict) -> str:
    return salted_digest(salt_hex, canonical_json(body))


def certificate_hash(cert: dict) -> str:
    return hash_obj(cert)


class CertificateIssuer:
    def __init__(self, signing_key: SigningKey, inst_key: bytes, ttl_seconds: int = 120, clock: Callable[[], float] = time.time) -> None:
        self._key = signing_key
        self._inst_key = inst_key
        self._ttl = ttl_seconds
        self._clock = clock

    def salt_for(self, request_id: str) -> str:
        return hmac_hex(self._inst_key, request_id.encode("utf-8"))

    def issue(
        self,
        *,
        manifest: dict,
        manifest_hash: str,
        session_key: str,
        prev_cert_hash: str | None,
        resolution: Resolution,
        outbound_body: dict,
        registry_snapshot: str,
        catalog_hash: str,
        inspection: InspectionResult,
        policy_version: str,
        destination: Destination,
        evidence: dict | None = None,
    ) -> IssuedCertificate:
        now = int(self._clock())
        salt = self.salt_for(manifest["request_id"])
        template = resolution.template
        assert template is not None
        floor_after = max(resolution.session_floor, resolution.aggregate)
        cert = {
            "cert_version": CERT_VERSION,
            "request_id": manifest["request_id"],
            "nonce": secrets.token_hex(16),
            "issued_at": now,
            "expires_at": now + self._ttl,
            "session": {
                "session_key": session_key,
                "prev_cert_hash": prev_cert_hash,
                "floor_before": str(resolution.session_floor),
                "floor_after": str(floor_after),
            },
            "template": {"template_id": template.template_id, "version": template.version, "entry_hash": template.entry_hash},
            "components": [
                {"cid": c.cid, "kind": c.kind, "grade": str(c.grade), "basis_kind": c.basis_kind, "basis_hash": c.basis_hash()}
                for c in resolution.components
            ],
            "aggregate_grade": str(resolution.aggregate),
            "manifest_hash": manifest_hash,
            "body_digest": body_digest(salt, outbound_body),
            "registry_snapshot": registry_snapshot,
            "catalog_hash": catalog_hash,
            "inspection": {"engines": inspection.engines, "findings_digest": inspection.digest()},
            "evidence": evidence or {},
            "policy_version": policy_version,
            "destination": {"dest_id": destination.dest_id, "grade_ceiling": str(destination.grade_ceiling), "node_key_id": destination.node_key_id},
            "verdict": "PASS",
        }
        signed = sign_object(self._key, cert)
        return IssuedCertificate(signed, certificate_hash(signed), salt)


def grade_of(cert: dict) -> Grade:
    return Grade.parse(cert["aggregate_grade"])
