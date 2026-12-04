#!/usr/bin/env bash
# 반입 공격(R01~R04, FR-TST-02)과 경로 관제(PC01·PC02, FR-TST-07) 시나리오. 22건 회귀(scripts/suite.sh)와 따로 돈다.
# 노드 훅은 노드 쪽 실험자 콘솔(lab.tools.ctl)로만, 정책 판은 정책 서명 키를 가진 관리자 도구(lab.tools.policy)로만 바꾼다.
# 사용: bash scripts/attacks.sh local    (scripts/local_up.sh 환경)
#       bash scripts/attacks.sh docker   (단일 VM Compose. core 8080·control 8087 을 127.0.0.1 로 연 override 필요, deploy/single-vm 참고)
# 토큰(사용자·실험자·관리자·같은 계정 관리자)은 호스트에서 발급해 실행 때만 넘긴다(scripts/tokens.sh, R2-H1).
set -uo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-local}"
PY="${PYTHON:-python3}"
. scripts/tokens.sh
issue_tokens || exit 2
export N2SF_CORE_URL="${N2SF_CORE_URL:-http://127.0.0.1:8080}" N2SF_CONTROL_URL="${N2SF_CONTROL_URL:-http://127.0.0.1:8087}"
export N2SF_STATE="$(pwd)/state/terminal"
if [ "$MODE" = "docker" ]; then N="docker compose exec -T node"; else N=""; fi
PASS=0; FAIL=0; ROWS=""
row() { if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); ROWS="$ROWS\n$1  일치"; else FAIL=$((FAIL+1)); ROWS="$ROWS\n$1  불일치"; fi; }
node_mode() { $N "$PY" -m lab.tools.ctl node mode "$1" >/dev/null; }
step() { local name="$1"; shift; "$PY" -m lab.terminal.attack "$@"; row "$name" $?; }
policy() { "$PY" -m lab.tools.policy apply "$@" --live state/policy_live; }

node_mode normal
node_mode model_swap;      step R01 send R01; node_mode normal
step R01-정지 wait ext-ai suspended; step R01-재개 resume ext-ai
node_mode stale_replay;    step R02 send R02
node_mode replay_verbatim; step R02b send R02b; node_mode normal
node_mode foreign_key;     step R03 send R03; node_mode normal
step R03-정지 wait ext-ai suspended; step R03-재개 resume ext-ai
node_mode skip_precheck;   step R04 send R04; node_mode normal
policy ohttp_required;     step PC01 pc01; policy default
node_mode model_swap;      step PC02-1 send R01; node_mode normal
step PC02-2 wait ext-ai suspended
step PC02-3 send APV
step PC02-4 resume ext-ai
step PC02-5 send OK
echo -e "시나리오  결과$ROWS"
echo "합계: $PASS 일치, $FAIL 불일치"
[ "$FAIL" -eq 0 ]
