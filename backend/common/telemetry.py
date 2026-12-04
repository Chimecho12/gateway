"""텔레메트리 이벤트 v1(DR-SCH-07) 발행.

core·egress 가 같은 발행기를 쓴다. 받는 쪽은 경계 VM 내부의 pathmon(N2SF_PATHMON_URL)뿐이다.
관제는 판정 경로가 아니므로 받는 쪽이 없거나 느려도 요청 처리를 막지 않는다.
  - emit 는 큐에 넣기만 하고 즉시 돌아온다(전송은 데몬 스레드).
  - 큐가 차거나 전송이 실패하면 버리고 dropped 수만 센다.
  - 판정의 정본은 판정 기록(경계 VM 저장소)이고, 이벤트는 관제용 사본이다.
이벤트에는 원문·식별자 원값을 넣지 않는다. 형식이 틀린 이벤트는 보내지 않는다.
"""
from __future__ import annotations

import hmac
import json
import queue
import threading
import time
from collections import OrderedDict, deque

import httpx

from .canonical import canonical_json, hmac_hex
from .schema import errors as schema_errors

EVENT_VERSION = "1"
SOURCE_HEADER = "x-n2sf-event-source"
SIGNATURE_HEADER = "x-n2sf-event-signature"
EVENT_WINDOW = 60
MAX_RECENT_SIGNATURES = 100_000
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


class EventAuthenticator:
    def __init__(self, keys: dict[str, bytes]) -> None:
        self._keys = keys
        self._seen: OrderedDict[str, float] = OrderedDict()

    def verify(self, source: str, signature: str, raw: bytes) -> dict | None:
        key = self._keys.get(source)
        if key is None or not hmac.compare_digest(hmac_hex(key, raw).encode("ascii"), signature.encode("utf-8")):
            return None
        try:
            event = json.loads(raw)
        except (UnicodeError, ValueError):
            return None
        if schema_errors("telemetry_event", event) or event["source"] != source:
            return None
        if not abs(time.time() - event["ts"]) <= EVENT_WINDOW:
            return None
        now = time.monotonic()
        while self._seen and next(iter(self._seen.values())) <= now:
            self._seen.popitem(last=False)
        if signature in self._seen or len(self._seen) >= MAX_RECENT_SIGNATURES:
            return None
        self._seen[signature] = now + 2 * EVENT_WINDOW
        return event


class TelemetryEmitter:
    def __init__(self, url: str | None, source: str, *, key: bytes | None = None, timeout: float = 0.5, max_queue: int = 1000, keep: int = 500) -> None:
        self.url = (url or "").rstrip("/") or None
        if self.url and (key is None or len(key) < 32):
            raise ValueError("텔레메트리 발행 키가 필요하다")
        self._key = key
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
        assert self._key is not None
        with httpx.Client(timeout=self.timeout) as client:
            while True:
                event = self._queue.get()
                try:
                    raw = canonical_json(event)
                    headers = {"content-type": "application/json", "accept-encoding": "identity", SOURCE_HEADER: self.source,
                               SIGNATURE_HEADER: hmac_hex(self._key, raw)}
                    with client.stream("POST", f"{self.url}/v1/events", content=raw, headers=headers) as response:
                        response.raise_for_status()
                except (httpx.HTTPError, ValueError):
                    self.dropped += 1

    def stats(self) -> dict:
        return {"url_set": self.url is not None, "queued": self._queue.qsize(), "dropped": self.dropped, "invalid": self.invalid, "recent": len(self.recent)}
