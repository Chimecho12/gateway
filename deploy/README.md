# deploy — 배포물

| 폴더 | 내용 |
|---|---|
| `single-vm/` | 단일 VM: 기존 22건 회귀 환경(`docker-compose.yml`) + pathmon·control·keycloak. 호스트에서 공격·관제 시나리오를 돌릴 때 더하는 덮어쓰기 |
| `vm/gw`, `vm/term`, `vm/relay`, `vm/node` | 다중 VM: VM 별 Compose 덮어쓰기(macvlan, 고정 주소, extra_hosts), `.env.example`, gw 의 sysctl·Docker daemon.json |
| `vm/common/` | 다섯 VM 공통 호스트 파일: nftables 차단 규칙(`guard.nft`, `n2sf-guard.service`), 무차별 모드 서비스, netplan, 시계 맞추기, 도달 확인 |
| `virtualbox/` | VM 복제·망 연결·관리망(host-only) 생성 PowerShell, 점검, 결과 세기 |
| `compose.gpt2.yml` | 선택: 노드를 공개 소형 언어 모델(gpt2 고정 리비전)로 돌리는 덮어쓰기 |
| `check.sh` | 정적 검사: 모든 조합을 `docker compose config` 로 읽는다(Docker 데몬 불필요) |

## 주소(다중 VM 결과보고서 6-3 실측값 + 이번 추가)

| 망(VirtualBox) | 대역 | VM · 컨테이너 = 주소 |
|---|---|---|
| n2sf-pub (zone_a) | 10.10.1.0/24 | gw·gateway_core = .10, gw·keycloak = .11(추가, `--profile iam`), term-1 = .21, term-2 = .22 |
| n2sf-ext (relay_net) | 10.20.1.0/24 | gw·gateway_egress = .10, relay = .20 |
| n2sf-cloud (zone_c) | 10.30.1.0/24 | relay = .20, node = .30 |
| gw 안 zone_b(Docker 내부망) | Docker 가 정함(172.18.0.x) | core, egress, node_int, dlp(8085), pathmon(8086), control(8087) |
| n2sf-mgmt (host-only) | 192.168.60.0/24 | PC = .1, gw·control = .10, 게이트웨이 표기 .254(아무에게도 주지 않음) |
| NAT(어댑터 1) | - | 관리 SSH 전용 127.0.0.1:2231(gw)~2235(node) |

두 망에 동시에 닿는 VM 은 gw 하나다. gw 운영체제는 패킷을 넘기지 않는다(`ip_forward=0`, Docker `ip-forward: false`, n2sf_guard forward drop). 관리망에는 control 만 붙고, 업무망·외부망에서는 닿지 않는다(E07). relay·node 의 시험 관측 기록은 PC 가 SSH 로 읽어 관리망 control 로 올린다(IF-NET-07). 경계 VM 과 외부 VM 사이에 새 경로는 없다.

## 고친 여섯 곳

`virtualbox/README.md` 의 표에 가이드 원문, 실제로 필요했던 것, 반영 파일을 적었다.

## 올리는 순서

1. 원본 VM: 단일 VM 22건 일치 확인 → `bash deploy/vm/common/install-host.sh` → 스냅샷 `single-vm-verified`.
2. PC: `deploy/virtualbox/create-vms.ps1` → `check-vms.ps1` → 다섯 대 켜기.
3. 각 VM: `deploy/vm/<역할>/README.md` 순서. gw 는 저장소를 연 뒤 서비스, 나머지는 순서 상관없음.
4. PC: 시나리오 실행기(다중 VM 가이드 Phase 8), 관측 수집기(`python -m lab.tools.collect_observations --mode vm ...`).

## 정적 검사

```bash
bash deploy/check.sh
```

`single-vm`, `single-vm+iam`, `single-vm+ops`, `single-vm+gpt2`, `gw`, `term`, `relay`, `node`, `node+gpt2` 가 모두 `정상` 이고, VM 별 서비스가 gw(control dlp gateway_core gateway_egress keycloak node_int pathmon), term(terminal), relay(relay), node(node) 로 나와야 한다.
