# deploy — 배포물

| 폴더 | 내용 |
|---|---|
| `single-vm/` | 단일 VM: 기존 22건 회귀 환경(`docker-compose.yml`) + pathmon·control·keycloak. 호스트에서 core 를 직접 부를 때만 더하는 선택 덮어쓰기 |
| `vm/gw`, `vm/term`, `vm/relay`, `vm/node` | 다중 VM: VM 별 Compose 덮어쓰기(macvlan, 고정 주소, extra_hosts), `.env.example`, gw 의 sysctl·Docker daemon.json |
| `vm/common/` | 다섯 VM 공통 호스트 파일: nftables 기본 차단 규칙(`guard.nft`, `n2sf-guard.service`), 무차별 모드 서비스, netplan, 시계 맞추기, 도달 확인(`probe.py`) |
| `vm/sim/` | 다중 VM **모의**(Docker Desktop 한 대에서): macvlan 을 브리지로 바꾸는 덮어쓰기, 모의용 `.env`, gw 호스트 모의(`guard.yml`), 도구 이미지 |
| `virtualbox/` | VM 복제·망 연결·관리망(host-only) 생성 PowerShell, 점검, 결과 세기 |
| `compose.gpt2.yml` | 선택: 노드를 공개 소형 언어 모델(gpt2 고정 리비전)로 돌리는 덮어쓰기 |
| `check.sh` | 정적 검사: 모든 조합을 `docker compose config` 로 읽는다(Docker 데몬 불필요) |

## 주소(다중 VM 결과보고서 6-3 실측값 + 이번 추가)

| 망(VirtualBox) | 대역 | VM · 컨테이너 = 주소 |
|---|---|---|
| n2sf-pub (zone_a) | 10.10.1.0/24 | gw·gateway_core = .10, gw·keycloak = .11(추가, `--profile iam`), term-1 = .21, term-2 = .22 |
| n2sf-ext (relay_net) | 10.20.1.0/24 | gw·gateway_egress = .10, relay = .20 |
| n2sf-cloud (zone_c) | 10.30.1.0/24 | relay = .20, node = .30 |
| gw 안 zone_b(Docker 내부망, 브리지 이름 `n2sf-zb`) | Docker 가 정함 | core, egress, node_int, dlp(8085), pathmon(8086), control(8087) |
| n2sf-mgmt (host-only) | 192.168.60.0/24 | PC = .1, gw·control = .10, 게이트웨이 표기 .254(아무에게도 주지 않음) |
| NAT(어댑터 1) | - | 관리 SSH 전용 127.0.0.1:2231(gw)~2235(node) |

두 망에 동시에 닿는 VM 은 gw 하나다. gw 운영체제는 패킷을 넘기지 않는다(`ip_forward=0`, Docker `ip-forward: false`, n2sf_guard 기본 차단). 관리망에는 control 만 붙고, 업무망·외부망에서는 닿지 않는다(E07). relay·node 의 시험 관측 기록은 PC 가 SSH 로 읽어 관리망 control 로 올린다(IF-NET-07). 경계 VM 과 외부 VM 사이에 새 경로는 없다.

### 단일 PC 의 관리망(R2-M4)

단일 PC(`docker-compose.yml`)에서는 control 을 internal 망(zone_b, mgmt)에만 붙이고, 호스트 127.0.0.1:8087 은 열쇠·상태가 없는 TCP 중계 `control_gate`(lab.tools.tcp_gate)가 `mgmt_edge` 망에서 받아 control:8087 로 넘긴다. 실측 근거: Docker 의 internal 망은 포트를 공개하지 못하고(`ports` 가 무시됨), Docker Desktop 에서는 브리지의 마스커레이드를 꺼도 컨테이너가 바깥(1.1.1.1:443)에 닿았다. 그래서 바깥에 닿을 수 있는 망에는 중계만 두고, control 은 바깥으로 나가지 못한다(`scripts/docker_check.sh` 가 control 안에서 1.1.1.1:443·8.8.8.8:53 이 막힘을 확인). 다중 VM 에서는 control 이 host-only 관리망에 직접 붙으므로 `control_gate` 를 띄우지 않는다.

## VM 별로 받는 열쇠(R2-M7)

