"""판정 기록(FR-LOG-03~06)과 확인서 보관.

요청마다 판정 기록 v2(verdict_record.schema.json) 한 건을 경계 VM 저장소(감사 위치, compose 의 S_STORE)에
JSON Lines 로 덧붙이고, 발급한 내부 확인서도 같은 곳에 둔다. 기록에는 요청 원문, 탐지된 값,
사용자 sub·단말 ID·요청 ID 원값을 넣지 않는다(HMAC 참조값·해시·코드·등급·규칙 ID 만).
외부용 확인서의 커밋먼트를 여는 c_salt(FR-CRT-05)는 내부 확인서 보관소의 별도 파일(commitment_salts.jsonl,
{cert_hash, c_salt})에만 둔다. 판정 기록·읽기 API·텔레메트리에는 넣지 않는다.

저장 형식(저장소 판 2, R1-M13·R2-M5)
  - 모든 줄을 저장소 열쇠(core 상태 폴더 keys/store_key.json, AES-256-GCM)로 봉인한다(backend.common.sealed).
    이전 판이 쓴 평문 줄(판 1)은 읽기만 한다. 디스크에 쓰는 저장소는 열쇠 없이 만들지 않는다(기동 거부).
  - 파일이 ROTATE_BYTES 를 넘으면 audit-000001.jsonl 처럼 번호를 붙여 넘기고 새 audit.jsonl 에 이어 쓴다.
  - 기동 때 한 번 모든 조각을 읽어 메모리 색인(시각·참조값·처리·코드·목적지·경로·파일·위치)을 만든다.
    읽기 API(core GET /v1/verdicts, /v1/verdicts/{request_ref})는 색인으로 고른 줄만 위치로 읽어 연다.
"""
from __future__ import annotations

import json
import re
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from backend.common.canonical import hash_obj
from backend.common.schema import check as schema_check
from backend.common.sealed import StoreKey, open_row, seal

VERDICTS_FILE = "audit.jsonl"  # 이전 판과 같은 활성 파일 이름(가이드의 감사 기록 확인 명령 호환)
CERTIFICATES_FILE = "certificates.jsonl"
COMMITMENT_SALTS_FILE = "commitment_salts.jsonl"
KINDS = {VERDICTS_FILE: "verdict", CERTIFICATES_FILE: "certificate", COMMITMENT_SALTS_FILE: "commitment-salt"}
MAX_LIST = 200
ROTATE_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class IndexEntry:
    ts: float
    request_ref: str | None
    action: str
    codes: tuple[str, ...]
    dest_id: str | None
    path_mode: str | None
    segment: str
    offset: int
    length: int

    def matches(self, action: str | None, code: str | None, dest_id: str | None, path_mode: str | None, since: float | None) -> bool:
        return not ((action and self.action != action) or (code and code not in self.codes) or (dest_id and self.dest_id != dest_id)
                    or (path_mode and self.path_mode != path_mode) or (since is not None and self.ts < since))


def _entry(record: dict, segment: str, offset: int, length: int) -> IndexEntry:
    return IndexEntry(float(record["ts"]), record.get("request_ref"), record["action"], tuple(record.get("codes", [])),
                      record.get("dest_id"), record.get("path_mode"), segment, offset, length)


