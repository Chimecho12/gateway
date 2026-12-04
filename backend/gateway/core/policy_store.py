"""core 가 쓰는 정책 상태(PolicyStore).

서명 검증을 마친 정책 묶음 위에 목적지 상태 파일(정지·재개 기록)을 겹쳐 현재 상태를 낸다.
상태 파일은 pathmon·control 이 backend.common.policy.append_status 로 갱신하고(w2-dev-b),
core 는 요청마다 수정 시각만 보고 바뀌었을 때 다시 읽는다. 승인 목록 밖이거나 정지된 목적지는 B-APV.
bundle_watch(BundleWatcher)를 주면 서명된 정책 묶음 파일도 같은 방식으로 다시 읽는다(실험 정책 판 전환).
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from backend.common.policy import Destination, PolicyBundle, StatusMark, effective_status, read_status
from backend.common.policy_live import BundleWatcher
from backend.common.signing import KeyRing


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
        return self._current

    def resolve(self, model: str) -> tuple[Destination | None, PolicyBundle, str | None]:
        """(목적지, 현재 정책, 거부 코드). 거부 코드는 승인 목록 밖·정지면 B-APV."""
        policy = self.current()
        dest = policy.destination_for(model)
        if dest is None or policy.status_of(dest.dest_id) != "active":
            return dest, policy, "B-APV"
        return dest, policy, None
