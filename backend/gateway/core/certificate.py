"""내부 확인서(FR-CRT-01, DR-SCH-03, cert_version 3) 및 외부 노드용 최소 확인서.

dlp-svc 가 PASS 를 낸 요청에만 발급하고 기관 확인서 키로 서명한다(서명 대상은 sig 를 뺀 객체의 JCS).
사용자 sub·단말 ID·요청 ID 는 기관 HMAC 참조값만 담는다. 발급한 확인서는 경계 VM 저장소에 보관한다.

외부 노드에는 목적지·등급·시한·본문 결속만 담아 별도 경계 키로 서명한 확인서를 보낸다.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Callable

from backend.common.binding import body_digest, certificate_hash
from backend.common.grade import Grade
from backend.common.policy import Destination
from backend.common.refs import InstitutionRefs
from backend.common.schema import check as schema_check
from backend.common.signing import SigningKey, sign_object

CERT_VERSION = "3"
EXTERNAL_FIELDS = ("nonce", "issued_at", "expires_at", "dest_id", "grade_ceiling", "aggregate_grade", "body_digest")


@dataclass(frozen=True)
class IssuedCertificate:
    cert: dict
    cert_hash: str
    salt_hex: str


@dataclass(frozen=True)
class CertificateInput:
    request_id: str
    request_ref: str
    user_ref: str
    terminal_ref: str
    destination: Destination
    aggregate_grade: Grade
    labels: list[dict]
    dlp: dict  # engine_id, contract_version, verdict, findings_digest, statement_digest
    device_posture_hash: str
    scope_version: str
    policy_version: str
    session: dict
    template: dict
    manifest_hash: str
    outbound_body: dict
    registry_snapshot: str
    catalog_hash: str


class CertificateIssuer:
    def __init__(self, signing_key: SigningKey, refs: InstitutionRefs, *, boundary_key: SigningKey, ttl_seconds: int = 120, clock: Callable[[], float] = time.time) -> None:
        self._key = signing_key
        self._boundary_key = boundary_key
        self._refs = refs
        self._ttl = ttl_seconds
        self._clock = clock

    @property
    def key_id(self) -> str:
        return self._key.key_id

    def salt_for(self, request_id: str) -> str:
        return self._refs.body_salt(request_id)

    def for_external_node(self, issued: IssuedCertificate) -> dict:
        cert = sign_object(self._boundary_key, {"xcert_version": "1", **{k: issued.cert[k] for k in EXTERNAL_FIELDS}})
        schema_check("external_certificate", cert)
        return cert

    def issue(self, ci: CertificateInput) -> IssuedCertificate:
        now = int(self._clock())
        salt = self.salt_for(ci.request_id)
        cert = {
            "cert_version": CERT_VERSION,
            "request_ref": ci.request_ref,
            "user_ref": ci.user_ref,
            "terminal_ref": ci.terminal_ref,
            "nonce": secrets.token_hex(16),
            "issued_at": now,
            "expires_at": now + self._ttl,
            "dest_id": ci.destination.dest_id,
            "grade_ceiling": str(ci.destination.grade_ceiling),
            "aggregate_grade": str(ci.aggregate_grade),
            "labels": ci.labels,
            "dlp": ci.dlp,
            "device_posture_hash": ci.device_posture_hash,
            "scope_version": ci.scope_version,
            "policy_version": ci.policy_version,
            "session": ci.session,
            "template": ci.template,
            "manifest_hash": ci.manifest_hash,
            "body_digest": body_digest(salt, ci.outbound_body),
            "registry_snapshot": ci.registry_snapshot,
            "catalog_hash": ci.catalog_hash,
        }
        signed = sign_object(self._key, cert)
        schema_check("internal_certificate", signed)
        return IssuedCertificate(signed, certificate_hash(signed), salt)
