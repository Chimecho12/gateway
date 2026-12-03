"""노드 추론 전 사전 확인.

OHTTP 캡슐을 푼 직후, 모델에 넘기기 전에 실행한다(TEE 안).
확인서가 없거나 맞지 않는 요청은 처리하지 않으므로, 게이트웨이를 거치지 않은 요청(검사 우회)을
목적지에서 막는다. 재전송 거부는 RFC 9458 6.5절에 따라 서버 측 책임으로 여기서 처리한다.
노드는 backend.common 에만 의존한다(분석서 3.1.1).
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from backend.common.binding import body_digest, grade_of
from backend.common.grade import Grade
from backend.common.signing import KeyRing, verify_object


@dataclass(frozen=True)
class PrecheckResult:
    ok: bool
    code: str


class NodePrecheck:
    def __init__(self, dest_id: str, grade_ceiling: Grade, gateway_keys: KeyRing, clock: Callable[[], float] = time.time) -> None:
        self._dest_id = dest_id
        self._ceiling = grade_ceiling
        self._gateway_keys = gateway_keys
        self._clock = clock
        self._seen_nonces: dict[str, int] = {}

    def check(self, cert: dict, salt_hex: str, body: dict) -> PrecheckResult:
        if not isinstance(cert, dict) or not verify_object(self._gateway_keys, cert):
            return PrecheckResult(False, "N-SIG")
        if cert.get("dest_id") != self._dest_id:
            return PrecheckResult(False, "N-DST")
        if grade_of(cert) > self._ceiling:
            return PrecheckResult(False, "N-GRD")
        now = int(self._clock())
        if now > cert["expires_at"]:
            return PrecheckResult(False, "N-EXP")
        if cert["nonce"] in self._seen_nonces:
            return PrecheckResult(False, "N-RPL")
        if body_digest(salt_hex, body) != cert["body_digest"]:
            return PrecheckResult(False, "N-DIG")
        self._seen_nonces[cert["nonce"]] = cert["expires_at"]
        self._evict(now)
        return PrecheckResult(True, "N-OK")

    def _evict(self, now: int) -> None:
        # 만료된 번호는 N-EXP로 어차피 거부되므로 보관하지 않는다.
        for nonce in [n for n, exp in self._seen_nonces.items() if exp < now]:
            del self._seen_nonces[nonce]
