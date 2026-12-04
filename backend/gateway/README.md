# gateway — core(8080)와 egress(8081), 경계 VM

core 는 단말 요청을 고정 단계(인증 → 단말 상태 → 형식 → 내용 판정 → 확인서 → 송신 → 반입 판정 → 전달 → 기록)로 처리하고, egress 는 core 가 넘긴 요청을 경로 방식에 맞춰 기관 밖으로 보낸다. 등급은 core 가 계산하지 않는다(내용 판정은 dlp-svc). 원문과 사용자·단말 식별자 원값은 판정 기록·텔레메트리에 남기지 않는다(기관 HMAC 참조값만).

| 폴더·파일 | 내용 |
|---|---|
| `core/pipeline.py` | `PipelineOrchestrator`: 고정 단계 실행, 단계마다 텔레메트리 이벤트 v1 |
| `core/auth.py`, `core/posture.py` | 인증(OIDC, 구현은 `backend/common/oidc.py`), 단말 상태 |
| `core/manifest/`, `core/labels/` | 매니페스트 재조립·피복 검사, 문서 라벨 읽기 |
| `core/dlp_client.py` | dlp-svc 호출(IF-API-04, 실패하면 B-ERR) |
| `core/certificate.py` | 내부 확인서(cert_version 2) |
| `core/import_judge.py` | 응답 반입 판정(처리 증거·모델 해시·노드 키·응답 해시) |
| `core/records.py`, `core/statement.py` | 판정 기록 v1, 등급 근거서·안내문 |
| `core/policy_store.py` | 정책 묶음·목적지 상태 |
| `egress/guard/` | 송신 검사(TransportGuard, B-PTH·B-KEY·B-IDN, README 따로) |
| `lab/services/core_app.py`, `lab/services/egress_app.py` | HTTP 서비스 |

## 계약

| 방향 | 형식 |
|---|---|
| 단말 → core | `POST /v1/chat/completions`, `authorization: Bearer <OIDC>`, `x-n2sf-transport: ohttp(기본) / ohttp-only / plain`, `x-n2sf-terminal-id`. 본문은 매니페스트(`backend/common/schemas/manifest.schema.json`) |
| core 읽기 | `GET /v1/verdicts?limit&action&code&dest_id&path_mode&since`, `GET /v1/verdicts/{request_ref}`(판정 기록 v1, `verdict_record.schema.json`), `GET /v1/codes`(판정 코드 사전) |
| core → egress | `POST /send`: 확인서 + 재조립 본문. egress 는 등록부·서명 키를 갖지 않는다 |
| egress → 릴레이 | 경로 ③ `ohttp`(확인서를 캡슐 안 헤더에), ② `ohttp-only`(실험 정책), ① `plain`(비교용, 정책 `transport.mode = plain_allowed` 일 때만) |
| core·egress → pathmon | 텔레메트리 이벤트 v1(`telemetry_event.schema.json`), 실패해도 판정 경로는 계속 |

판정 기록 읽기 API 는 경계 VM 안에서만 닿는다. 관리망에서는 control 의 중계(`/v1/verdicts`)와 관리 대시보드(`/ui/admin/`)로 본다.

## 실행

```bash
# scripts/local_up.sh 가 하는 일과 같다(나머지 서비스 주소는 그 파일 참고)
N2SF_STATE=state/core N2SF_EGRESS_URL=http://127.0.0.1:8081 N2SF_INTERNAL_NODE_URL=http://127.0.0.1:8084 N2SF_DLP_URL=http://127.0.0.1:8085 \
  N2SF_PATHMON_URL=http://127.0.0.1:8086 N2SF_POLICY_LIVE_DIR=state/policy_live N2SF_AUDIT_DIR=.run/audit \
  python -m uvicorn lab.services.core_app:app --host 127.0.0.1 --port 8080
N2SF_STATE=state/egress N2SF_RELAY_URL=http://127.0.0.1:8082 N2SF_PATHMON_URL=http://127.0.0.1:8086 N2SF_POLICY_LIVE_DIR=state/policy_live \
  python -m uvicorn lab.services.egress_app:app --host 127.0.0.1 --port 8081
```

| 설정 | 뜻 |
|---|---|
| `N2SF_STATE` | provision 이 만든 서비스별 상태 폴더(열쇠·등록부·정책) |
| `N2SF_DLP_URL`, `N2SF_DLP_TIMEOUT_MS` | dlp-svc 주소와 제한 시간(기본 2000) |
| `N2SF_PATHMON_URL` | 비우면 텔레메트리를 보내지 않는다 |
| `N2SF_POLICY_LIVE_DIR` | 운영 중 정책(실험 정책 판, 정지·재개 상태). 서명이 틀리면 이전 판 유지 |
| `N2SF_OIDC_ISSUER`, `N2SF_OIDC_AUDIENCE`, `N2SF_OIDC_JWKS_URL` | 실제 Keycloak 으로 바꿀 때만. 비우면 시험 발급자 |

시험: `testkit/scenarios/test_gateway_core.py`, `test_manifest_scenarios.py`, `test_import_judge.py`, `test_ohttp.py`, `test_path_control.py`. 회귀: `bash scripts/suite.sh local`.
