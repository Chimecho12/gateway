"""업무 단말 쪽 공통 도구: 요청 만들기와 게이트웨이 호출."""
from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from lab import config
from lab.services.runtime import load_catalog, load_documents
from lab.store import load_signing_key
from testkit.clients.manifest_client import ManifestClient

ACTION_KO = {"PASS": "전달", "BLOCK": "차단", "HOLD": "보류"}


@dataclass
class Reply:
    http_status: int
    action: str
    codes: list[str]
    grade: str | None
    notices: list[str] = field(default_factory=list)
    explain: list[dict] = field(default_factory=list)
    content: str | None = None
    transport: str | None = None
    evidence_check: str | None = None
    turn_ref: str | None = None
    rendered_user: str | None = None


class Terminal:
    def __init__(self, user_id: str = "user-001") -> None:
        state = config.STATE_DIR
        self.documents = load_documents(state)
        self.client = ManifestClient(load_catalog(state), self.documents, load_signing_key(state / "keys" / f"{user_id}.json"))

    def send(self, body: dict | bytes, transport: str = "ohttp") -> Reply:
        kwargs = {"content": body} if isinstance(body, (bytes, bytearray)) else {"json": body}
        r = httpx.post(f"{config.CORE_URL}/v1/chat/completions", headers={"x-n2sf-transport": transport}, timeout=config.HTTP_TIMEOUT, **kwargs)
        data = r.json()
        n = data.get("n2sf", {})
        content = data["choices"][0]["message"]["content"] if data.get("choices") else None
        return Reply(r.status_code, n.get("action", "BLOCK"), n.get("codes", []), n.get("aggregate_grade"), n.get("notices", []), n.get("explain", []),
                     content, n.get("transport"), n.get("evidence_check"), n.get("turn_ref"), n.get("rendered_user"))
