"""문자열 정규화.

전송 본문용 정규화와 문장 대조용 정규화를 분리한다.
전송 본문은 의미를 바꾸지 않는 범위(NFC, 줄바꿈)만 고치고,
대조용은 공백 차이를 무시하도록 더 강하게 정규화한다.
"""
from __future__ import annotations

import re
import unicodedata

_NEWLINES = re.compile(r"\r\n?")
_WHITESPACE = re.compile(r"\s+")


def normalize_content(text: str) -> str:
    """전송 본문 정규화: 유니코드 NFC, 줄바꿈을 LF로 통일."""
    return _NEWLINES.sub("\n", unicodedata.normalize("NFC", text))


def normalize_for_matching(text: str) -> str:
    """문장 대조용 정규화: NFC, 연속 공백을 한 칸으로, 앞뒤 공백 제거."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", text)).strip()
