"""검증 스크립트의 정리 실패 집계와 종료 코드를 대조한다."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ("docker_check", "iam_check", "multivm_sim")


@pytest.mark.parametrize("name", ["iam_check", "multivm_sim"])
def test_stale_checks_point_to_owned_cleanup(name):
    script = (ROOT / "scripts" / f"{name}.sh").read_text(encoding="utf-8")
    assert f"bash scripts/{name}.sh --down 으로 정리한다" in script
    assert '"--down"' in script
    assert "check_owner_init || exit 1" in script
    assert "check_cleanup_owned " in script


def _git_bash(git: str | None) -> str | None:
    if git:
        for parent in Path(git).resolve().parents:
            bash = parent / "bin" / "bash.exe"
            if bash.is_file():
                return str(bash)
    return None


@pytest.mark.parametrize("git_path", ["cmd/git.exe", "mingw64/bin/git.exe"])
def test_git_bash_for_both_windows_git_paths(tmp_path, git_path):
    git_root = tmp_path / "Git"
    bash = git_root / "bin" / "bash.exe"
    bash.parent.mkdir(parents=True)
    bash.touch()
    git = git_root / git_path
    git.parent.mkdir(parents=True, exist_ok=True)
    git.touch()
    assert _git_bash(str(git)) == str(bash.resolve())


@pytest.mark.parametrize("name", CHECKS)
def test_cleanup_is_in_final_exit_status(name):
    text = (ROOT / "scripts" / f"{name}.sh").read_text(encoding="utf-8")
    assert "source scripts/check_cleanup.sh" in text
    assert f"""trap 'finish_check "$?" {name}' EXIT""" in text
    assert "trap cleanup EXIT" not in text

    bash = _git_bash(shutil.which("git")) if os.name == "nt" else shutil.which("bash")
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
