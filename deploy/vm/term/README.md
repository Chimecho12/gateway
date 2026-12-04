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
# 이 VM 에는 state/terminal 만 남긴다(state/issuer 를 포함한 나머지 state/* 와 secure 는 지운다, R2-H1)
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

## 토큰(R2-H1)

이 VM 에는 시험 발급자 비밀 JWK 가 없다. 토큰은 단말 밖에서 받아 실행 때만 넘긴다.

```bash
# 호스트 PC(provision 을 돌린 곳, state/issuer 가 있는 곳)에서 짧은 수명 토큰을 만든다
python -m lab.tools.token --role user --ttl 900            # 한 줄 출력
# 단말 VM 에서는 실행 때만 넘긴다(파일·셸 기록에 남기지 않는다)
docker compose exec -T -e N2SF_TOKEN="<위 토큰>" terminal python3 -m lab.terminal.run A01
```

Keycloak(--profile iam)을 쓰면 단말 사용자가 Keycloak 에서 받은 토큰을 같은 `N2SF_TOKEN` 으로 넘긴다.
토큰이 없으면 단말 클라이언트는 "토큰 없음" 으로 끝난다(종료 코드 2).

이미지에는 deploy/ 가 들어 있지 않으므로 probe.py 는 `docker compose cp deploy/vm/common/probe.py terminal:/tmp/probe.py` 로 넣은 뒤 `/tmp/probe.py` 로 실행한다.
