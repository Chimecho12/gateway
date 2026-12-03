# node/serving — 노드 안 모델 서빙(FR-LAB-06·07, IF-API-10)

노드 VM 안 127.0.0.1 에서만 듣는 OpenAI 호환 최소 API(`POST /v1/chat/completions`)와 엔진. 노드 서비스(`lab/services/node_app.py`)는 엔진을 직접 부르거나(`N2SF_MODEL_BACKEND`) 이 서빙을 HTTP 로 부른다(`N2SF_NODE_SERVING_URL`, 루프백만).

| 파일 | 내용 |
|---|---|
| `engine.py` | `MockEngine`(모의 모델, 기본), `HfCausalEngine`(gpt2·distilgpt2 고정 리비전), `HttpEngine`(루프백 서빙), `load_engine`(실패하면 모의 모델로 물러남), `PINS` |
| `app.py` | `/healthz`, `/v1/models`, `/v1/chat/completions`(64KiB 이하, 같은 입력이면 같은 id) |
| `__main__.py` | `python -m backend.node.serving --backend mock|gpt2 --model-dir DIR --port 8089`(호스트는 루프백만 허용) |
| `fetch.py` | `python -m backend.node.serving.fetch gpt2 --out lab/models/hf/gpt2`(고정 리비전, safetensors 해시 대조, 틀리면 지움) |

## 안전 설정

- safetensors 만 읽고 `trust_remote_code=False`, `local_files_only=True`. 기동 중에는 내려받지 않는다.
- greedy(`do_sample=False`), 출력 32~64 토큰, 입력은 마지막 256 토큰까지.
- `model_hash` 는 가중치 파일의 SHA-256. 승인 모델 해시(정책 묶음)와 비교된다(D-DRF).
- R01 훅(`model_swap`)은 gpt2 일 때 distilgpt2, 모의 모델일 때 `lab/models/mock-llm-2.weights.json` 으로 처리한다.
- 무거운 의존성은 `requirements-node.txt`, `Dockerfile.node` 에만 있다. 가중치는 저장소에 넣지 않는다(`.gitignore`).
- 고정 판·해시·라이선스는 `docs/versions.md`.

## 응답 예

```json
{"id": "chatcmpl-1f0c...", "object": "chat.completion", "model": "gpt2",
 "choices": [{"index": 0, "message": {"role": "assistant", "content": "..."}, "finish_reason": "length"}]}
```

`GET /v1/models` 는 `{"object": "list", "data": [{"id": "gpt2", "object": "model", "model_hash": "248dfc39..."}]}` 이다.

시험: `testkit/scenarios/test_serving.py`(기본 3건, heavy 2건: EV04 같은 입력 10회 같은 출력, distilgpt2 해시 다름).
