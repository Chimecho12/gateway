"""core 가 쓰는 정책 상태(PolicyStore).

서명 검증을 마친 정책 묶음 위에 목적지 상태 파일(정지·재개 기록)을 겹쳐 현재 상태를 낸다.
core·pathmon·control 이 같은 상태 파일을 갱신한다. core 는 PC02 정지를 관제 전송 전에 기록한다.
요청마다 수정 시각을 보고 상태가 바뀌면 다시 읽는다. 승인 목록 밖이거나 정지된 목적지는 B-APV.
bundle_watch(BundleWatcher)를 주면 서명된 정책 묶음 파일도 같은 방식으로 다시 읽는다(실험 정책 판 전환).
"""
from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from backend.common.policy import Destination, PolicyBundle, PolicyError, StatusMark, effective_status, read_status
from backend.common.policy_live import BundleWatcher, append_status_locked
from backend.common.signing import KeyRing
from backend.common.telemetry import SUSPEND_CODES

log = logging.getLogger("n2sf.policy")


class PolicyStore:
    def __init__(self, bundle: PolicyBundle, ring: KeyRing, status_path: Path | None = None, bundle_watch: BundleWatcher | None = None,
                 mark: StatusMark | None = None) -> None:
        """ring 은 재개 검증 링(재개 전용 열쇠)이다. mark 는 상태 사슬 잘라내기 감지 표식(R2-M4)."""
        self._mark = mark if mark is not None else StatusMark()
        self._bundle = bundle
        self._ring = ring
        self._status_path = status_path
        self._watch = bundle_watch
        self._mtime: tuple[int, int] | None = None
        self._current = bundle
        self._failed_suspensions: set[str] = set()

    def current(self) -> PolicyBundle:
        changed = False
        if self._watch is not None:
            fresh = self._watch.current()
            if fresh is not self._bundle:
                self._bundle, self._current, changed = fresh, fresh, True
        if self._status_path is None:
            return self._current
        mtime = (lambda st: (st.st_mtime_ns, st.st_size))(self._status_path.stat()) if self._status_path.exists() else None
        if changed or mtime != self._mtime:
            status = effective_status(self._bundle, read_status(self._status_path), self._ring, self._mark)
            overrides = {d: s for d, s in status.items() if s != self._bundle.destinations[d].status}
            self._current = replace(self._bundle, status_overrides=overrides)
            self._mtime = mtime
        if self._failed_suspensions:
            overrides = {**self._current.status_overrides, **dict.fromkeys(self._failed_suspensions, "suspended")}
            return replace(self._current, status_overrides=overrides)
        return self._current

    def suspend_on_import(self, dest_id: str, code: str | None) -> None:
        """PC02: 반입 실패 직후 정지하고, 관제 이벤트는 이후에 보낸다."""
        if code not in SUSPEND_CODES or self._status_path is None:
            return
        try:
            policy = self.current()
            if code not in policy.auto_rules.get("suspend_on", []) or policy.status_of(dest_id) != "active":
                return
            append_status_locked(self._status_path, dest_id=dest_id, status="suspended", reason_code=code,
                                 actor="core:PC02", policy_version=policy.policy_version)
            self.current()  # 재시작 뒤에도 새 정지 항목보다 짧은 사슬을 받지 않는다.
        except (OSError, ValueError, PolicyError, RuntimeError):
            self._failed_suspensions.add(dest_id)
            log.error("PC02 정지 저장 실패, core 에서 목적지를 차단한다")

    def resolve(self, model: str) -> tuple[Destination | None, PolicyBundle, str | None]:
        """(목적지, 현재 정책, 거부 코드). 거부 코드는 승인 목록 밖·정지면 B-APV."""
        policy = self.current()
        dest = policy.destination_for(model)
        if dest is None or policy.status_of(dest.dest_id) != "active":
            return dest, policy, "B-APV"
        return dest, policy, None
