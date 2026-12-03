# n2sf-lab: 단일 PC N2SF 실습 묶음

PC 한 대에서 "공공기관이 생성형 AI를 안전하게 쓰는 환경(N2SF 모델 2)"의 축소판을 띄우고,
등급(C/S/O) 통제와 사업자 구간 공격 차단을 실험하는 묶음이다.
따라 하는 순서는 함께 제공되는 가이드와 `commands.txt`에 있다.

## 폴더
```
n2sf-lab/
  commands.txt            가이드의 모든 명령어(Phase 순)
  docker-compose.yml      영역 4개 + 관리망과 컨테이너 9개(dlp, pathmon, control 포함), 선택 keycloak(--profile iam)
  Dockerfile              공통 이미지
  Dockerfile.node         노드 VM 이미지(공개 소형 언어 모델 서빙, 선택)
  requirements.txt        기본 의존성(고정 판)
  requirements-dlp.txt    dlp-svc 선택 엔진(Presidio). 없어도 시험·회귀는 통과한다
  requirements-node.txt   노드 서빙 선택 엔진(transformers·torch). 없어도 시험·회귀는 통과한다(모의 모델)
  backend/                핵심 로직(서비스와 무관하게 재사용 가능)
    common/               등급, 정규화, JCS 해시, 서명, 기관 HMAC 참조값, 스키마(판 표시), 판정 코드 사전,
                          정책 묶음, 텔레메트리 이벤트, OIDC 검증, 크기 제한 HTTP, 운영 중 정책 다시 읽기, 시험 관측 기록
    catalog/              서명된 템플릿·슬롯 타입
    gateway/core/         고정 단계 파이프라인(인증 → 단말 상태 → 형식 → 내용 판정 → 확인서 → 송신 → 반입 판정 → 전달 → 기록),
                          라벨 읽기, 매니페스트, 내부 확인서, 반입 판정, 판정 기록. 등급은 계산하지 않는다
    gateway/egress/       송신 검사(TransportGuard: B-PTH, 자리만 B-KEY·B-IDN)
    dlp/                  내용 판정 서비스(dlp-svc): 등급 결합, 정적 근거 기준집, 문구 지문, 위험 요청, 범위표
    node/                 노드 사전 확인, 처리 증거 v1, 모델 파일 해시, 노드 처리 흐름과 공격 훅(R01~R04),
                          serving/(OpenAI 호환 최소 API, gpt2 고정 리비전 또는 모의 모델)
    pathmon/              경로 관제(8086): 이벤트 수집·구간 집계·요청 추적·OHTTP 상태·PC01~PC09 규칙 상태
    control/              관리 제어(8087): 정지·재개 승인(작성자≠승인자, 정책 키 서명), 시험 관측 보관
    ohttp/                OHTTP(RFC 9458) 캡슐, Binary HTTP(RFC 9292)
  config/
    dlp_scope/scope.yaml  dlp-svc 적용 범위표(8 항목 × 5 대상, 시험 기본값)
    policy/policy.json    정책 묶음 원본(provision 이 서명한다)
    iam/n2sf-realm.json   Keycloak realm(시험 계정 2, 역할 2, 게이트웨이 aud, 공개 단말 클라이언트)
  lab/                    실습 환경
    services/             영역별 서비스(core 8080, egress 8081, relay 8082, node 8083, node_int 8084, dlp 8085,
                          pathmon 8086, control 8087)
    models/               모의 모델의 가중치 파일 역할(SHA-256 이 승인 모델 해시)
    terminal/             업무 단말 도구(시나리오 실행, 직접 질문, 기록 보기, 지연 측정, 반입 공격·경로 관제 시나리오)
    tools/                프로비저닝(키 분리), 시험 발급자(issuer), 격리 확인, 릴레이·노드 제어(실험자 콘솔),
                          실험 정책 판 적용(policy), 시험 관측 수집기, 자료·규칙 추가
    datasets/             시험 자료(모두 합성)와 등급 등록부 원본, corpus/(O 30·S 20·C 10 합성 자료와 표지), templates/
  testkit/                자동 시험(pytest)과 시험용 클라이언트, 지연 측정(bench/latency.py)
  scripts/                전체 시나리오 실행, Docker 없이 띄우기, 반입 공격·경로 관제(attacks.sh), 경로 비교표(path_table.sh)
  deploy/                 단일 VM·다중 VM(gw, term, relay, node)·VirtualBox 배포물과 정적 검사
  docs/                   설계 문서, 경로 ②/③ 비교표, 판 고정·라이선스
```

## 빠른 확인(Docker 없이, 기능만)
```
pip install -r requirements.txt
python -m pytest -q
bash scripts/local_up.sh && bash scripts/suite.sh local; bash scripts/local_down.sh
```
반입 공격·경로 관제(R01~R04, PC01, PC02)와 경로 ②/③ 비교표:
```
bash scripts/local_up.sh && bash scripts/attacks.sh local && bash scripts/path_table.sh local; bash scripts/local_down.sh
```
시험 토큰: `python -m lab.tools.issuer token --sub user-001` (provision 이 state/issuer 에 만든 시험 열쇠로 서명).
판정 기록: `GET http://127.0.0.1:8080/v1/verdicts`, 코드 사전: `GET /v1/codes`.

## 주의
- 시험 자료와 번호는 모두 합성이다. 실제 개인정보나 기관 문서를 넣지 않는다.
- AI 모델은 같은 입력에 같은 답을 내는 모의 모델이다(`lab/services/model.py`, `lab/models/`). 노드 VM 에서는 공개 소형 언어 모델(gpt2, 고정 리비전, greedy)로 바꿀 수 있다(`backend/node/serving/README.md`). 가중치는 저장소에 넣지 않는다.
- 노드의 원격 증명(TEE)은 이 환경에 없다. 노드의 OHTTP 공개 키는 프로비저닝이 직접 나눠 준다.
- 시험 열쇠(state/)는 실행 때마다 새로 만들며 저장소에 넣지 않는다.
