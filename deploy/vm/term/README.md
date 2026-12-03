# deploy/vm/term — 업무 단말 VM(term-1, term-2)

| 항목 | 값 |
|---|---|
| VM | n2sf-term1(SSH 127.0.0.1:2232), n2sf-term2(2233). CPU 1, 메모리 1024MB |
| 어댑터 | 1 NAT, 2 n2sf-pub(enp0s8) |
| 컨테이너 | terminal 10.10.1.21(term-1) / 10.10.1.22(term-2) |
| 파일 | `compose.override.yml`, `.env.example`, 공통 `../common/guard.nft` |

## 올리는 순서

```bash
cd ~/n2sf-lab
cp deploy/vm/term/.env.example .env            # term-2 는 N2SF_TERM_ADDR=10.10.1.22
sudo systemctl enable --now n2sf-guard         # gw·term 만 켠다
# 이 VM 에는 state/terminal 과 state/issuer 만 남긴다(나머지 state/* 와 secure 는 지운다)
bash deploy/vm/common/clock-sync.sh
docker compose up -d
```

## 확인 명령

```bash
docker compose config --quiet && echo "term 정상"
docker compose config | grep parent                       # enp0s8 한 줄
docker compose ps --format '{{.Service}} {{.State}}'      # terminal running 만
docker compose exec terminal python -m lab.tools.netcheck      # 마지막 줄 "결과: 격리 정상"
docker compose exec terminal python /tmp/probe.py 10.10.1.10 10.10.1.11 10.20.1.10 10.20.1.20 10.30.1.30 192.168.60.10
# 10.10.1.10(core)·10.10.1.11(keycloak, gw 에서 --profile iam 일 때)만 닿음, 나머지는 막힘(192.168.60.10 control 은 관리망 전용, E07)
```

이미지에는 deploy/ 가 들어 있지 않으므로 probe.py 는 `docker compose cp deploy/vm/common/probe.py terminal:/tmp/probe.py` 로 넣은 뒤 `/tmp/probe.py` 로 실행한다.
