# 시연 절차서(발표 4분)와 화면 띄우기

관리 대시보드(관리망 전용, IF-UI-02)와 경로 관제 대시보드(IF-UI-03·04)로 판정 기록, 흐름도의 OHTTP 표시, 시험 관측, 처리 출처 위반 뒤 자동 정지와 승인 재개, 평문 격하 차단을 차례로 보인다.
OHTTP의 기관 밖 구간 비연결·비귀속에는 조건 C1~C4(부록 9)가 필요하다. 조건 C1~C4 아래에서, 경로 ③ 은 노드에 외부용 확인서 v2(공용 경계 키 서명)만 보내고 게이트웨이가 노드 처리 증거와 커밋먼트를 검증한다. O01 은 관측 기준 2판으로 기준 충족이다(1판 기준으로는 미충족, 이전 기준 열).

## 1. 로컬에서 전체 띄우기(Docker 없이)

```bash
# 저장소 루트. Windows Git Bash 는 .venv/Scripts, Linux 는 .venv/bin
export PATH="$PWD/.venv/Scripts:$PATH"
(cd frontend && npm ci && npm run build)      # 화면 빌드(frontend/dist). control·pathmon 이 /ui/ 에서 낸다
bash scripts/local_up.sh                        # 8080~8087 여덟 서비스, 127.0.0.1 에만 묶임
bash scripts/suite.sh local                     # (선택) 22건 회귀로 판정 기록 채우기
bash scripts/attacks.sh local && bash scripts/path_table.sh local   # (선택) 반입 공격·경로 비교
bash scripts/observe.sh local                   # (선택) O01·O01+·FR-TST-05 축소판, 시험 관측 기록 올리기
```

화면 주소

| 화면 | 주소 | 토큰 |
|---|---|---|
| 관리 대시보드 | http://127.0.0.1:8087/ui/admin/ | 관리자(n2sf-admin) |
| 경로 관제(관리망, 승인·시험 관측 포함) | http://127.0.0.1:8087/ui/pathctl/ | 관리자(n2sf-admin) |
| 경로 관제(경계 VM 내부, 읽기만) | http://127.0.0.1:8086/ui/pathctl/ | 없음("토큰 없이 보기") |

관리자 토큰(시험 발급자, 한 시간). 승인은 재개 요청을 쓴 계정과 다른 관리자가 해야 하므로 두 개를 받아 둔다. 토큰은 호스트(관리 쪽)에서만 발급한다. 단말에는 발급자 열쇠가 없고, 단말 시나리오는 스크립트가 실행 때 넘겨 준 `N2SF_TOKEN` 만 쓴다(R2-H1).

한계: 로컬 모드(scripts/local_up.sh)는 단말·서비스·시험 발급자 열쇠가 한 호스트에 있다. 역할 통제는 호스트 사용자에 대한 보호가 아니며, 단말에서 발급자 열쇠를 뺀 효과(영역 분리)는 Docker·VM 배치에서만 시험한다.

```bash
python -m lab.tools.issuer token --sub admin-001 --role n2sf-admin --ttl 3600   # 관리자 A(재개 요청 작성)
python -m lab.tools.issuer token --sub admin-002 --role n2sf-admin --ttl 3600   # 관리자 B(승인)
```

토큰은 화면의 입력 칸에 붙여 넣는다. 탭의 sessionStorage 에만 남고, 역할 판단은 매 요청 control 이 한다. Keycloak(--profile iam)을 쓰면 realm n2sf 의 관리자 계정으로 받은 액세스 토큰을 넣는다.

### Keycloak 계정(--profile iam, R2-M1·R1-L3)

렐름 `n2sf`(config/iam/n2sf-realm.json)에 네 계정이 있다. 비밀번호는 저장소에 없고, provision 이 무작위로 만든 `state/iam/keycloak.env`(커밋하지 않음)가 가져오기 때 주입한다. 이 값을 화면·로그·보고서에 옮기지 않는다.

