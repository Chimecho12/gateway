"""확인서와 노드 처리 증거의 건별 대조(응답 반입 판정)."""
from __future__ import annotations

from backend.common.canonical import hash_text
from backend.common.signing import KeyRing, verify_object


def check_evidence(node_keys: KeyRing, evidence: object, cert: dict, cert_hash: str, response_text: str) -> tuple[bool, str]:
    if not isinstance(evidence, dict):
        return False, "처리 증거 없음"
    if not verify_object(node_keys, evidence):
        return False, "처리 증거 서명 불일치"
    if evidence.get("node_key_id") != cert["destination"]["node_key_id"]:
        return False, "지정 노드가 아닌 곳의 증거"
    if evidence.get("cert_hash") != cert_hash:
        return False, "다른 확인서에 대한 증거"
    if evidence.get("request_digest") != cert["body_digest"]:
        return False, "검사한 본문과 처리한 본문이 다름"
    if evidence.get("response_sha256") != hash_text(response_text):
        return False, "서명된 응답과 받은 응답이 다름"
    return True, "일치"
