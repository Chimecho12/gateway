#!/usr/bin/env bash
# Docker 없이 한 컴퓨터에서 여섯 서비스를 바로 띄운다(기능 확인용, 영역 격리는 없음).
#   8080 core, 8081 egress, 8082 relay, 8083 node, 8084 node_int, 8085 dlp
#   8086 pathmon, 8087 control 은 w2-dev-b 가 붙인다(N2SF_PATHMON_URL 을 주면 core·egress 가 이벤트를 보낸다).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
RUN="$ROOT/.run"
PY="${PYTHON:-python3}"
mkdir -p "$RUN/audit"
[ -d "$ROOT/state/core" ] || "$PY" -m lab.tools.provision --out "$ROOT/state"
export N2SF_CORE_URL=http://127.0.0.1:8080 N2SF_EGRESS_URL=http://127.0.0.1:8081 N2SF_RELAY_URL=http://127.0.0.1:8082
export N2SF_NODE_URL=http://127.0.0.1:8083 N2SF_INTERNAL_NODE_URL=http://127.0.0.1:8084 N2SF_DLP_URL=http://127.0.0.1:8085
export N2SF_AUDIT_DIR="$RUN/audit" N2SF_PATHMON_URL="${N2SF_PATHMON_URL:-}"
start() { # 이름 상태폴더 앱 포트 [역할]
  N2SF_STATE="$ROOT/state/$2" N2SF_NODE_ROLE="${5:-ext}" nohup "$PY" -m uvicorn "$3" --host 127.0.0.1 --port "$4" --log-level warning >"$RUN/$1.log" 2>&1 &
  echo $! >"$RUN/$1.pid"
}
start dlp dlp lab.services.dlp_app:app 8085
start core core lab.services.core_app:app 8080
start egress egress lab.services.egress_app:app 8081
start relay relay lab.services.relay_app:app 8082
start node node lab.services.node_app:app 8083 ext
start node_int node_int lab.services.node_app:app 8084 int
for port in 8085 8080 8081 8082 8083 8084; do
  for _ in $(seq 1 75); do curl -fs "http://127.0.0.1:$port/healthz" >/dev/null 2>&1 && break; curl -fs "http://127.0.0.1:$port/admin/state" >/dev/null 2>&1 && break; sleep 0.2; done
done
echo "여섯 서비스를 띄웠습니다(dlp 8085 포함). 로그: $RUN/*.log"