| 계정 | 역할 | 단말 클레임 `n2sf_tid` | 쓰임 |
|---|---|---|---|
| lab-user | n2sf-user | TERM-LAB-001 | 일반 단말 요청(A01 등) |
| lab-experimenter | n2sf-user, n2sf-experimenter | TERM-LAB-001 | 서명된 실험 정책 구간의 평문 경로(C02·C06) |
| lab-admin | n2sf-admin, n2sf-user | 없음 | 관리 대시보드, 재개 요청 작성(GOV-POL-01 작성자) |
| lab-admin2 | n2sf-admin, n2sf-user | 없음 | 재개 승인(작성자와 다른 관리자) |

토큰은 공개 클라이언트 `n2sf-terminal`(비밀번호 grant)로 받고, 대상(aud)은 `n2sf-gateway`, 역할은 `realm_access.roles` 다. Keycloak 은 단말 망(zone_a)에서만 닿으므로 terminal 컨테이너 안에서 받는다. 비밀번호는 표준 입력으로만 넘기고 토큰은 셸 변수로만 둔다.

```bash
export MSYS_NO_PATHCONV=1
TID=$(docker compose --profile iam ps -q terminal)
read -rs PW                                                        # 비밀번호(화면에 찍히지 않음)
N2SF_TOKEN=$(printf '%s' "$PW" | docker exec -i "$TID" python3 -m lab.tools.kc_token token --user lab-user); unset PW
export N2SF_TOKEN && docker exec -e N2SF_TOKEN "$TID" python3 -m lab.terminal.run A01
```

core 가 Keycloak 을 발급자로 쓰게 하려면 `N2SF_OIDC_ISSUER=http://keycloak:8080/realms/n2sf`, `N2SF_OIDC_AUDIENCE=n2sf-gateway`, `N2SF_OIDC_JWKS_URL=.../protocol/openid-connect/certs`, `N2SF_OIDC_JWKS_HTTP=1`, `N2SF_OIDC_JWKS_PINS=<python3 -m lab.tools.kc_token pins 출력>`, `N2SF_OIDC_REQUIRE_TID=1` 을 두고 띄운다. `bash scripts/iam_check.sh` 가 이 순서 전체(기동, 지문 고정, 네 계정 토큰, 판정·권한·재개 확인, 정리)를 한다. 관리자 계정은 단말 클레임이 없으므로 화면에서만 쓰고, 단말 요청에는 쓰지 않는다(REQUIRE_TID=1 이면 B-AUT).

### Docker 로 띄워 두고 화면 보기

```bash
N2SF_KEEP_UP=1 bash scripts/docker_check.sh     # 검증(22·15·경로표) 뒤 내리지 않는다. 화면 http://127.0.0.1:8087/ui/admin/ , /ui/pathctl/
python -m lab.tools.issuer token --state .run/docker_check/state/issuer --sub admin-001 --role n2sf-admin --ttl 3600
bash scripts/docker_check.sh --down             # 끝나면 내리고 .run/docker_check 를 지운다
```

docker 모드에서는 control 만 호스트 127.0.0.1:8087 로 열린다(control_gate 중계). 경로 관제의 경계 내부 읽기 화면(8086)은 호스트에서 열리지 않는다.

화면 개발 서버(선택): `cd frontend && npm run dev` → http://127.0.0.1:5173/admin/ , /pathctl/ (127.0.0.1 에만 묶이고 `/v1` 은 control 8087 로 넘긴다).

끝내기: `bash scripts/local_down.sh`. 실험 정책을 바꿨으면 먼저 `python -m lab.tools.policy apply default --live state/policy_live`.

## 2. 발표 4분 순서

준비: 위 1절로 띄우고 `bash scripts/observe.sh local` 을 한 번 돌려 둔다(시험 관측 탭의 결과판). 브라우저 탭 둘(관리 대시보드, 경로 관제)에 관리자 A 토큰을 넣는다. 단말·실험자 명령은 다음 환경을 둔 셸에서 한다.

