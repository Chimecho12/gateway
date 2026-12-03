"""모의 AI 모델.

실습의 판정은 응답 품질과 무관하므로, 같은 입력에 항상 같은 답을 내는 간단한 모델을 쓴다.
응답 문형은 가중치 파일 역할의 lab/models/mock-llm-1.weights.json 에서 읽는다. 노드는 기동 때
이 파일의 SHA-256 을 처리 증거의 model_hash 로 쓰고, 게이트웨이는 그 값이 정책 묶음의 승인 모델 해시와
같은지 본다(D-DRF). 실제 모델을 붙이려면 generate 와 WEIGHTS_PATH 만 바꾸면 된다.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

WEIGHTS_PATH = Path(os.environ.get("N2SF_MODEL_WEIGHTS", Path(__file__).resolve().parents[1] / "models" / "mock-llm-1.weights.json"))


@lru_cache(maxsize=1)
def _weights() -> dict:
    return json.loads(WEIGHTS_PATH.read_text(encoding="utf-8"))


def model_id() -> str:
    return _weights()["model_id"]



def generate(messages: list[dict]) -> str:
    w = _weights()
    user = messages[-1]["content"]
    docs = user.count("[자료 ")
    first_line = next((line for line in user.splitlines() if line.strip()), "")
    return w["template"].format(chars=len(user), docs=docs, first_line=first_line[: w["first_line_max"]])
