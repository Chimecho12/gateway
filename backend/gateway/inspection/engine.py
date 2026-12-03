"""검사 실행기(위험 요청 축).

등급 판단은 등급 근거 기준집(evidence)이 맡고, 이 실행기는 위험 요청만 본다.
- 위험 요청: 모든 구성요소를 검사한다. 등록 자료에 숨은 간접 지시도 막기 위해서다.
- 다른 분류의 검사기(기관 AI-DLP 등)를 끼우면 자유 입력과 슬롯만 검사하고,
  등록 자료는 inspect_registered_docs를 켤 때만 검사한다(분류자 결정 존중).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.common.canonical import hash_obj
from backend.gateway.grading.resolver import ResolvedComponent

from .base import PII, RISKY, SENSITIVE, Finding, Inspector


@dataclass
class InspectionResult:
    findings: list[Finding] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)
    engines: list[str] = field(default_factory=list)

    def digest(self) -> str:
        return hash_obj([[f.inspector, f.rule_id, f.cid, f.span_digest] for f in self.findings])


class InspectionEngine:
    def __init__(self, inspectors: list[Inspector], key: bytes, inspect_registered_docs: bool = False) -> None:
        self._inspectors = inspectors
        self._key = key
        self._inspect_docs = inspect_registered_docs

    def _targets(self, comp: ResolvedComponent, category: str) -> list[str]:
        p = comp.part
        texts = [p.content] if p.content else []
        if comp.kind == "history":
            texts = [p.history_user, p.history_assistant]
        if category == RISKY:
            return texts
        if comp.kind in ("free_text", "slot"):
            return texts
        if comp.kind in ("document", "rag_chunk") and self._inspect_docs:
            return texts
        return []

    def run(self, components: list[ResolvedComponent]) -> InspectionResult:
        result = InspectionResult(engines=[i.name for i in self._inspectors])
        for comp in components:
            for inspector in self._inspectors:
                for text in self._targets(comp, inspector.category):
                    result.findings.extend(inspector.inspect(comp.cid, text, self._key))
        categories = {f.category for f in result.findings}
        if RISKY in categories:
            result.codes.append("B-RSK")
        if categories & {PII, SENSITIVE}:
            result.codes.append("B-HLD")
        return result
