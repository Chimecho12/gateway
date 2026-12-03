"""템플릿 카탈로그와 슬롯 타입 사전의 자료형.

템플릿과 슬롯 타입은 업무정보를 담지 않는 일반 지시·형식 값만 등록하므로 등급은 O로 고정된다.
등록은 카탈로그 관리자가 서명하며, 서명이 맞지 않는 항목은 적재 단계에서 거부한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from backend.common.grade import Grade

# 템플릿 자리표시자 문법: {{slot:이름}}, {{docs}}, {{free}}
PLACEHOLDER = re.compile(r"\{\{(slot:[a-z_][a-z0-9_]{0,31}|docs|free)\}\}")
ANY_BRACES = re.compile(r"\{\{[^{}]*\}\}")


@dataclass(frozen=True)
class SlotSpec:
    name: str
    type_id: str
    required: bool


@dataclass(frozen=True)
class TemplateEntry:
    template_id: str
    version: int
    system: str | None
    user: str
    slots: tuple[SlotSpec, ...]
    grade: Grade
    description: str
    entry_hash: str

    def slot_names(self) -> set[str]:
        return {spec.name for spec in self.slots}

    def uses(self, placeholder: str) -> bool:
        return ("{{" + placeholder + "}}") in self.user


@dataclass(frozen=True)
class SlotType:
    type_id: str
    kind: str  # enum | regex | int_range
    values: tuple[str, ...]
    pattern: str | None
    minimum: int | None
    maximum: int | None
    max_len: int
    grade: Grade
    entry_hash: str

    def validate(self, value: str) -> bool:
        if not isinstance(value, str) or len(value) > self.max_len:
            return False
        if self.kind == "enum":
            return value in self.values
        if self.kind == "regex":
            return self.pattern is not None and re.fullmatch(self.pattern, value) is not None
        if self.kind == "int_range":
            if not re.fullmatch(r"-?[0-9]{1,10}", value):
                return False
            number = int(value)
            return (self.minimum is None or number >= self.minimum) and (
                self.maximum is None or number <= self.maximum
            )
        return False
