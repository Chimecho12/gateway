"""텔레메트리 이벤트 v1(DR-SCH-07) 발행.

core·egress 가 같은 발행기를 쓴다. 받는 쪽은 경계 VM 내부의 pathmon(N2SF_PATHMON_URL)뿐이다.
관제는 판정 경로가 아니므로 받는 쪽이 없거나 느려도 요청 처리를 막지 않는다.
  - emit 는 큐에 넣기만 하고 즉시 돌아온다(전송은 데몬 스레드).
  - 큐가 차거나 전송이 실패하면 버리고 dropped 수만 센다.
  - 판정의 정본은 판정 기록(경계 VM 저장소)이고, 이벤트는 관제용 사본이다.
이벤트에는 원문·식별자 원값을 넣지 않는다. 형식이 틀린 이벤트는 보내지 않는다.
"""
from __future__ import annotations

import queue
import threading
import time
from collections import deque

import httpx

from .schema import errors as schema_errors

EVENT_VERSION = "1"
DEFAULTS = {
    "request_ref": None,
    "terminal_ref": None,
    "transport": None,
    "relay_id": None,
    "dest_id": None,
    "key_id": None,
    "key_config_sha256": None,
    "attestation": None,
    "req_bytes_bucket": None,
    "resp_kind": None,
    "latency_ms": 0.0,
    "codes": [],
    "policy_version": None,
}


class TelemetryEmitter:
    def __init__(self, url: str | None, source: str, *, timeout: float = 0.5, max_queue: int = 1000, keep: int = 500) -> None:
        self.url = (url or "").rstrip("/") or None
        self.source = source
        self.timeout = timeout
        self.recent: deque[dict] = deque(maxlen=keep)
        self.dropped = 0
        self.invalid = 0
        self._queue: queue.Queue[dict] = queue.Queue(maxsize=max_queue)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def emit(self, stage: str, verdict: str, **fields) -> dict | None:
        event = {"event_version": EVENT_VERSION, "ts": round(time.time(), 3), "source": self.source, "stage": stage, "verdict": verdict, **DEFAULTS}
        event.update({k: v for k, v in fields.items() if k in DEFAULTS})
        event["latency_ms"] = round(float(event["latency_ms"]), 3)
        if schema_errors("telemetry_event", event):
            self.invalid += 1
            return None
        self.recent.append(event)
        if self.url is None:
            return event
        self._ensure_worker()
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            self.dropped += 1
        return event

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name=f"telemetry-{self.source}", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        with httpx.Client(timeout=self.timeout) as client:
            while True:
                event = self._queue.get()
                try:
                    client.post(f"{self.url}/v1/events", json=event)
                except httpx.HTTPError:
                    self.dropped += 1

    def stats(self) -> dict:
        return {"url_set": self.url is not None, "queued": self._queue.qsize(), "dropped": self.dropped, "invalid": self.invalid, "recent": len(self.recent)}
