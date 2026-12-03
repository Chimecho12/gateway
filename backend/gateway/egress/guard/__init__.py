"""송신 경로 검사(TransportGuard, FR-ENC-10, IF-API-11) 경계.

egress 가 보내기 직전에 check 를 부른다. 결과가 None 이면 보내고, 코드면 보내지 않는다.
모듈 오류나 무응답이면 보내지 않는다(호출자가 B-ERR 로 막는다).
구현(B-PTH: ohttp_required 인데 평문, B-KEY: 키 설정 고정값 불일치, B-IDN: 기관 식별 필드 유출)은
w2-dev-b 몫이다. 이 단계의 기본 구현은 아무것도 막지 않는다.

  check(ctx, key_config_sha256, policy) -> None | "B-PTH" | "B-KEY" | "B-IDN"
    ctx: {"dest_id", "transport"("plain"|"ohttp-only"|"ohttp"), "relay_id", "key_id", "headers": [이름...]}
    key_config_sha256: 송신부가 가진 OHTTP 키 설정의 SHA-256(없으면 None)
    policy: 정책 묶음 transport 칸(dict)
"""
from __future__ import annotations

from typing import Protocol


class TransportGuard(Protocol):
    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None: ...


class PassThroughGuard:
    """기본 구현(경로 검사 없음). w2-dev-b 가 같은 인터페이스로 바꾼다."""

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        return None
