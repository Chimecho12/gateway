"""시험 관측 기록(FR-PTH-10 수집 쪽, IF-NET-07).

relay·node 가 '자기가 본 것'을 같은 형식으로 각자의 기록 파일(JSONL)에 남긴다. 운영 데이터가 아니라
실험자 전용 자료이며, 호스트 수집기(lab/tools/collect_observations.py)가 읽어 관리망의 control 에 올린다.
경계 VM 과 외부 VM 사이에 새 경로를 만들지 않는다.

기록 v1(한 줄에 하나)
  obs_version "1", ts, observer(relay|node), observer_id, endpoint, path(ohttp|plain),
  src_addr(출발 주소), content_type, bytes, body_sha256, plaintext_visible,
  inst_fields_present, inst_fields(기관 식별에 쓰일 수 있는 필드의 '이름'만)
본문·필드 값은 남기지 않는다(해시와 이름만).
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque
from pathlib import Path

OBS_VERSION = "1"
BANNER = "실제 운영에서는 볼 수 없음"

# 캡슐 안에 있으면 기관을 드러낼 수 있는 확인서 필드(부록 9 조건 C3: 기관 서명, 세션 연쇄, 기관별 버전 값 등)
CERT_FIELDS = (
    ("sig", "key_id"),
    ("user_ref",),
    ("terminal_ref",),
    ("request_ref",),
    ("session", "session_key"),
    ("session", "prev_cert_hash"),
    ("policy_version",),
    ("scope_version",),
    ("registry_snapshot",),
    ("catalog_hash",),
    ("device_posture_hash",),
)
# 캡슐 안 요청 헤더 중 식별 정보가 될 수 있는 것(RFC 9458 6.1절)
HEADER_FIELDS = ("authorization", "cookie", "x-api-key", "n2sf-certificate", "n2sf-salt")


def inst_fields(cert: object, headers: list[str] | tuple[str, ...] = ()) -> list[str]:
    found: list[str] = []
    if isinstance(cert, dict):
        for path in CERT_FIELDS:
            node: object = cert
            for part in path:
                node = node.get(part) if isinstance(node, dict) else None
            if node not in (None, "", []):
                found.append("certificate." + ".".join(path))
    lowered = {h.lower() for h in headers}
    found += [f"header.{h}" for h in HEADER_FIELDS if h in lowered]
    return found


def record(
    *,
    observer: str,
    observer_id: str,
    endpoint: str,
    path: str,
    src_addr: str | None,
    content_type: str | None,
    data: bytes,
    plaintext_visible: bool,
    fields: list[str],
    clock=time.time,
) -> dict:
    return {
        "obs_version": OBS_VERSION,
        "ts": round(clock(), 3),
        "observer": observer,
        "observer_id": observer_id,
        "endpoint": endpoint,
        "path": path,
        "src_addr": src_addr,
        "content_type": content_type,
        "bytes": len(data),
        "body_sha256": hashlib.sha256(data).hexdigest(),
        "plaintext_visible": plaintext_visible,
        "inst_fields_present": bool(fields),
        "inst_fields": list(fields),
    }


class ObservationLog:
    """추가만 하는 JSONL 기록. path 가 없으면 메모리에만 둔다."""

    def __init__(self, path: Path | None, keep: int = 200) -> None:
        self.path = path
        self.recent: deque[dict] = deque(maxlen=keep)
        self._lock = threading.Lock()
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, rec: dict) -> None:
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self.recent.append(rec)
            if self.path is not None:
                with self.path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(line + "\n")


def read_records(path: Path, offset: int = 0) -> tuple[list[dict], int]:
    """offset(바이트) 뒤의 완결된 줄만 읽는다. (기록들, 다음 offset)."""
    if not path.exists():
        return [], offset
    with path.open("rb") as f:
        f.seek(offset)
        data = f.read()
    end = data.rfind(b"\n") + 1
    out = []
    for line in data[:end].splitlines():
        if line.strip():
            out.append(json.loads(line.decode("utf-8")))
    return out, offset + end
