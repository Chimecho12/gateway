"""세션 하한과 응답 원장.

R4: 한 세션에 들어온 최고 등급은 내려가지 않는다(세션 하한).
응답 원장은 전달된 턴의 렌더링 본문·응답·등급을 확인서 해시로 묶어 보관한다.
이전 대화를 다시 보낼 때는 원장의 기록이 등급의 근거가 되므로, 클라이언트가 등급을 낮춰 붙일 수 없다.
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.common.canonical import hmac_hex
from backend.common.grade import Grade


@dataclass(frozen=True)
class LedgerEntry:
    turn_ref: str  # 해당 턴 확인서 해시
    session_key: str
    rendered_user: str
    response_text: str
    response_sha256: str
    grade: Grade


class SessionStore:
    def __init__(self, key: bytes) -> None:
        self._key = key
        self._floor: dict[str, Grade] = {}
        self._last_cert: dict[str, str] = {}

    def session_key(self, session_id: str) -> str:
        """감사 기록에는 세션 ID 원문 대신 기관 키 HMAC만 남긴다."""
        return hmac_hex(self._key, session_id.encode("utf-8"))

    def floor(self, session_id: str) -> Grade:
        return self._floor.get(self.session_key(session_id), Grade.O)

    def last_cert(self, session_id: str) -> str | None:
        return self._last_cert.get(self.session_key(session_id))

    def advance(self, session_id: str, grade: Grade, cert_hash: str) -> None:
        self.advance_by_key(self.session_key(session_id), grade, cert_hash)

    def advance_by_key(self, session_key: str, grade: Grade, cert_hash: str) -> None:
        """확인서에 남은 세션 HMAC으로 갱신한다(원문 세션 ID 없이 반입 처리 가능)."""
        self._floor[session_key] = max(self._floor.get(session_key, Grade.O), grade)
        self._last_cert[session_key] = cert_hash


class ResponseLedger:
    def __init__(self) -> None:
        self._entries: dict[str, LedgerEntry] = {}

    def add(self, entry: LedgerEntry) -> None:
        self._entries[entry.turn_ref] = entry

    def get(self, turn_ref: str) -> LedgerEntry | None:
        return self._entries.get(turn_ref)
