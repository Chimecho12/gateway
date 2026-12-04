#!/usr/bin/env bash
# 경로 비교표(FR-TST-03): R01~R03, C06, C07 을 경로 ②(OHTTP 단독)와 경로 ③(OHTTP + 게이트웨이)에서 실행해
# docs/path_comparison.md 를 만든다. 실행하는 동안만 실험 정책 ohttp_only 와 노드의 확인서 없는 요청 처리를 켠다.
# 사용: bash scripts/path_table.sh local | docker
# 토큰은 호스트에서 발급해 실행 때만 넘긴다(scripts/tokens.sh, R2-H1).
set -uo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-local}"
PY="${PYTHON:-python3}"
. scripts/tokens.sh
issue_tokens || exit 2
export N2SF_CORE_URL="${N2SF_CORE_URL:-http://127.0.0.1:8080}" N2SF_CONTROL_URL="${N2SF_CONTROL_URL:-http://127.0.0.1:8087}"
export N2SF_STATE="$(pwd)/state/terminal"
if [ "$MODE" = "docker" ]; then N="docker compose exec -T node"; else N=""; fi
FAIL=0
ctl() { $N "$PY" -m lab.tools.ctl node "$@" >/dev/null; }
run() { "$PY" -m lab.terminal.attack "$@" || FAIL=$((FAIL+1)); }
"$PY" -m lab.tools.policy apply ohttp_only --live state/policy_live
ctl uncertified on
for pair in R01:model_swap R02:stale_replay R03:foreign_key C06:tamper_body C07:swap_response; do
  aid="${pair%%:*}"; hook="${pair##*:}"
  ctl mode "$hook"
  run send "$aid" --path ohttp-only --tag path-table
  run send "$aid" --path ohttp --tag path-table
  ctl mode normal
  if [ "$aid" = R01 ] || [ "$aid" = R03 ]; then run wait ext-ai suspended; run resume ext-ai; fi
done
ctl uncertified off
"$PY" -m lab.tools.policy apply default --live state/policy_live
"$PY" -m lab.terminal.attack table --out docs/path_comparison.md
echo "불일치 $FAIL 건"
[ "$FAIL" -eq 0 ]