provision 은 관리 PC 한 곳에서 전체 상태를 만들고, `python -m lab.tools.vm_state split --master state --out <폴더>` 로 VM 별 폴더를 나눠 각 VM 의 `state/` 로 보낸다. 표는 `python -m lab.tools.vm_state table` 의 출력이고, 구성요소 배치의 정본은 `lab/tools/provision.py` 의 `KEY_PLACEMENT` 다(시험 KS01·OP13).

| 받는 곳 | 비밀 파일(상태 폴더 기준) |
|---|---|
| gw | `control/keys/actor_hmac.json`, `control/keys/delegation_signing.json`(r2-dev-b), `control/keys/resume_signing.json`(r2-dev-c, 재개 전용), `core/keys/boundary_shared_signing.json`(r2-dev-a, 기관 공용 경계 키), `core/keys/core_to_egress.json`, `core/keys/hmac_key.json`, `core/keys/inst_cert_signing.json`, `core/keys/store_key.json`(r2-dev-b, 저장소 봉인), `core/keys/telemetry.json`, `dlp/keys/dlp_hmac.json`, `egress/keys/core_to_egress.json`, `egress/keys/telemetry.json`, `iam/keycloak.env`(r2-dev-c, lab 계정 비밀번호, `--profile iam` 일 때만), `node_int/evidence_signing.json`, `pathmon/keys/telemetry.json` |
| term-1·term-2 | `terminal/keys/user-001.json` |
| relay | 없음 |
| node | `node/evidence_signing.json`, `node/ohttp_private.json` |
| 관리 PC(어느 VM 에도 보내지 않음) | `admin/keys/policy_signing.json`(정책 묶음 서명, 호스트 도구 `lab.tools.policy` 만), `issuer/issuer_key.json`(시험 발급자. Keycloak 을 쓰면 쓰지 않음) |

공개 검증 자료(`rings/*.json`, `oidc/jwks.json` 등)는 각 구성요소 폴더에 함께 들어 있다. 재개 검증 링 `rings/policy_resume.json`(core·pathmon·control)에는 재개 전용 열쇠만 있고, 정책 묶음 열쇠가 섞이면 서비스가 기동하지 않는다.

## 이관 절차(열쇠·형식이 바뀐 판으로 올릴 때)

r2-dev-a·b·c 에서 열쇠 파일(기관 공용 경계 키, 저장소 봉인 열쇠, 위임 열쇠, 재개 전용 열쇠, Keycloak 비밀번호)과 저장 형식(정책 묶음 판 4 의 발행 번호, 상태 파일 판 3 의 해시 사슬, 봉인 저장소)이 바뀌었다. 옛 상태 폴더를 고쳐 쓰지 않는다. **새 상태 디렉터리로 다시 프로비저닝하고 모든 구성요소를 함께 전환한다.**

1. 모든 VM 에서 서비스를 내린다(`docker compose down`). gw 는 서비스 → 저장소 닫기 순서.
2. 관리 PC 에서 새 폴더로 provision 하고 VM 별로 나눈다: `python -m lab.tools.provision --out state_new` → `python -m lab.tools.vm_state split --master state_new --out dist_state` → `python -m lab.tools.vm_state check --root dist_state`.
3. 각 VM 의 옛 `state/` 를 통째로 옮겨 두고(`mv state state_old`), `dist_state/<vm>/` 을 `state/` 로 복사한다. gw에서 `sudo mkdir -p secure/sealed_audit`를 실행한다. Linux VM 에서는 컨테이너가 uid 10001 로 돌므로 쓰기 폴더의 소유자를 맞춘다. gw `sudo chown -R 10001:10001 state/policy_status state/control_data state/runtime secure/sealed_audit`, relay·node `sudo chown -R 10001:10001 state/obs state/runtime`.
4. 이미지를 다시 만들고(`docker compose build`) 모든 VM 을 같은 판으로 함께 올린다. 한 VM 만 새 판이면 서명·형식이 맞지 않아 닫힌다(실패는 외부로 보내지 않는다).

서비스 이미지의 기본 목표는 `runtime`이다. 단말 실습은 `terminal`, C08 실습은 릴레이의 `relay-test`에서만 실행한다. 실습을 마친 릴레이에는 `N2SF_RELAY_TARGET=runtime`, `N2SF_RELAY_IMAGE=n2sf-relay:local`로 서비스 이미지를 지정한다. 시험 발급·프로비저닝은 관리 호스트에서 실행한다.

