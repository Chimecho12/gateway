"""등급 근거 엔진.

구성요소 본문을 기준집과 대조해 '이 내용이 최소 어느 등급인가'의 근거를 만든다.
- 결정 규칙: 모든 구성요소(자료·이전 대화 포함)에 적용. 등급을 올릴 수만 있다.
- 경보 규칙: 자유 입력과 슬롯에만 적용. 목적지 상한을 넘는 경보는 보류(B-HLD)를 일으킨다.
근거에는 일치한 원문 대신 HMAC 값과 법적 연결 사슬을 남긴다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.common.canonical import hmac_hex
from backend.common.grade import Grade
from backend.gateway.grading.resolver import ResolvedComponent

from .baseline import Baseline
from .rules import DECISIVE, find_hits

ADVISORY_KINDS = {"free_text", "slot"}


@dataclass(frozen=True)
class Evidence:
    rule_id: str
    title: str
    cid: str
    kind: str
    grade: Grade
    strength: str
    tier: str
    legal_chain: tuple[str, ...]
    ho: int | None
    span_digest: str

    def to_record(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "cid": self.cid,
            "grade": str(self.grade),
            "strength": self.strength,
            "tier": self.tier,
            "legal_chain": list(self.legal_chain),
            "ho": self.ho,
            "span_digest": self.span_digest,
        }


@dataclass
class EvidenceResult:
    items: list[Evidence] = field(default_factory=list)
    decisive_floor: dict[str, Grade] = field(default_factory=dict)
    advisory_floor: dict[str, Grade] = field(default_factory=dict)


class EvidenceEngine:
    def __init__(self, baseline: Baseline, key: bytes) -> None:
        self.baseline = baseline
        self._key = key

    @staticmethod
    def _texts(comp: ResolvedComponent) -> list[str]:
        p = comp.part
        if comp.kind == "history":
            return [p.history_user, p.history_assistant]
        return [p.content] if p.content else []

    def evaluate(self, components: list[ResolvedComponent]) -> EvidenceResult:
        result = EvidenceResult()
        for comp in components:
            for rule in self.baseline.rules:
                if rule.strength != DECISIVE and comp.kind not in ADVISORY_KINDS:
                    continue
                for text in self._texts(comp):
                    for hit in find_hits(rule.spec, text):
                        ev = Evidence(
                            rule_id=rule.spec.rule_id,
                            title=rule.spec.title,
                            cid=comp.cid,
                            kind=comp.kind,
                            grade=hit.grade,
                            strength=rule.strength,
                            tier=rule.spec.tier,
                            legal_chain=rule.spec.legal_chain,
                            ho=hit.ho,
                            span_digest=hmac_hex(self._key, hit.matched.encode("utf-8")),
                        )
                        result.items.append(ev)
                        floors = result.decisive_floor if rule.strength == DECISIVE else result.advisory_floor
                        floors[comp.cid] = max(floors.get(comp.cid, Grade.O), hit.grade)
        return result