```bash
export N2SF_STATE="$PWD/state/terminal" N2SF_CORE_URL=http://127.0.0.1:8080 N2SF_CONTROL_URL=http://127.0.0.1:8087
```

| 시각 | 단계 | 하는 일 | 화면에서 보일 것 |
|---|---|---|---|
| 0:00 | 로그인 | `python -m lab.terminal.run A01` (단말이 OIDC 토큰으로 core 에 인증) | 관리 대시보드 판정 기록 맨 위 행: PASS, 인증 단계 통과, 역할 n2sf-user |
| 0:20 | S 라벨 첨부 | `python -m lab.terminal.run B02` (민감 문서를 외부 AI 로) | 판정 기록 새 행: BLOCK, B-GRD |
| 0:40 | DLP B-GRD 와 기본값 칸 | 그 행을 눌러 상세 → 단계 줄의 DLP | B-GRD 의 의미·통제 ID(IF-14)·근거, policy_version·scope_version, "기본값으로 판정된 칸(defaults_used)" 목록 |
| 1:10 | O 자료 요청과 흐름도의 OHTTP | `python -m lab.terminal.run A01` → 경로 관제 흐름도 | egress → 릴레이 A 선: "message/ohttp-req N건 · key_id 1", 릴레이 relay-lab-1. 선을 누르면 '누가 무엇을 보는가'(릴레이: 출발 주소·캡슐 크기·시각). OHTTP 상태 탭: KEM 0x0020(X25519), KDF 0x0001, AEAD 0x0001, 핀 일치 |
| 1:40 | 시험 관측 탭 | 경로 관제 → 시험 관측 | "실제 운영에서는 볼 수 없음" 배너, 릴레이·노드가 본 것 나란히, 릴레이 바이트 비교(① 평문 대 ②③ 캡슐), 2×2 결과판(H a≈1, O0 1/N 근처), AN01, 경로 전환 표 |
| 2:10 | 실험자 콘솔로 R01 | `python -m lab.tools.ctl node mode model_swap` → `python -m lab.terminal.attack send R01` → `python -m lab.tools.ctl node mode normal` | 판정 BLOCK D-DRF. 흐름도 릴레이 → 노드 선 빨강, 요청 추적에서 반입 판정 단계 D-DRF |
| 2:30 | 목적지 자동 정지 | 위험·통제 탭. 이어서 `python -m lab.terminal.run A01` | PC02 발화, 자동 동작 "목적지 정지(PC02)", 흐름도 외부 노드 "목적지 정지". 다음 요청은 BLOCK B-APV |
| 2:50 | 승인 재개 | 위험·통제 → "ext-ai 재개 요청 작성"(관리자 A) → 같은 토큰으로 "승인" → "토큰 바꾸기"로 관리자 B → "승인" | 같은 계정 승인은 GOV-POL-01 거부, 다른 관리자 승인 뒤 정책 서명 키로 재개, 정책 변경 이력에 정지·재개 요청·승인. 화면 조작이 막히면 `python -m lab.terminal.attack resume ext-ai` 가 같은 순서를 명령으로 한다 |
| 3:30 | 평문 격하 B-PTH | `python -m lab.tools.policy apply ohttp_required --live state/policy_live` → `python -m lab.terminal.attack pc01`(평문 경로로 정상 요청 1건) | BLOCK B-PTH, 위험·통제 PC01 발화(정책 판 …-ohttp-req), 판정 기록의 policy_version 이 같은 판 |
| 4:00 | 정리 | `python -m lab.tools.policy apply default --live state/policy_live` | 기본 판에서 외부 송신에 OHTTP 필수 |

말할 것(주장 수위)

