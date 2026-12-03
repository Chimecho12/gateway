"""노드 처리 증거.

노드는 '어느 확인서의 요청을 받아, 어떤 본문을 처리하고, 어떤 응답을 냈는가'를 자기 키로 서명한다.
게이트웨이는 이 증거를 확인서와 맞대어 본 뒤에만 응답을 업무망으로 들인다.
"""
from __future__ import annotations

import time

from backend.common.canonical import hash_text
from backend.common.signing import SigningKey, sign_object
from backend.gateway.certificate.builder import certificate_hash


def build_evidence(key: SigningKey, cert: dict, response_text: str, model_id: str) -> dict:
    return sign_object(
        key,
        {
            "evidence_version": "1",
            "node_key_id": key.key_id,
            "cert_hash": certificate_hash(cert),
            "request_digest": cert["body_digest"],
            "response_sha256": hash_text(response_text),
            "model_id": model_id,
            "served_at": int(time.time()),
        },
    )
