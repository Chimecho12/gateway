# pathmon — 경로 관제(8086, 경계 VM 내부망 zone_b)

core·egress 가 보내는 텔레메트리 이벤트 v1(`backend/common/telemetry.py`, w2-dev-a 계약)을 받아 요청별·구간별·릴레이별·목적지별로 모으고, 경로 위험 규칙(부록 11)을 판정한다. 원문·검출값·원 사용자 ID·원 단말 ID 는 받지도 내보내지도 않는다(이벤트에는 기관 HMAC 참조값만 있다).

| 파일 | 내용 |
|---|---|
| `monitor.py` | `EventCollector`(스키마 검사), `PathAggregator`(구간 5개·릴레이·목적지 집계, 요청 추적 최근 1000건), `RiskRuleEngine`(PC01~PC09), `Pathmon` |
| `lab/services/pathmon_app.py` | HTTP 서비스 |

## 규칙(부록 11)

| 규칙 | 구현 | 동작 |
|---|---|---|
| PC01 평문 격하 | 예 | B-PTH 이벤트를 규칙 적중으로 기록(이벤트·정책 판 포함). 차단 자체는 egress TransportGuard 가 이미 했다 |
| PC02 처리 출처 위반 | 예 | 반입 판정 D-FNO 또는 D-DRF 1건이면 목적지 자동 정지(정책 `auto_rules.suspend_on` ∩ {D-FNO, D-DRF}). 상태 파일에 서명 없이 정지만 적는다. 이후 core 가 B-APV 로 차단한다. 재개는 제안만 남기고 control 에서 승인·서명해야 한다 |
| PC03~PC09 | 아니오 | `state: not_implemented` 로 보인다 |

자동 동작은 닫는 쪽(정지·차단)만 할 수 있다. `AutoAction` 은 여는 동작을 만들면 예외를 내고, 여는 동작(`ControlProposal`)은 적용하지 않은 제안으로만 남는다.

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/v1/events` | 이벤트 1건(16KiB 이하). 202 수락, 400 스키마 위반 |
| GET | `/v1/flow` | 구간 5개(`terminal-core`, `core-egress`, `core-node_int`, `egress-relay`, `relay-node`)의 보호 방식·각 지점이 보는 것·건수·판정·코드·`health`(ok/warn/bad), 릴레이·목적지 집계(목적지는 `status` active/suspended) |
| GET | `/v1/requests?limit=50` | 최근 요청 요약(request_ref, last_stage, verdict, codes, dest_id, transport, policy_version) |
| GET | `/v1/requests/{request_ref}` | 요청 추적: 단계별 판정·코드·통제(controls)·지연 |
| GET | `/v1/ohttp` | 키 ID, KEM/KDF/AEAD, 키 설정 해시와 핀 일치 여부, ohttp-req/res 건수, 캡슐 아닌 응답 수 |
| GET | `/v1/rules` | PC01~PC09 상태(idle/triggered/not_implemented), 적중 수, 마지막 코드·정책 판, 목적지 상태 |
| GET | `/v1/actions` | 자동 동작(닫는 쪽)과 재개 제안 |
| GET | `/v1/alerts` | 규칙 적중 기록 |
| GET | `/healthz` | 상태 |
| GET | `/v1/pathmon/{flow,requests,ohttp,rules,actions,alerts}`, `/v1/pathmon/requests/{ref}` | 위 읽기 API 의 별칭(control 중계와 같은 경로). 경로 관제 화면이 어느 서버에서 열려도 같은 경로를 쓰게 한다 |
| GET | `/ui/pathctl/` | 경로 관제 화면(`frontend/dist`, `N2SF_UI_DIR`). 읽기만, 승인·시험 관측 없음. 정적 파일은 빌드 목록의 열쇠로만 찾는다(`backend/common/webui.py`) |

읽기 API 는 경계 VM 밖에 열지 않는다. 관리망에서는 control 의 `/v1/pathmon/*` 중계로 본다(관리자 토큰 필요).

## 실행

```bash
N2SF_STATE=state/pathmon N2SF_POLICY_LIVE_DIR=state/policy_live python -m uvicorn lab.services.pathmon_app:app --port 8086
```

시험: `testkit/scenarios/test_path_control.py`(PM01~PM04, PC02).
