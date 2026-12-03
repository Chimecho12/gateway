"""고정 리비전 모델 내려받기(노드 이미지 빌드 또는 실험자 PC 에서만 쓴다).

  python -m backend.node.serving.fetch gpt2 --out lab/models/hf/gpt2
  python -m backend.node.serving.fetch distilgpt2 --out lab/models/hf/distilgpt2
huggingface_hub 가 필요하다(requirements-node.txt). safetensors 와 토크나이저 파일만 받고,
model.safetensors 의 SHA-256 을 고정값과 대조해 다르면 지운다. 내려받은 가중치는 커밋하지 않는다(.gitignore).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from backend.node.weights import weights_sha256

from .engine import MODEL_FILES, PINS, WEIGHTS_FILE


def fetch(name: str, out: Path) -> str:
    from huggingface_hub import snapshot_download

    pin = PINS[name]
    out.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=pin.repo_id, revision=pin.revision, local_dir=str(out), allow_patterns=list(MODEL_FILES))
    weights = out / WEIGHTS_FILE
    sha = weights_sha256(weights)
    if sha != pin.weights_sha256:
        weights.unlink(missing_ok=True)
        raise SystemExit(f"{name}: 가중치 해시 불일치({sha}), 파일을 지웠다")
    return sha


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=sorted(PINS))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sha = fetch(a.name, Path(a.out))
    print(f"{a.name} {PINS[a.name].revision} model.safetensors sha256={sha}")
    sys.exit(0)


if __name__ == "__main__":
    main()
