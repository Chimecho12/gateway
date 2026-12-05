# 검증이 끝난 뒤 정리 결과를 합계와 종료 코드에 포함한다.
finish_check() {
  local exit_code="$1" name="$2"
  trap - EXIT
  if [ "$exit_code" -ne 0 ] && [ "$FAIL" -eq 0 ]; then FAIL=1; fi
  cleanup
  step "검증 자원 정리" $?
  echo "=== $name 결과 fail=$FAIL"
  if [ "$FAIL" -ne 0 ]; then exit 1; fi
  exit 0
}

check_owner_init() {
  N2SF_CHECK_OWNER=$("$PY" -c 'import uuid; print(uuid.uuid4().hex)') || return 1
  export N2SF_CHECK_OWNER
  printf '%s\n' "$N2SF_CHECK_OWNER" > "$WORK/owner"
}

check_owned_ids() {
  local all owned
  all=$("$@" | sort) || return 1
  owned=$("$@" --filter "label=n2sf.check.owner=$N2SF_CHECK_OWNER" | sort) || return 1
  if [ "$all" != "$owned" ]; then
    echo "정리 거부: 실행 소유 표식이 다른 자원이 있다" >&2
    return 1
  fi
  printf '%s\n' "$owned"
}

check_cleanup_owned() {
  local marker containers networks
  if [ ! -d "$WORK" ] || [ "$(cd "$WORK" && pwd -P)" != "$(pwd -P)/$WORK" ] ||
    ! read -r marker < "$WORK/owner" || [[ ! "$marker" =~ ^[0-9a-f]{32}$ ]]; then
    echo "정리 거부: $WORK 안에 유효한 실행 소유 표식이 필요하다. 이전 실행의 자원이 없음을 확인한 뒤 폴더를 옮긴다" >&2
    return 1
  fi
  export N2SF_CHECK_OWNER="$marker"
  containers=$(check_owned_ids docker ps -aq --no-trunc --filter "$1") || return 1
  networks=$(check_owned_ids docker network ls -q --no-trunc --filter "$2") || return 1
  # 이름이 바뀌거나 같은 이름의 자원이 새로 생겨도 확인한 ID에만 작업한다.
  if [ -n "$containers" ]; then
    docker container stop $containers >/dev/null && docker container rm $containers >/dev/null || return 1
  fi
  if [ -n "$networks" ]; then
    docker network rm $networks >/dev/null || return 1
  fi
  containers=$(docker ps -aq --filter "$1") || return 1
  networks=$(docker network ls -q --filter "$2") || return 1
  [ -z "$containers$networks" ] || return 1
  rm -rf -- "$WORK"
}
