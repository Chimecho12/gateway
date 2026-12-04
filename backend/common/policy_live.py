"""운영 중 정책 갱신(FR-OPS-04, FR-PTH-05·06).

  BundleWatcher         서명된 정책 묶음 파일을 수정 시각으로 보고 다시 읽는다. 서명이 맞지 않으면 이전 묶음을 그대로 쓴다
                        (E06 과 같은 원칙: 검증되지 않은 정책은 적용하지 않는다). 파일이 없으면 기동 때 묶음을 쓴다.
  append_status_locked  상태 파일(정지·재개 기록) 갱신을 잠금 파일로 한 번에 하나씩 한다(pathmon·control 이 함께 쓴다).
                        잠금은 backend.common.filelock(소유 토큰·fsync). 오래 놓지 않은 잠금은 회수하되, 회수당한 쪽은
                        교체 직전에 소유를 다시 확인하고 쓰지 않는다(R1-L7).
실험 정책 판(ohttp_required, ohttp_only 등)은 lab/tools/policy.py 가 정책 서명 키로 서명해 N2SF_POLICY_LIVE_DIR 에 쓴다.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .filelock import locked
from .policy import PolicyBundle, append_status, load_bundle
from .signing import KeyRing

log = logging.getLogger("n2sf.policy")
BUNDLE_FILE = "policy_bundle.json"
STATUS_FILE = "policy_status.json"


def _stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return st.st_mtime_ns, st.st_size


class BundleWatcher:
    def __init__(self, path: Path | None, ring: KeyRing, fallback: PolicyBundle) -> None:
        self.path = path
        self.ring = ring
        self.fallback = fallback
        self.rejected = 0
        self._stat: tuple[int, int] | None = None
        self._bundle = fallback

    def current(self) -> PolicyBundle:
        if self.path is None:
            return self.fallback
        stat = _stat(self.path)
        if stat != self._stat:
            self._stat = stat
            if stat is None:
                self._bundle = self.fallback
            else:
                try:
                    self._bundle = load_bundle(json.loads(self.path.read_text(encoding="utf-8")), self.ring)
                except Exception:
                    self.rejected += 1
                    log.warning("정책 묶음 검증 실패: 이전 정책을 유지한다")
        return self._bundle


STATUS_LOCK_STALE = 10.0  # 이보다 오래 놓지 않은 잠금은 회수한다(회수당한 쓰기는 버려진다)


def append_status_locked(path: Path, *, stale: float = STATUS_LOCK_STALE, **kw) -> dict:
    with locked(path, timeout=5.0, stale=stale) as lock:
        return append_status(path, still_held=lock.still_held, **kw)
