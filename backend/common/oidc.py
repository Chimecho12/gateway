"""OIDC 액세스 토큰 검증(TokenVerifier, FR-GW-03 인증 단계, control 의 관리자 확인).

core 와 control 이 같은 검증기를 쓴다(NFR-MAI-02). backend/gateway/core/auth.py 는 이 모듈을 다시 내보낸다.

표준 OIDC 액세스 토큰(JWT)의 서명(JWKS), 발급자(iss), 대상(aud), 만료(exp)를 검증하고 역할 클레임을 읽는다.
토큰이 없거나, 만료·변조됐거나, 허용 역할이 없으면 AuthError -> B-AUT(시나리오 AU01).

- 서명 알고리즘은 허용 목록으로만 받는다(헤더의 alg 를 그대로 믿지 않는다). JWK 에 alg 가 있으면 헤더와 같아야 한다.
- JWKS 는 실제 Keycloak 에서는 N2SF_OIDC_JWKS_URL(/realms/{realm}/protocol/openid-connect/certs)로 받고,
  시험에서는 provision 이 만든 시험 발급자의 JWKS 파일을 읽는다.
- 역할 클레임 위치 기본값은 Keycloak 의 realm_access.roles 다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import jwt

REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]
ADMIN_ROLE = "n2sf-admin"
EXPERIMENTER_ROLE = "n2sf-experimenter"


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    audience: str
    algorithms: tuple[str, ...] = ("EdDSA", "RS256")
    allowed_roles: tuple[str, ...] = ("n2sf-user",)
    jwks_url: str | None = None
    jwks: dict | None = None
    leeway_seconds: int = 0
    role_claim: str = "realm_access.roles"


class AuthError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason  # missing | expired | invalid | role


@dataclass(frozen=True)
class Principal:
    sub: str
    role: str
    roles: tuple[str, ...] = field(default_factory=tuple)


class TokenVerifier:
    def __init__(self, config: OidcConfig) -> None:
        if not config.algorithms or any(a.upper().startswith("HS") or a == "none" for a in config.algorithms):
            raise ValueError("공개키 서명 알고리즘만 허용한다")
        self.config = config
        self._set = jwt.PyJWKSet.from_dict(config.jwks) if config.jwks else None
        self._client = jwt.PyJWKClient(config.jwks_url, cache_keys=True, lifespan=300, timeout=3) if (config.jwks_url and not config.jwks) else None
        if self._set is None and self._client is None:
            raise ValueError("JWKS 파일이나 JWKS URL 이 필요하다")

    def _signing_key(self, token: str) -> jwt.PyJWK:
        header = jwt.get_unverified_header(token)
        alg, kid = header.get("alg"), header.get("kid")
        if alg not in self.config.algorithms or not isinstance(kid, str):
            raise AuthError("invalid")
        if self._set is not None:
            key = next((k for k in self._set.keys if k.key_id == kid), None)
        else:
            key = self._client.get_signing_key(kid)  # type: ignore[union-attr]
        if key is None or (key.algorithm_name and key.algorithm_name != alg):
            raise AuthError("invalid")
        return key

    def verify(self, authorization: str | None, *, required_roles: tuple[str, ...] | None = None) -> Principal:
        if not authorization or not authorization.startswith("Bearer "):
            raise AuthError("missing")
        token = authorization[len("Bearer ") :].strip()
        try:
            key = self._signing_key(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=list(self.config.algorithms),
                audience=self.config.audience,
                issuer=self.config.issuer,
                leeway=self.config.leeway_seconds,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("expired") from exc
        except AuthError:
            raise
        except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
            raise AuthError("invalid") from exc
        roles = self._roles(claims)
        allowed_roles = self.config.allowed_roles if required_roles is None else required_roles
        allowed = [r for r in roles if r in allowed_roles]
        if not allowed or not isinstance(claims.get("sub"), str):
            raise AuthError("role")
        return Principal(claims["sub"], allowed[0], tuple(roles))

    def _roles(self, claims: dict) -> list[str]:
        node: object = claims
        for part in self.config.role_claim.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        return [r for r in node if isinstance(r, str)] if isinstance(node, list) else []
