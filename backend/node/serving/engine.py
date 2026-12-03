"""노드 서빙 모델(FR-LAB-06, FR-ENC-03 의 처리 주체).

세 가지 구현이 같은 모양(model_id, model_hash, weights_path, generate)을 가진다.
  MockEngine      모의 모델. 가중치 역할의 JSON 파일에서 응답 문형을 읽는다(기본, 무거운 의존성 없음).
  HfCausalEngine  공개 소형 언어 모델(GPT-2 계열). transformers·torch 가 있을 때만 쓴다.
  HttpEngine      같은 노드 안 127.0.0.1 서빙(backend.node.serving.app)을 OpenAI 호환 API 로 부른다.
model_hash 는 언제나 가중치 파일(safetensors 또는 모의 JSON)의 SHA-256 이다(FR-NOD-04).

GPT-2 안전 조건(w2-criteria)
  - safetensors 만 읽는다(use_safetensors=True). pickle 가중치는 받지 않는다.
  - trust_remote_code=False, local_files_only=True(기동 중 내려받지 않는다). 내려받기는 fetch 도구만 한다.
  - 리비전을 고정하고(PINS), 내려받은 파일의 SHA-256 을 고정값과 대조한다.
  - 탐욕 디코딩(do_sample=False), 출력 32~64 토큰, 입력은 마지막 256 토큰까지만.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Protocol

import httpx

from backend.common import http as safe_http
from backend.node.weights import weights_sha256

log = logging.getLogger("n2sf.node.serving")

MAX_PROMPT_TOKENS = 256
MIN_NEW_TOKENS, MAX_NEW_TOKENS, DEFAULT_NEW_TOKENS = 32, 64, 48
WEIGHTS_FILE = "model.safetensors"
MODEL_FILES = ("config.json", "generation_config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt")


@dataclass(frozen=True)
class Pin:
    name: str
    repo_id: str
    revision: str
    weights_sha256: str
    weights_bytes: int
    license: str


# 2026-12-04 기준 Hugging Face 공개 저장소의 고정 커밋과 model.safetensors 해시(LFS oid)
PINS = {
    "gpt2": Pin("gpt2", "openai-community/gpt2", "607a30d783dfa663caf39e06633721c8d4cfcd7e",
                "248dfc3911869ec493c76e65bf2fcf7f615828b0254c12b473182f0f81d3a707", 548105171, "MIT"),
    "distilgpt2": Pin("distilgpt2", "distilbert/distilgpt2", "2290a62682d06624634c1f46a6ad5be0f47f38aa",
                      "e1ff18884359fe8beb795a5f414feb85a6ce3d929ad019c0d958c039d2b94a1b", 352824413, "Apache-2.0"),
}


class Engine(Protocol):
    model_id: str

    @property
    def model_hash(self) -> str: ...

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str: ...


def clamp_tokens(n: int | None) -> int:
    return DEFAULT_NEW_TOKENS if n is None else max(MIN_NEW_TOKENS, min(MAX_NEW_TOKENS, int(n)))


def validate_messages(messages: object) -> list[dict]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages")
    out = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in ("system", "user", "assistant") or not isinstance(m.get("content"), str):
            raise ValueError("messages")
        out.append({"role": m["role"], "content": m["content"]})
    return out


class MockEngine:
    def __init__(self, weights_path: Path, model_id: str | None = None) -> None:
        self.weights_path = Path(weights_path)
        self._w = json.loads(self.weights_path.read_text(encoding="utf-8"))
        self.model_id = model_id or self._w["model_id"]
        self.kind = "mock"

    @cached_property
    def model_hash(self) -> str:
        return weights_sha256(self.weights_path)

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        user = messages[-1]["content"]
        docs = user.count("[자료 ")
        first_line = next((line for line in user.splitlines() if line.strip()), "")
        return self._w["template"].format(chars=len(user), docs=docs, first_line=first_line[: self._w["first_line_max"]])


def transformers_available() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError:
        return False
    return True


def render_prompt(messages: list[dict]) -> str:
    """GPT-2 는 대화 형식을 모르므로 역할 표시를 붙인 평문으로 잇는다."""
    lines = [f"{m['role'].capitalize()}: {m['content'].strip()}" for m in messages]
    return "\n".join(lines) + "\nAssistant:"


class HfCausalEngine:
    def __init__(self, model_dir: Path, model_id: str, pin: Pin | None = None, verify: bool = True) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.model_dir = Path(model_dir)
        self.weights_path = self.model_dir / WEIGHTS_FILE
        if not self.weights_path.is_file():
            raise FileNotFoundError(f"safetensors 가중치가 없다: {self.weights_path}")
        self.model_id = model_id
        self.kind = "hf"
        self._hash = weights_sha256(self.weights_path)
        if verify and pin is not None and self._hash != pin.weights_sha256:
            raise ValueError(f"가중치 해시가 고정값과 다르다({pin.name})")
        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, local_files_only=True, trust_remote_code=False)
        self.tokenizer.truncation_side = "left"
        self.model = AutoModelForCausalLM.from_pretrained(self.model_dir, local_files_only=True, trust_remote_code=False, use_safetensors=True)
        self.model.eval()

    @property
    def model_hash(self) -> str:
        return self._hash

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        n = clamp_tokens(max_new_tokens)
        enc = self.tokenizer(render_prompt(messages), return_tensors="pt", truncation=True, max_length=MAX_PROMPT_TOKENS)
        with self._torch.inference_mode():
            out = self.model.generate(
                **enc,
                do_sample=False,
                num_beams=1,
                max_new_tokens=n,
                min_new_tokens=min(MIN_NEW_TOKENS, n),
                pad_token_id=self.tokenizer.eos_token_id,
            )
        return self.tokenizer.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()


class HttpEngine:
    """같은 노드 안 서빙을 부른다. 127.0.0.1 주소만 받는다."""

    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        host = httpx.URL(base_url).host
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("서빙 주소는 루프백만 쓴다")
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=timeout)
        info = safe_http.request(self._client, "GET", f"{self.base_url}/v1/models").json()["data"][0]
        self.model_id = info["id"]
        self._hash = info["model_hash"]
        self.kind = "http"

    @property
    def model_hash(self) -> str:
        return self._hash

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        body = {"model": self.model_id, "messages": messages, "max_tokens": clamp_tokens(max_new_tokens)}
        r = safe_http.request(self._client, "POST", f"{self.base_url}/v1/chat/completions", json=body)
        if r.status_code != 200:
            raise RuntimeError(f"serving {r.status_code}")
        return r.json()["choices"][0]["message"]["content"]


def load_engine(backend: str, *, weights: Path | None = None, model_dir: Path | None = None, model_id: str | None = None,
                pin_name: str | None = None, serving_url: str | None = None, fallback_weights: Path | None = None) -> Engine:
    """backend: mock | gpt2 | http. gpt2 인데 transformers 가 없거나 가중치가 없으면 모의 모델로 내려간다."""
    if backend == "http" or serving_url:
        return HttpEngine(serving_url or "")
    if backend == "gpt2":
        pin = PINS.get(pin_name or "gpt2")
        if model_dir is not None and Path(model_dir, WEIGHTS_FILE).is_file() and transformers_available():
            return HfCausalEngine(Path(model_dir), model_id or (pin.name if pin else "gpt2"), pin)
        log.warning("GPT-2 서빙을 쓸 수 없어(의존성 또는 가중치 없음) 모의 모델로 내려간다")
        if fallback_weights is None:
            raise RuntimeError("모의 모델 파일이 필요하다")
        return MockEngine(fallback_weights)
    if weights is None:
        raise RuntimeError("모의 모델 파일이 필요하다")
    return MockEngine(weights, model_id)
