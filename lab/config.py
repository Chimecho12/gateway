"""실습 환경 공통 설정. 모든 값은 환경 변수로 바꿀 수 있다."""
from __future__ import annotations

import os
from pathlib import Path

STATE_DIR = Path(os.environ.get("N2SF_STATE", "/state"))
AUDIT_DIR = Path(os.environ.get("N2SF_AUDIT_DIR", "/data/audit"))
CORE_URL = os.environ.get("N2SF_CORE_URL", "http://gateway_core:8080")
EGRESS_URL = os.environ.get("N2SF_EGRESS_URL", "http://gateway_egress:8081")
RELAY_URL = os.environ.get("N2SF_RELAY_URL", "http://relay:8082")
NODE_URL = os.environ.get("N2SF_NODE_URL", "http://node:8083")
INTERNAL_NODE_URL = os.environ.get("N2SF_INTERNAL_NODE_URL", "http://node_int:8084")
DLP_URL = os.environ.get("N2SF_DLP_URL", "http://dlp:8085")  # 경계 VM 내부망(zone_b) 전용
DLP_TIMEOUT_MS = int(os.environ.get("N2SF_DLP_TIMEOUT_MS", "2000"))
DLP_SCOPE = os.environ.get("N2SF_DLP_SCOPE", "")  # 비우면 config/dlp_scope/scope.yaml
PATHMON_URL = os.environ.get("N2SF_PATHMON_URL", "")  # 비우면 텔레메트리를 보내지 않는다(8086, w2-dev-b)
NODE_ROLE = os.environ.get("N2SF_NODE_ROLE", "ext")  # ext(외부 O등급 AI) | int(기관 내부 S등급 AI)
NODE_ACCEPT_UNCERTIFIED = os.environ.get("N2SF_NODE_ACCEPT_UNCERTIFIED", "0") == "1"  # 경로 ② 실험 때만 1
SELF_URL = os.environ.get("N2SF_SELF_URL", "http://127.0.0.1:8080")
HTTP_TIMEOUT = float(os.environ.get("N2SF_HTTP_TIMEOUT", "20"))
TERMINAL_ID = os.environ.get("N2SF_TERMINAL_ID", "TERM-LAB-001")

# OIDC(FR-GW-03). 비우면 provision 이 core 상태 폴더 oidc/ 에 쓴 시험 발급자 값을 쓴다.
OIDC_ISSUER = os.environ.get("N2SF_OIDC_ISSUER", "")
OIDC_AUDIENCE = os.environ.get("N2SF_OIDC_AUDIENCE", "")
OIDC_JWKS_URL = os.environ.get("N2SF_OIDC_JWKS_URL", "")
OIDC_ALGORITHMS = os.environ.get("N2SF_OIDC_ALGORITHMS", "")
OIDC_ALLOWED_ROLES = os.environ.get("N2SF_OIDC_ALLOWED_ROLES", "")
ISSUER_STATE = os.environ.get("N2SF_ISSUER_STATE", "")  # 시험 발급자 비밀키 폴더(단말 실습용)
TOKEN = os.environ.get("N2SF_TOKEN", "")  # 이미 받은 토큰이 있으면 그대로 쓴다

EXT_MODEL, INT_MODEL = "ext-ai", "int-ai"
EXT_DEST, INT_DEST = "ext-ai", "int-ai"
EXT_NODE_KEY_ID, INT_NODE_KEY_ID = "NODE-EXT-01", "NODE-INT-01"
OHTTP_KEY_ID = 1
