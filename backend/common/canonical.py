"""정규화 JSON과 해시.

canonical_json은 키 정렬·공백 제거·UTF-8 고정 직렬화다.
운영 구현에서는 RFC 8785(JCS) 라이브러리로 교체한다. 두 방식은 부동소수점 표기만 다르므로,
게이트웨이와 노드가 같은 함수를 쓰는 한 해시 결과가 일치한다.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def canonical_json(obj: Any) -> bytes:
    return json.dumps(
        obj,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_obj(obj: Any) -> str:
    return sha256_hex(canonical_json(obj))


def hash_text(text: str) -> str:
    return sha256_hex(text.encode("utf-8"))


def hmac_hex(key: bytes, data: bytes) -> str:
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def derive_key(master: bytes, label: str) -> bytes:
    """용도별 키 분리. 문장 색인·세션·검사·확인서 salt가 같은 키를 직접 쓰지 않게 한다."""
    return hmac.new(master, ("n2sf-gateway/" + label).encode("utf-8"), hashlib.sha256).digest()


def salted_digest(salt_hex: str, data: bytes) -> str:
    """SHA-256(salt || data). 짧은 본문을 해시로 추측하지 못하게 기관 키 기반 salt를 섞는다."""
    return sha256_hex(bytes.fromhex(salt_hex) + data)