기존 감사 폴더의 행을 계속 읽으려면 기존 봉인 열쇠와 함께 `S_STORE`로 기존 경로를 지정한다. 3판 사슬과 마지막 표식은 함께 보관한다. 새 열쇠를 발급한 환경에서는 새 감사 폴더를 사용한다. core·pathmon·control은 정지·재개 파일을 함께 쓰며, 묶음 및 재개 서명은 각 공개키로 검증한다.

기존 정책 상태를 이어 쓰는 배포에서는 서비스가 중지된 동안 `state/policy_live/policy_status.json`을 `state/policy_status/policy_status.json`으로 옮기고 재개 검증 키와 서비스 런타임 표식을 함께 보존한다. 컨테이너의 `/policy`는 읽기 전용이고 `/data/policy-status`는 정지·재개 기록용이다. 호스트에서 직접 띄울 때도 `N2SF_POLICY_LIVE_DIR`과 `N2SF_POLICY_STATUS_DIR`을 따로 지정한다.

봉인 저장소의 마지막 표식 뒤 완전한 행 한 개는 기동 시 순번·직전 해시·AEAD 검증을 통과하면 자동으로 반영된다. 쓰다 끊긴 끝줄이 있으면 core를 정지하고 저장소 전체를 백업한 뒤 다음 복구 방법 중 하나를 실행한다. 호스트 명령의 첫 경로는 `S_STORE`에 맞춘다. 서비스 이미지는 같은 Compose 프로젝트의 감사 볼륨과 열쇠 마운트를 사용한다. core와 복구 도구는 같은 폴더를 동시에 열 수 없다. 사슬 중간이 변조되었거나 행이 누락되면 검증된 백업을 확인한다.

```sh
docker compose stop gateway_core
# core와 같은 파일 잠금을 사용하는 Linux 호스트에 파이썬 환경이 있는 경우
python -m backend.gateway.core.repair_records ./secure/sealed_audit ./state/core/keys/store_key.json
# 서비스 이미지로 복구하는 경우
MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -T gateway_core \
  python -m backend.gateway.core.repair_records /data/audit /state/keys/store_key.json
# 복구가 성공한 경우
docker compose start gateway_core
```

Windows Docker Desktop에서는 서비스 이미지로 복구한다. 봉인 저장소의 잠금 폴더는 첫 개방 시 파일 잠금 환경을 기록한다. 같은 환경에서는 프로세스가 종료되면 다시 열 수 있다. core는 기동 시 사용 중인 잠금을 `N2SF_STORE_LOCK_WAIT_SECONDS`(기본 5초, 0이면 즉시 거부) 동안 다시 시도한다. 복구 도구는 즉시 거부한다.

잠금 환경이 다르다는 오류가 나면 core와 실행 중인 복구 도구를 끄고 감사 폴더를 백업한 뒤 `.verdict-store.lock` 폴더를 옮기고(삭제하지 않는다) core와 같은 환경에서 다시 연다. 백업·이관 때 `.verdict-store.lock`은 복사하지 않는다. Windows와 Linux 사이의 저장소 이관은 core를 중지하고 백업한 뒤 봉인 파일과 숨김 사슬 표식을 새 경로에 복사해 진행한다.

`/healthz`의 `ok`를 확인한다. 쓰기 실패 래치나 미완료 PC02 정지가 남으면 `ok=false`이며 Compose도 비정상으로 표시한다. `N2SF_STORE_RECHECK_SECONDS`(기본 5초)가 지나면 `/healthz`가 봉인 사슬을 읽기 전용으로 재검증하고 성공 시 쓰기 실패 래치를 해제한다. 관제의 텔레메트리 전달 표에서 봉인 저장소 쓰기 실패 여부와 PC02 미완료 수를 확인할 수 있다.

Keycloak의 개발 모드, 내장 DB, 공개 클라이언트의 직접 비밀번호 발급은 `iam` 실습 설정이다. 운영 발급자의 서명 키 지문은 독립 경로로 받아 고정한다. 검증 스크립트는 지정된 지문을 대조하고 다른 지문을 주면 같은 서명 토큰이 거부되는지 확인한다.
5. 전환을 확인하고 조직의 보존 절차에 따라 `state_old/`와 이전 감사 저장소를 보관한다. 예전 감사 파일을 읽는 동안에는 이전 봉인 열쇠가 필요하다.

## 다중 VM 모의(실제 VM 이 아님)

