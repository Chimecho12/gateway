"""업무 단말 쪽 공통 도구: 요청 만들기와 게이트웨이 호출.

단말은 발급자 열쇠를 갖지 않는다(R2-H1). 토큰은 단말 밖(호스트·관리 쪽 lab.tools.token, 실제로는 Keycloak)에서 받아
환경 변수(N2SF_TOKEN, N2SF_TOKEN_EXPERIMENTER, N2SF_TOKEN_ADMIN, N2SF_TOKEN_ADMIN_AUTHOR) 또는 마운트한 토큰 파일
(N2SF_TOKEN_FILE)로만 넘긴다. 없으면 MissingToken 으로 분명히 끝낸다.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from backend.common import http as safe_http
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


class MissingToken(RuntimeError):
    """토큰이 없다. 단말은 토큰을 만들 수 없다."""


def access_token(kind: str = "user") -> str:
    """역할별 OIDC 액세스 토큰. 환경 변수, 없으면 토큰 파일. 둘 다 없으면 MissingToken."""
    name = config.TOKEN_ENV[kind]
    value = os.environ.get(name, "").strip()
    if not value and config.TOKEN_FILE:
        try:
            value = str(json.loads(Path(config.TOKEN_FILE).read_text(encoding="utf-8")).get(kind) or "").strip()
        except (OSError, ValueError, AttributeError):
            value = ""
    if not value:
        raise MissingToken(f"{name} 가 없다. 토큰은 단말 밖에서 발급해 넘긴다(호스트: python -m lab.tools.token --role {kind}, "
                           "실제로는 Keycloak). 단말에는 발급자 열쇠가 없다")
    return value


class Terminal:
    def __init__(self, user_id: str = "user-001", *, experimenter: bool = False) -> None:
        state = config.STATE_DIR
        self.user_id = user_id
        self.experimenter = experimenter
        self.token = access_token("experimenter" if experimenter else "user")  # 없으면 여기서 분명히 끝낸다
        self.documents = load_documents(state)
        self.client = ManifestClient(load_catalog(state), self.documents, load_signing_key(state / "keys" / f"{user_id}.json"))

    def send(self, body: dict | bytes, transport: str = "ohttp") -> Reply:
        kwargs = {"content": body} if isinstance(body, (bytes, bytearray)) else {"json": body}
        headers = {"x-n2sf-transport": transport, "x-n2sf-terminal-id": config.TERMINAL_ID, "authorization": f"Bearer {self.token}"}
        r = safe_http.call("POST", f"{config.CORE_URL}/v1/chat/completions", timeout=config.HTTP_TIMEOUT, headers=headers, **kwargs)
        data = r.json()
        n = data.get("n2sf", {})
        content = data["choices"][0]["message"]["content"] if data.get("choices") else None
        return Reply(r.status_code, n.get("action", "BLOCK"), n.get("codes", []), n.get("aggregate_grade"), n.get("notices", []), n.get("explain", []),
                     content, n.get("transport"), n.get("evidence_check"), n.get("turn_ref"))
