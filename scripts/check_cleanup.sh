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
