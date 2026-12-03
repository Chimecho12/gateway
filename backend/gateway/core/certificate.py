"""내부 확인서(FR-CRT-01, DR-SCH-03, cert_version 2).

dlp-svc 가 PASS 를 낸 요청에만 발급하고 기관 확인서 키로 서명한다(서명 대상은 sig 를 뺀 객체의 JCS).
사용자 sub·단말 ID·요청 ID 는 기관 HMAC 참조값만 담는다. 발급한 확인서는 경계 VM 저장소에 보관한다.

외부용 확인서(FR-CRT-03~06, xcert)는 12/7 뒤에 들어온다. 그때까지는 이 내부 확인서를 캡슐 안에 넣고,
반입 판정은 SentContext.from_certificate 로 '보낸 확인서'를 추상화해 대조한다(import_judge 참고).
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

CERT_VERSION = "2"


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
    def __init__(self, signing_key: SigningKey, refs: InstitutionRefs, ttl_seconds: int = 120, clock: Callable[[], float] = time.time) -> None:
        self._key = signing_key
        self._refs = refs
        self._ttl = ttl_seconds
        self._clock = clock

    @property
    def key_id(self) -> str:
        return self._key.key_id

    def salt_for(self, request_id: str) -> str:
        return self._refs.body_salt(request_id)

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
