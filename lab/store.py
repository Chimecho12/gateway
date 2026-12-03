"""영역별 상태 폴더 읽기·쓰기 도구."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.common.signing import KeyRing, SigningKey, VerifyKey


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def load_signing_key(path: Path) -> SigningKey:
    return SigningKey.from_record(read_json(path))


def load_ring(path: Path) -> KeyRing:
    return KeyRing([VerifyKey.from_record(r) for r in read_json(path)])