`bash scripts/multivm_sim.sh` 는 이 PC 의 Docker Desktop 한 대에서 VM 하나를 compose 프로젝트 하나(`n2sf-sim-gw`·`-term`·`-relay`·`-node`)로 흉내 낸다. VM 덮어쓰기(`vm/<vm>/compose.override.yml`)와 `.env.example` 은 그대로 쓰고, `vm/sim/<vm>.yml` 이 macvlan 망만 같은 대역·고정 IP 의 Docker **internal 브리지**로 바꾼다(Docker Desktop 의 macvlan 은 호스트 LAN·VirtualBox 망에 붙지 않는다). 각 프로젝트에는 `vm_state split` 으로 나눈 그 VM 의 상태 폴더만 붙고, 스크립트가 다른 VM·관리 PC 의 열쇠가 없음을 확인한 뒤 모의 위에서 22건을 돌린다. `guard.nft` 는 gw 호스트를 흉내 낸 NET_ADMIN 컨테이너(같은 NIC 이름, 포워딩 켬)에 `nft -c -f` 로 검사하고 실제로 적용해 허용·금지 흐름을 probe 로 확인한다.

모의와 실제 VM 의 차이: 커널·VM 이 하나(Docker Desktop 의 WSL2 VM)이고, VirtualBox 어댑터·macvlan·무차별 모드·NAT 포트 전달·시계 차이·VM 별 디스크 암호화가 없다. 모의의 internal 브리지는 대역 밖 주소의 넘기기를 Docker 가 먼저 막으므로, guard 자체의 넘기기 차단은 internal 이 아닌 두 망(NAT 자리, 새 NIC 자리)에서 따로 보인다. gw 호스트 모의의 netfilter 는 앱 컨테이너 경로에 끼지 않는다(실제 VM 에서도 macvlan 주소는 호스트 netfilter 를 지나지 않는다). 실제 VM 검증은 `virtualbox/` 와 VM 별 README 의 순서를 따른다.

`vm/sim/guard.yml`의 NET_ADMIN 컨테이너는 호스트 방화벽 규칙을 확인하는 모의 전용이다. A01은 별도의 앱 경로에서 확인한다.

## 고친 여섯 곳

`virtualbox/README.md` 의 표에 가이드 원문, 실제로 필요했던 것, 반영 파일을 적었다.

## 올리는 순서

1. 원본 VM: 단일 VM 22건 일치 확인 → `bash deploy/vm/common/install-host.sh` → 스냅샷 `single-vm-verified`.
2. PC: `deploy/virtualbox/create-vms.ps1` → `check-vms.ps1` → 다섯 대 켜기.
3. PC: 위 '이관 절차' 2번으로 VM 별 상태를 만들어 각 VM 으로 보낸다(관리 PC 전용 열쇠는 보내지 않는다).
4. 각 VM: `deploy/vm/<역할>/README.md` 순서. gw 는 저장소를 연 뒤 서비스, 나머지는 순서 상관없음.
5. PC: 시나리오 실행기(다중 VM 가이드 Phase 8), 관측 수집기(`python -m lab.tools.collect_observations --mode vm ...`).

## 검사

```bash
bash deploy/check.sh          # 정적(데몬 불필요)
bash scripts/docker_check.sh  # 단일 PC Docker 실검증(22·15·경로표·화면)
bash scripts/iam_check.sh     # Keycloak 실검증(--profile iam)
bash scripts/multivm_sim.sh   # 다중 VM 모의
```

중단된 Docker Compose, Keycloak, 다중 VM 검증은 실행을 종료한 뒤 각각 `bash scripts/docker_check.sh --down`, `bash scripts/iam_check.sh --down`, `bash scripts/multivm_sim.sh --down`으로 정리한다. 각 명령은 실행 소유 표식이 일치하는 컨테이너와 망을 정리한다. 자원이 없으면 소유 표식 기록 전에 남은 빈 검증 폴더도 정리할 수 있다. 이미 정리가 끝난 경우에는 `정리할 것 없음`과 함께 종료 0을 반환한다.

`check.sh` 는 `single-vm`, `single-vm+iam`, `single-vm+ops`, `single-vm+gpt2`, `gw`, `term`, `relay`, `node`, `node+gpt2`, `gw+sim`, `term+sim`, `relay+sim`, `node+sim`, `sim-guard` 가 모두 `정상` 이고, VM 별 서비스가 gw(control dlp gateway_core gateway_egress keycloak node_int pathmon), term(terminal), relay(relay), node(node) 로 나와야 한다.
