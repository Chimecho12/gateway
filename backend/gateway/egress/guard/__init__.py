"""송신 경로 검사(TransportGuard, FR-ENC-10, IF-API-11).

egress 가 보내기 직전에 check 를 부른다. 결과가 None(PASS)이면 보내고, 코드면 보내지 않는다.
모듈 오류·시간 초과·이상한 반환값이면 보내지 않는다(guarded_check 가 B-ERR 로 바꾼다, 실패 시 차단).

  check(ctx, key_config_sha256, policy) -> None | "B-PTH" | "B-KEY" | "B-IDN"
    ctx: {"dest_id", "transport"("plain"|"ohttp-only"|"ohttp"), "relay_id", "key_id", "headers": [이름...],
          "experiments"?: 정책 묶음 experiments 칸}
    key_config_sha256: 송신부가 가진 OHTTP 키 설정의 SHA-256(없으면 None)
    policy: 정책 묶음 transport 칸(dict)

검사(순서대로, 처음 나온 코드를 돌려준다)
  path  PlaintextDowngradeCheck  B-PTH  transport.mode = ohttp_required 인데 평문(PC01),
                                        실험 정책 없이 OHTTP 단독, 승인 목록 밖 릴레이, 알 수 없는 경로
  key   KeyPinCheck              B-KEY  12/7 뒤 본구현 자리. 정책 key_pins 와 키 설정 해시·key_id 대조
  idn   IdentityHygieneCheck     B-IDN  12/7 뒤 본구현 자리. 캡슐 안 헤더에 기관 식별 이름이 있으면 막음
기본으로 켜는 검사는 path 하나다. N2SF_GUARD_CHECKS=path,key,idn 으로 늘린다.
평문 허용은 정책 묶음 transport.mode = plain_allowed(실험 정책)일 때만이며, core 가 판정 기록 단계 메모에 남긴다.
"""
from __future__ import annotations

import asyncio
import os
from typing import Protocol

CODES = ("B-PTH", "B-KEY", "B-IDN")
TRANSPORTS = ("plain", "ohttp-only", "ohttp")
IDENTIFYING_HEADERS = ("authorization", "cookie", "x-n2sf-terminal-id", "x-forwarded-for", "forwarded", "x-real-ip", "x-api-key", "user-agent")


class TransportGuard(Protocol):
    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None: ...


class PassThroughGuard:
    """검사 없음(시험에서 비교용)."""

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        return None


class PlaintextDowngradeCheck:
    name = "path"

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        transport = ctx.get("transport")
        if transport not in TRANSPORTS:
            return "B-PTH"
        if transport == "plain" and policy.get("mode") != "plain_allowed":
            return "B-PTH"  # ohttp_required 또는 알 수 없는 모드면 평문을 막는다(PC01)
        experiments = ctx.get("experiments")
        if transport == "ohttp-only" and isinstance(experiments, dict) and not experiments.get("ohttp_only", False):
            return "B-PTH"
        relays = [r.get("relay_id") for r in policy.get("relays", []) if isinstance(r, dict)]
        if relays and ctx.get("relay_id") not in relays:
            return "B-PTH"
        return None


class KeyPinCheck:
    name = "key"

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        if ctx.get("transport") == "plain":
            return None
        pins = [p for p in policy.get("key_pins", []) if isinstance(p, dict) and p.get("dest_id") == ctx.get("dest_id")]
        if not pins:
            return None
        pin = pins[0]
        if key_config_sha256 is None or pin.get("config_sha256") != key_config_sha256 or pin.get("key_id") != ctx.get("key_id"):
            return "B-KEY"
        return None


class IdentityHygieneCheck:
    name = "idn"

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        names = {str(h).lower() for h in ctx.get("headers", [])}
        return "B-IDN" if names & set(IDENTIFYING_HEADERS) else None


CHECKS = {"path": PlaintextDowngradeCheck, "key": KeyPinCheck, "idn": IdentityHygieneCheck}


class CompositeGuard:
    def __init__(self, checks: list | None = None) -> None:
        self.checks = checks if checks is not None else [PlaintextDowngradeCheck()]

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.checks]

    def check(self, ctx: dict, key_config_sha256: str | None, policy: dict) -> str | None:
        for c in self.checks:
            code = c.check(ctx, key_config_sha256, policy)
            if code is not None:
                return code
        return None


def from_env(value: str | None = None) -> CompositeGuard:
    raw = value if value is not None else os.environ.get("N2SF_GUARD_CHECKS", "path")
    names = [n.strip() for n in raw.split(",") if n.strip()]
    unknown = [n for n in names if n not in CHECKS]
    if unknown:
        raise ValueError(f"알 수 없는 검사: {unknown}")
    return CompositeGuard([CHECKS[n]() for n in names])


async def guarded_check(guard: TransportGuard, ctx: dict, key_config_sha256: str | None, policy: dict, timeout: float = 1.0) -> str | None:
    """검사 결과. 예외·시간 초과·정의 밖 반환값이면 B-ERR(보내지 않는다)."""
    try:
        code = await asyncio.wait_for(asyncio.to_thread(guard.check, ctx, key_config_sha256, policy), timeout)
    except Exception:
        return "B-ERR"
    if code is None or code in CODES:
        return code
    return "B-ERR"
