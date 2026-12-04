#!/usr/bin/env bash
# 배포물 정적 검사(문법만). Docker 데몬 없이 docker compose config 로 각 조합을 읽어 본다.
# 사용: bash deploy/check.sh
set -uo pipefail
cd "$(dirname "$0")/.."
FAIL=0
# COMPOSE_FILE 구분자가 운영체제마다 달라(Windows 는 ;) -f 로 넘긴다
fargs() { local IFS=:; for f in $1; do printf -- '-f
%s
' "$f"; done; }
compose() { local files="$1"; shift; mapfile -t F < <(fargs "$files"); docker compose --env-file /dev/null "${F[@]}" "$@"; }
check() {
  local name="$1" files="$2"; shift 2
  if compose "$files" "$@" config --quiet 2>/tmp/n2sf-check.err; then
    echo "$name 정상"
  else
    echo "$name 오류: $(head -3 /tmp/n2sf-check.err)"; FAIL=1
  fi
}
check single-vm "docker-compose.yml"
check single-vm+iam "docker-compose.yml" --profile iam
check single-vm+ops "docker-compose.yml:deploy/single-vm/compose.override.yml"
check single-vm+gpt2 "docker-compose.yml:deploy/compose.gpt2.yml"
check gw "docker-compose.yml:deploy/vm/gw/compose.override.yml" --profile iam
check term "docker-compose.yml:deploy/vm/term/compose.override.yml"
check relay "docker-compose.yml:deploy/vm/relay/compose.override.yml"
check node "docker-compose.yml:deploy/vm/node/compose.override.yml"
check node+gpt2 "docker-compose.yml:deploy/vm/node/compose.override.yml:deploy/compose.gpt2.yml"
# 다중 VM 모의(scripts/multivm_sim.sh): VM 덮어쓰기 그대로 + macvlan 을 브리지로 바꾸는 모의 덮어쓰기
for v in gw term relay node; do check "$v+sim" "docker-compose.yml:deploy/vm/$v/compose.override.yml:deploy/vm/sim/$v.yml"; done
check sim-guard "deploy/vm/sim/guard.yml"
for v in gw term relay node; do
  echo "$v 서비스: $(compose "docker-compose.yml:deploy/vm/$v/compose.override.yml" --profile iam config --services 2>/dev/null | sort | paste -sd' ')"
done
"${PYTHON:-python3}" -c "import json;json.load(open('config/iam/n2sf-realm.json',encoding='utf-8'))" && echo "realm json 정상" || FAIL=1
exit $FAIL
