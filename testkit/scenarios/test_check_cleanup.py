"""검증 스크립트의 정리 실패 집계와 종료 코드를 대조한다."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ("docker_check", "iam_check", "multivm_sim")


@pytest.mark.parametrize("name", CHECKS)
def test_cleanup_is_in_final_exit_status(name):
    text = (ROOT / "scripts" / f"{name}.sh").read_text(encoding="utf-8")
    assert "source scripts/check_cleanup.sh" in text
    assert f"""trap 'finish_check "$?" {name}' EXIT""" in text
    assert "trap cleanup EXIT" not in text

    bash = shutil.which("bash")
    if os.name == "nt":
        git = shutil.which("git")
        git_bash = Path(git).resolve().parents[1] / "bin" / "bash.exe" if git else None
        bash = str(git_bash) if git_bash and git_bash.is_file() else None
    if not bash:
        pytest.skip("Git Bash 또는 Bash 필요")
    for prior, clean, expected in [(0, 0, 0), (0, 1, 1), (2, 1, 3)]:
        script = f"""
source scripts/check_cleanup.sh
FAIL={prior}
step() {{ if [ "$2" -ne 0 ]; then FAIL=$((FAIL+1)); fi; }}
cleanup() {{ return {clean}; }}
trap 'finish_check "$?" {name}' EXIT
[ "$FAIL" -eq 0 ]
"""
        result = subprocess.run([bash, "-c", script], cwd=ROOT, capture_output=True, check=False)
        assert result.returncode == int(expected > 0)
        assert result.stdout.decode("utf-8").splitlines()[-1] == f"=== {name} 결과 fail={expected}"
