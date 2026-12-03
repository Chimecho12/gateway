# deploy/vm/node — 외부 AI 노드 VM

| 항목 | 값 |
|---|---|
| VM | n2sf-node(SSH 127.0.0.1:2235). CPU 1, 메모리 1024MB(gpt2 를 쓰면 2048MB 권장) |
| 어댑터 | 1 NAT, 2 n2sf-cloud(enp0s8) |
| 컨테이너 | node 10.30.1.30(zone_c) |
| 파일 | `compose.override.yml`, `.env.example`, 선택 `../../compose.gpt2.yml` |

## 올리는 순서

```bash
cd ~/n2sf-lab
cp deploy/vm/node/.env.example .env
# 이 VM 에는 state/node 와 state/obs 만 남긴다(나머지 state/* 와 secure 는 지운다)
bash deploy/vm/common/clock-sync.sh
docker compose up -d
```

공개 소형 언어 모델(gpt2)로 돌릴 때(선택, FR-LAB-07):

```bash
# 인터넷이 되는 원본 VM 또는 PC 에서 고정 리비전 가중치를 받는다(해시가 다르면 지운다)
python -m backend.node.serving.fetch gpt2 --out lab/models/hf/gpt2
python -m backend.node.serving.fetch distilgpt2 --out lab/models/hf/distilgpt2   # R01 용 승인되지 않은 모델
docker build -f Dockerfile.node -t n2sf-node:local .
# .env 의 COMPOSE_FILE 에 :deploy/compose.gpt2.yml 을 더하고 다시 켠다
docker compose up -d node
# gw 에서 gpt2 해시를 승인 목록에 넣은 정책 판을 적용한다
python -m lab.tools.policy apply gpt2 --live state/policy_live
```

## 확인 명령

```bash
docker compose config --quiet && echo "node 정상"
docker compose config | grep parent                                    # enp0s8 한 줄
docker compose exec node python -m lab.tools.ctl node state            # mode normal, 확인서 없는 요청 꺼짐
docker compose exec node python -m lab.tools.ctl modes                 # 훅 목록
docker compose exec node python -c "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8083/healthz').read())"
```

훅 전환(R01~R04)은 이 VM 의 SSH 세션에서만 한다. 경계 VM·대시보드에는 바꾸는 API 가 없다.