- 기본 정책은 외부 송신에 OHTTP를 요구한다. C02·C06을 단독 실행할 때는 `python -m lab.tools.policy apply plain_allowed` 뒤 실행기에 `--experimenter`를 주고 기본 판으로 복귀한다. Keycloak 사용 시에는 `n2sf-user`와 `n2sf-experimenter`가 함께 있는 토큰을 사용한다.
- 시험 관측에서 O01 표의 판정(2판)과 이전 기준(1판) 열을 함께 보인다. 조건 C1~C4 아래에서, 경로 ③ 의 외부 노드는 모든 승인 기관이 같은 값인 공용 경계 키 ID 와 확인서 운반 헤더만 보고, 기관 식별 필드(기관 키 ID, 세션 연쇄, 기관별 판 값, 사용자·단말·요청 참조값)는 보지 않는다. 1판 기준으로 세면 그 두 가지 때문에 미충족이다.
- 2×2 결과판의 O1(현행 확인서)·O2(외부용 확인서)를 함께 보인다. O2 의 귀속 정확도가 1/N 근처인 것은 기관 2곳이 같은 공용 경계 키·릴레이·OHTTP 키 설정을 쓰는 조건에서다. 공용 경계 키는 승인된 기관 수(익명 집합 N)만큼만 가리고, 클라이언트 익명 인증(Privacy Pass 등)은 범위 밖이다.
- 현행 확인서 구성(O1)은 서명된 실험 정책(`python -m lab.tools.policy apply current_certificate`)과 `n2sf-experimenter` 역할이 모두 있을 때만 열린다. 외부 노드는 공용 경계 공개키만 가지므로 실습 스택에서 O1 요청은 노드가 N-SIG 로 거부한다. O1 귀속값은 `testkit.observation.experiment` 가 기관 확인서 공개키를 준 실험 노드로 잰 값이다.
- 자동 정지와 재개: "자동 동작은 닫는 쪽만 한다. 여는 쪽은 다른 관리자 승인과 정책 서명 키 서명을 거친다."
- 근거를 넘는 표현은 쓰지 않는다(목록은 `frontend/shared/claims.ts` 의 BANNED_PHRASES).

## 3. VM 환경에 올릴 때 화면 접속 위치

| 환경 | 관리 대시보드 | 경로 관제 | 비고 |
|---|---|---|---|
| 다중 VM(deploy/vm) | http://192.168.60.10:8087/ui/admin/ | http://192.168.60.10:8087/ui/pathctl/ | PC(192.168.60.1)에서만. 업무망·외부망에서는 닿지 않아야 한다(E07) |
| 단일 VM(deploy/single-vm) | http://127.0.0.1:8087/ui/admin/ | http://127.0.0.1:8087/ui/pathctl/ | VM 안 또는 SSH 포트 전달 |
| 경계 VM 안 | - | http://pathmon:8086/ui/pathctl/ (zone_b 안에서만) | 읽기만, 승인·시험 관측 없음 |

공통 이미지(Dockerfile)에는 frontend/ 와 docs/ 가 들어가지 않는다. `docker-compose.yml` 이 control·pathmon 에 `./frontend/dist:/ui:ro` 를 붙이므로, 호스트(또는 gw VM)에서 `cd frontend && npm ci && npm run build` 를 먼저 해 둔다. 실험 결과 표까지 보이려면 control 에 다음을 더한 override 를 쓴다.

```yaml
services:
  control:
    environment: {N2SF_EXPERIMENTS_DIR: /experiments}
    volumes: ["./docs/observation:/experiments:ro"]
```

시험 관측 기록은 실험자가 호스트에서 수집기로 모아 관리망 control 에 올린다(경계 VM 과 외부 VM 사이에 새 경로를 만들지 않는다).

```bash
python -m lab.tools.collect_observations --mode vm --ssh relay=2234 --ssh node=2235 \
  --ssh-user n2sflab --remote-path n2sf-lab/state/obs --control http://192.168.60.10:8087
```
