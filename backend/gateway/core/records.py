"""판정 기록(FR-LOG-03~06)과 확인서 보관.

요청마다 판정 기록 v2(verdict_record.schema.json) 한 건을 경계 VM 저장소(감사 위치, compose 의 S_STORE)에
JSON Lines 로 덧붙이고, 발급한 내부 확인서도 같은 곳에 둔다. 기록에는 요청 원문, 탐지된 값,
사용자 sub·단말 ID·요청 ID 원값을 넣지 않는다(HMAC 참조값·해시·코드·등급·규칙 ID 만).
외부용 확인서의 커밋먼트를 여는 c_salt(FR-CRT-05)는 내부 확인서 보관소의 별도 파일(commitment_salts.jsonl,
{cert_hash, c_salt})에만 둔다. 판정 기록·읽기 API·텔레메트리에는 넣지 않는다.
읽기 API(core GET /v1/verdicts, /v1/verdicts/{request_ref})는 판정 기록 파일만 읽는다.
"""
from __future__ import annotations

import json
import threading
from collections import deque
from pathlib import Path

from backend.common.canonical import hash_obj
from backend.common.schema import check as schema_check

VERDICTS_FILE = "audit.jsonl"  # 이전 판과 같은 파일 이름(가이드의 감사 기록 확인 명령 호환)
CERTIFICATES_FILE = "certificates.jsonl"
COMMITMENT_SALTS_FILE = "commitment_salts.jsonl"
MAX_LIST = 200


class VerdictStore:
    def __init__(self, directory: Path | None = None, keep_in_memory: int = 1000) -> None:
        self._dir = directory
        self._lock = threading.Lock()
        self._memory: deque[dict] = deque(maxlen=keep_in_memory)
        self._certs: deque[dict] = deque(maxlen=keep_in_memory)
        if directory is not None:
            directory.mkdir(parents=True, exist_ok=True)

    def _append(self, name: str, obj: dict) -> None:
        if self._dir is None:
            return
        with (self._dir / name).open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")

    def append(self, record: dict) -> None:
        schema_check("verdict_record", record)
        with self._lock:
            self._memory.append(record)
            self._append(VERDICTS_FILE, record)

    def store_certificate(self, cert: dict, c_salt_hex: str | None = None) -> None:
        with self._lock:
            self._certs.append(cert)
            self._append(CERTIFICATES_FILE, cert)
            if c_salt_hex is not None:
                self._append(COMMITMENT_SALTS_FILE, {"cert_hash": hash_obj(cert), "c_salt": c_salt_hex})

    def _all(self) -> list[dict]:
        if self._dir is None:
            return list(self._memory)
        path = self._dir / VERDICTS_FILE
        if not path.exists():
            return []
        with self._lock:
            lines = path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def query(
        self,
        *,
        limit: int = 50,
        action: str | None = None,
        code: str | None = None,
        dest_id: str | None = None,
        path_mode: str | None = None,
        since: float | None = None,
    ) -> list[dict]:
        """최신 순. 조건은 모두 같음 비교(code 는 codes 에 포함)."""
        out = []
        for r in reversed(self._all()):
            if action and r["action"] != action:
                continue
            if code and code not in r["codes"]:
                continue
            if dest_id and r["dest_id"] != dest_id:
                continue
            if path_mode and r["path_mode"] != path_mode:
                continue
            if since is not None and r["ts"] < since:
                continue
            out.append(r)
            if len(out) >= max(1, min(limit, MAX_LIST)):
                break
        return out

    def get(self, request_ref: str) -> dict | None:
        return next((r for r in reversed(self._all()) if r["request_ref"] == request_ref), None)

    def certificates(self) -> list[dict]:
        return list(self._certs)
