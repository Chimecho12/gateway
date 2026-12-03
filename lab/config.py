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
NODE_ROLE = os.environ.get("N2SF_NODE_ROLE", "ext")  # ext(외부 O등급 AI) | int(기관 내부 S등급 AI)
SELF_URL = os.environ.get("N2SF_SELF_URL", "http://127.0.0.1:8080")
HTTP_TIMEOUT = float(os.environ.get("N2SF_HTTP_TIMEOUT", "20"))

EXT_MODEL, INT_MODEL = "ext-ai", "int-ai"
EXT_NODE_KEY_ID, INT_NODE_KEY_ID = "NODE-EXT-01", "NODE-INT-01"
OHTTP_KEY_ID = 1
