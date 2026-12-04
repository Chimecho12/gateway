"""저장 시 암호화(R1-M13, R2-M7): 판정 기록·내부 확인서·c_salt 보관 줄을 AES-256-GCM 으로 봉인한다.

암호는 cryptography 의 AESGCM 만 쓴다(자체 암호 없음). 줄마다 96비트 무작위 nonce, 연관 데이터(AAD)는
"n2sf-store:2:<종류>:<키 ID>" 라서 다른 파일·다른 키의 줄로 바꿔 끼우면 열리지 않는다.
  봉인한 줄(판 2): {"store_version": "2", "kid": "STORE-01", "n": base64(nonce), "c": base64(암호문+태그)}
  평문 줄(판 1)  : 이전 판이 쓴 JSON 객체 그대로. 읽기만 하고 새로 쓰지 않는다.
열쇠는 provision 이 core 상태 폴더 keys/store_key.json 에만 만든다. 운영에서 호스트 암호화 볼륨(gocryptfs 등)을
S_STORE 에 붙이는 것은 그대로 권장한다(이중 보호).
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

STORE_VERSION = "2"
KEY_FILE = "store_key.json"
DEFAULT_KID = "STORE-01"


class SealedError(Exception):
    """열쇠가 없거나 맞지 않거나 줄이 바뀌었다."""


@dataclass(frozen=True)
class StoreKey:
    kid: str
    key: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if len(self.key) != 32:
            raise ValueError("저장소 열쇠는 32바이트(AES-256)여야 한다")

    @classmethod
    def generate(cls, kid: str = DEFAULT_KID) -> "StoreKey":
        return cls(kid, AESGCM.generate_key(bit_length=256))

    @classmethod
    def from_record(cls, record: dict) -> "StoreKey":
        return cls(record["kid"], base64.b64decode(record["key"], validate=True))

    def to_record(self) -> dict:
        return {"kid": self.kid, "alg": "A256GCM", "key": base64.b64encode(self.key).decode("ascii")}


def _aad(kind: str, kid: str) -> bytes:
    return f"n2sf-store:{STORE_VERSION}:{kind}:{kid}".encode("utf-8")


def seal(key: StoreKey, kind: str, obj: dict) -> dict:
    nonce = os.urandom(12)
    plain = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key.key).encrypt(nonce, plain, _aad(kind, key.kid))
    return {"store_version": STORE_VERSION, "kid": key.kid, "n": base64.b64encode(nonce).decode("ascii"), "c": base64.b64encode(ct).decode("ascii")}


def is_sealed(row: dict) -> bool:
    return row.get("store_version") == STORE_VERSION and "c" in row and "n" in row


def open_row(key: StoreKey | None, kind: str, row: dict) -> dict:
    """봉인한 줄이면 열고, 평문 판 1 줄이면 그대로 돌려준다. 열쇠가 없거나 맞지 않으면 SealedError."""
    if not is_sealed(row):
        return row
    if key is None or row.get("kid") != key.kid:
        raise SealedError("저장소 열쇠가 없거나 키 ID 가 다르다")
    try:
        plain = AESGCM(key.key).decrypt(base64.b64decode(row["n"], validate=True), base64.b64decode(row["c"], validate=True), _aad(kind, key.kid))
    except (InvalidTag, ValueError, TypeError) as exc:
        raise SealedError("봉인을 열 수 없다") from exc
    return json.loads(plain.decode("utf-8"))
