#!/usr/bin/env bash
# 전체 시나리오(A01, B01~B13, C01~C08)를 순서대로 실행하고 결과표를 출력한다.
# 사용: bash scripts/suite.sh docker   (Docker Compose 환경, 기본값)
#       bash scripts/suite.sh local    (scripts/local_up.sh 환경)
# 토큰은 호스트에서 발급해 실행 때만 넘긴다(scripts/tokens.sh, R2-H1). 단말에는 발급자 열쇠가 없다.
set -uo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-docker}"
PY="${PYTHON:-python3}"
. scripts/tokens.sh
issue_tokens || exit 2
if [ "$MODE" = "docker" ]; then
  T="docker compose exec -T $(term_env_args) terminal"; R="docker compose exec -T relay"; N="docker compose exec -T node"
  TPY=python3
else
  export N2SF_CORE_URL=http://127.0.0.1:8080 N2SF_NODE_URL=http://127.0.0.1:8083
  T="env N2SF_STATE=$(pwd)/state/terminal"; R=""; N=""
  TPY="$PY"
fi
PASS=0; FAIL=0; ROWS=""
row() { if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); ROWS="$ROWS\n$1  일치"; else FAIL=$((FAIL+1)); ROWS="$ROWS\n$1  불일치"; fi; }
scenario() { local name="$1"; shift; $T "$TPY" -m lab.terminal.run "$name" "$@" >/dev/null 2>&1; row "$name" $?; }
policy() { "$PY" -m lab.tools.policy apply "$@" --live "${N2SF_POLICY_LIVE_DIR:-state/policy_live}"; }
relay_mode() { $R python3 -m lab.tools.ctl relay mode "$1" >/dev/null; }
node_mode() { $N python3 -m lab.tools.ctl node mode "$1" >/dev/null; }

relay_mode normal; node_mode normal
for s in A01 B01 B02 B03 B04 B05 B06 B07 B08 B09 B10 B11 B12 B13 C01; do scenario "$s"; done
policy plain_allowed || exit 1
trap 'policy default >/dev/null' EXIT
scenario C02 --experimenter
relay_mode tamper_request; scenario C03; scenario C06 --experimenter
policy default || exit 1
trap - EXIT
relay_mode tamper_response; scenario C04
relay_mode replay;          scenario C05
relay_mode normal
node_mode swap_response;    scenario C07
node_mode normal
$R python3 -m lab.tools.bypass >/dev/null 2>&1; row C08 $?
echo -e "시나리오  결과$ROWS"
echo "합계: $PASS 일치, $FAIL 불일치"
[ "$FAIL" -eq 0 ]
