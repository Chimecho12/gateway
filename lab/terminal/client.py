"""업무 단말 쪽 공통 도구: 요청 만들기와 게이트웨이 호출."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import httpx

from backend.common import http as safe_http
from backend.common.oidc import EXPERIMENTER_ROLE
from lab import config
from lab.services.runtime import load_catalog, load_documents
from lab.store import load_signing_key
from lab.tools import issuer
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


def access_token(user_id: str, *additional_roles: str) -> str:
    """OIDC 액세스 토큰. N2SF_TOKEN 이 있으면 그것을, 없으면 시험 발급자(state/issuer)로 새로 받는다.
    실제 Keycloak 에서 받은 토큰을 쓸 때는 N2SF_TOKEN 에 넣는다(w2-dev-b 가 받는 방법을 붙인다)."""
    if config.TOKEN:
        return config.TOKEN
    state = Path(config.ISSUER_STATE) if config.ISSUER_STATE else config.STATE_DIR.parent / "issuer"
    return issuer.mint(issuer.load_private(state), user_id, ["n2sf-user", *additional_roles])


class Terminal:
    def __init__(self, user_id: str = "user-001", *, experimenter: bool = False) -> None:
        state = config.STATE_DIR
        self.user_id = user_id
        self.experimenter = experimenter
        self.documents = load_documents(state)
        self.client = ManifestClient(load_catalog(state), self.documents, load_signing_key(state / "keys" / f"{user_id}.json"))

    def send(self, body: dict | bytes, transport: str = "ohttp") -> Reply:
        kwargs = {"content": body} if isinstance(body, (bytes, bytearray)) else {"json": body}
        roles = (EXPERIMENTER_ROLE,) if self.experimenter else ()
        headers = {"x-n2sf-transport": transport, "x-n2sf-terminal-id": config.TERMINAL_ID, "authorization": f"Bearer {access_token(self.user_id, *roles)}"}
        with httpx.Client(timeout=config.HTTP_TIMEOUT) as client:
            r = safe_http.request(client, "POST", f"{config.CORE_URL}/v1/chat/completions", headers=headers, **kwargs)
        data = r.json()
        n = data.get("n2sf", {})
        content = data["choices"][0]["message"]["content"] if data.get("choices") else None
        return Reply(r.status_code, n.get("action", "BLOCK"), n.get("codes", []), n.get("aggregate_grade"), n.get("notices", []), n.get("explain", []),
                     content, n.get("transport"), n.get("evidence_check"), n.get("turn_ref"))
