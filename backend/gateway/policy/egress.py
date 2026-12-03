"""반출 정책.

목적지마다 등급 상한을 둔다. 외부 상용 AI는 기본지침 제66조 ④에 따라 O만 받는다.
내부 S등급 AI 목적지는 세션 하한 시험용 가정이다(예: 기관 내부 LLM, 공통기반 S등급 서비스).
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.common.grade import Grade


@dataclass(frozen=True)
class Destination:
    dest_id: str
    grade_ceiling: Grade
    models: frozenset[str]
    node_key_id: str
    via_ohttp: bool
    description: str


class EgressPolicy:
    def __init__(self, destinations: list[Destination], version: str) -> None:
        self._by_model: dict[str, Destination] = {}
        for d in destinations:
            for m in d.models:
                self._by_model[m] = d
        self.version = version

    def destination_for(self, model: str) -> Destination | None:
        return self._by_model.get(model)

    def check(self, model: str, grade: Grade) -> tuple[Destination | None, list[str]]:
        dest = self.destination_for(model)
        if dest is None:
            return None, ["B-APV"]
        if grade > dest.grade_ceiling:
            return dest, ["B-GRD"]
        return dest, []