class VerdictStore:
    def __init__(self, directory: Path | None = None, key: StoreKey | None = None, keep_in_memory: int = 1000,
                 rotate_bytes: int = ROTATE_BYTES) -> None:
        if directory is not None and key is None:
            raise ValueError("디스크 저장소에는 저장소 열쇠가 필요하다(keys/store_key.json)")
        self._dir = directory
        self._key = key
        self._rotate = rotate_bytes
        self._lock = threading.Lock()
        self._memory: deque[dict] = deque(maxlen=keep_in_memory)
        self._certs: deque[dict] = deque(maxlen=keep_in_memory)
        self._index: list[IndexEntry] = []
        self._by_ref: dict[str, IndexEntry] = {}
        if directory is not None:
            directory.mkdir(parents=True, exist_ok=True)
            self._build_index()

    # 조각 파일 -----------------------------------------------------------------

    def _segments(self, name: str) -> list[Path]:
        assert self._dir is not None
        stem = name[: -len(".jsonl")]
        pattern = re.compile(rf"^{re.escape(stem)}-(\d{{6}})\.jsonl$")
        rotated = sorted((p for p in self._dir.iterdir() if pattern.match(p.name)), key=lambda p: p.name)
        active = self._dir / name
        return rotated + ([active] if active.exists() else [])

    def _rotate_if_needed(self, name: str) -> None:
        assert self._dir is not None
        active = self._dir / name
        if not active.exists() or active.stat().st_size < self._rotate:
            return
        stem = name[: -len(".jsonl")]
        number = len(self._segments(name))
        target = self._dir / f"{stem}-{number:06d}.jsonl"
        while target.exists():
            number += 1
            target = self._dir / f"{stem}-{number:06d}.jsonl"
        active.rename(target)
        if name == VERDICTS_FILE:
            self._index = [e if e.segment != name else IndexEntry(e.ts, e.request_ref, e.action, e.codes, e.dest_id, e.path_mode, target.name, e.offset, e.length)
                           for e in self._index]
            self._by_ref = {e.request_ref: e for e in self._index if e.request_ref}

    def _append(self, name: str, obj: dict) -> tuple[str, int, int] | None:
        if self._dir is None:
            return None
        assert self._key is not None
        self._rotate_if_needed(name)
        line = (json.dumps(seal(self._key, KINDS[name], obj), separators=(",", ":")) + "\n").encode("utf-8")
        path = self._dir / name
        with path.open("ab") as f:
            f.seek(0, 2)
            offset = f.tell()
            f.write(line)
        return name, offset, len(line)

    def _open(self, name: str, raw: bytes) -> dict:
        return open_row(self._key, KINDS[name], json.loads(raw.decode("utf-8")))

    def _build_index(self) -> None:
        for path in self._segments(VERDICTS_FILE):
            offset = 0
            with path.open("rb") as f:
                for raw in f:
                    if raw.strip():
                        try:
                            row = json.loads(raw.decode("utf-8"))
                        except (UnicodeDecodeError, ValueError):
                            offset += len(raw)
                            continue  # 쓰다 끊긴 마지막 줄. 열쇠가 틀리거나 변조된 줄은 SealedError 로 기동하지 않는다
                        record = open_row(self._key, KINDS[VERDICTS_FILE], row)
                        entry = _entry(record, path.name, offset, len(raw))
                        self._index.append(entry)
                        if entry.request_ref:
                            self._by_ref[entry.request_ref] = entry
                    offset += len(raw)

    def _read(self, entry: IndexEntry) -> dict:
        assert self._dir is not None
        with (self._dir / entry.segment).open("rb") as f:
            f.seek(entry.offset)
            return self._open(VERDICTS_FILE, f.read(entry.length))

    # 쓰기 ---------------------------------------------------------------------

    def append(self, record: dict) -> None:
        schema_check("verdict_record", record)
        with self._lock:
            if self._dir is None:
                self._memory.append(record)
                return
            where = self._append(VERDICTS_FILE, record)
            assert where is not None
            entry = _entry(record, *where)
            self._index.append(entry)
            if entry.request_ref:
                self._by_ref[entry.request_ref] = entry

    def store_certificate(self, cert: dict, c_salt_hex: str | None = None) -> None:
        with self._lock:
            self._certs.append(cert)
            self._append(CERTIFICATES_FILE, cert)
            if c_salt_hex is not None:
                self._append(COMMITMENT_SALTS_FILE, {"cert_hash": hash_obj(cert), "c_salt": c_salt_hex})

    # 읽기 ---------------------------------------------------------------------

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
        """최신 순. 조건은 모두 같음 비교(code 는 codes 에 포함). 디스크 저장소는 색인으로 고른 줄만 읽는다."""
        want = max(1, min(limit, MAX_LIST))
        if self._dir is None:
            with self._lock:
                rows = list(self._memory)
            out = [r for r in reversed(rows) if _entry(r, "", 0, 0).matches(action, code, dest_id, path_mode, since)]
            return out[:want]
        with self._lock:
            picked: list[IndexEntry] = []
            for e in reversed(self._index):
                if e.matches(action, code, dest_id, path_mode, since):
                    picked.append(e)
                    if len(picked) >= want:
                        break
            return [self._read(e) for e in picked]

    def get(self, request_ref: str) -> dict | None:
        if self._dir is None:
            with self._lock:
                return next((r for r in reversed(self._memory) if r["request_ref"] == request_ref), None)
        with self._lock:
            entry = self._by_ref.get(request_ref)
            return self._read(entry) if entry else None

    def rows(self, name: str) -> list[dict]:
        """보관 파일 하나(조각 포함)를 모두 열어 돌려준다. 감사 도구·시험용(읽기 API 는 쓰지 않는다)."""
        if self._dir is None:
            return list(self._memory) if name == VERDICTS_FILE else list(self._certs) if name == CERTIFICATES_FILE else []
        with self._lock:
            out = []
            for path in self._segments(name):
                with path.open("rb") as f:
                    out += [self._open(name, raw) for raw in f if raw.strip()]
            return out

    def certificates(self) -> list[dict]:
        return list(self._certs)

    def stats(self) -> dict:
        return {"indexed": len(self._index), "segments": len(self._segments(VERDICTS_FILE)) if self._dir else 0,
                "sealed": self._key.kid if self._key else None}
