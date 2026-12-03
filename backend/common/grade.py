"""C/S/O 등급 격자.

국가 사이버보안 기본지침 제2조의 기밀(C)·민감(S)·공개(O) 정의를 따른다.
등급은 O < S < C 순서를 가지며, 요청 전체 등급은 구성요소 등급의 최댓값이다(R1).
"""
from __future__ import annotations

from enum import IntEnum
from typing import Iterable


class Grade(IntEnum):
    O = 1  # 공개등급
    S = 2  # 민감등급
    C = 3  # 기밀등급

    @classmethod
    def parse(cls, value: str) -> "Grade":
        try:
            return cls[value]
        except KeyError as exc:
            raise ValueError(f"알 수 없는 등급: {value!r}") from exc

    def __str__(self) -> str:
        return self.name


# 등급을 정할 주체가 없는 내용에 적용하는 기본 등급(R2: 미확정이면 S)
UNRESOLVED_DEFAULT = Grade.S


def highest(grades: Iterable[Grade]) -> Grade:
    """등급 목록의 최댓값. 빈 목록은 허용하지 않는다."""
    items = list(grades)
    if not items:
        raise ValueError("빈 등급 목록")
    return max(items)
