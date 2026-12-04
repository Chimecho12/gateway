# n2sf-lab: N2SF 모델 2 축소판 실습 묶음(요구사항 정의서 v2.0)

"공공기관이 생성형 AI를 안전하게 쓰는 환경(N2SF 모델 2)"의 축소판을 PC 한 대, 단일 VM, 또는 VM 네 대(gw, term, relay, node)에 띄우고 다음을 실험하는 묶음이다.

- 등급(C/S/O) 통제: 게이트웨이 core 의 고정 단계와 내용 판정 서비스(dlp-svc), 판정 기록과 판정 코드 사전
- 기관 밖 구간의 경로: OHTTP(RFC 9458) 캡슐과 릴레이로 전송·인증 계층의 귀속과 연결을 끊는 경로(②③)와 평문 비교 경로(①)
- 처리 검증: 내부 확인서와 노드 처리 증거 대조(경로 ③), 반입 공격(R01~R04)과 자동 정지·승인 재개
- 관리·관제 화면: 관리 대시보드(판정 기록, 정책)와 경로 관제 대시보드(흐름도, 요청 추적, OHTTP 상태, 위험·통제, 시험 관측)

따라 하는 순서는 함께 제공되는 가이드와 `commands.txt`, 발표 시연은 `docs/demo_runbook.md` 에 있다.

## 폴더

```
n2sf-lab/
  commands.txt            가이드의 모든 명령어(Phase 순)
  docker-compose.yml      영역 4개 + 관리망과 컨테이너 9개(dlp, pathmon, control 포함), 선택 keycloak(--profile iam)
  Dockerfile              공통 이미지(서비스), Dockerfile.node 노드 VM 이미지(공개 소형 언어 모델 서빙, 선택)
  requirements*.txt       기본 의존성(고정 판), dlp-svc 선택 엔진(Presidio), 노드 서빙 선택 엔진(transformers·torch)
  backend/                핵심 로직(서비스와 무관하게 재사용 가능). 폴더마다 README(실행·설정·계약)
    common/               등급, 정규화·해시, 서명, 기관 HMAC 참조값, 데이터 계약(JSON Schema), 판정 코드 사전,
                          정책 묶음, 텔레메트리 이벤트, OIDC 검증, 시험 관측 기록, 화면 정적 파일 제공(webui)
    catalog/              서명된 템플릿·슬롯 타입
    gateway/              core(고정 단계 파이프라인, 확인서, 반입 판정, 판정 기록)와 egress(TransportGuard)
    dlp/                  내용 판정 서비스(dlp-svc): 등급 결합, 정적 근거 기준집, 위험 요청, 범위표
    node/                 노드 사전 확인, 처리 증거 v1, 모델 파일 해시, 공격 훅(R01~R04), serving/
    pathmon/              경로 관제(8086): 이벤트 수집, 구간 집계, 요청 추적, OHTTP 상태, PC01~PC09 규칙 상태
    control/              관리 제어(8087): 정책 보기, 정지·재개 승인(작성자≠승인자, 정책 키 서명), 시험 관측 보관
    ohttp/                OHTTP 캡슐, Binary HTTP(RFC 9292)
  frontend/               화면(React + TypeScript + Vite, npm 프로젝트 하나)
    shared/               디자인 토큰, 등급 표지, 판정 코드 배지, 흐름도·표 부품, 실험 정책·시험 관측 배너, 생성 타입
    admin/                관리 대시보드(관리망 전용): 판정 기록, 정책 승인 목록. 단말·사용자·증적 내보내기는 12/7 뒤
    pathctl/              경로 관제 대시보드: 흐름도, 요청 추적, OHTTP 상태, 위험·통제, 시험 관측
  config/                 dlp-svc 범위표, 정책 묶음 원본, Keycloak realm
  lab/                    실습 환경
    services/             영역별 서비스 진입점(core 8080, egress 8081, relay 8082, node 8083, node_int 8084,
                          dlp 8085, pathmon 8086, control 8087). README 에 포트·영역·relay 계약
    terminal/             업무 단말 도구(시나리오 실행, 직접 질문, 기록 보기, 반입 공격·경로 관제 시나리오)
    tools/                프로비저닝, 시험 발급자(issuer), 실험자 콘솔(ctl), 실험 정책 판 적용(policy), 시험 관측 수집기
    models/, datasets/    모의 모델 가중치 역할 파일, 합성 시험 자료와 등급 등록부
  testkit/                자동 시험(pytest), 시험용 클라이언트, 지연 측정, observation/(O01·O01+·FR-TST-05 축소판)
  scripts/                Docker 없이 띄우기·내리기, 22건 회귀(suite.sh), 반입 공격·경로 관제(attacks.sh),
                          경로 비교표(path_table.sh), 관측 실험(observe.sh), 화면용 판정 코드 생성(gen_ui_codes.py)
  deploy/                 단일 VM·다중 VM(gw, term, relay, node)·VirtualBox 배포물과 정적 검사
  docs/                   설계 문서, 경로 비교표, 판 고정·라이선스, 시연 절차서, observation/(판정 기준과 실험 결과)
```

## 빠른 확인(Docker 없이)

```bash
pip install -r requirements.txt
python -m pytest -q
bash scripts/local_up.sh && bash scripts/suite.sh local; bash scripts/local_down.sh     # 마지막 줄: 합계: 22 일치, 0 불일치
```

반입 공격·경로 관제(R01~R04, PC01, PC02), 경로 ②/③ 비교표, 관측 실험:

```bash
bash scripts/local_up.sh && bash scripts/attacks.sh local && bash scripts/path_table.sh local && bash scripts/observe.sh local; bash scripts/local_down.sh
```

화면(Node 22.12 이상):

```bash
cd frontend && npm ci && npm run typecheck && npm test && npm run build && cd ..
bash scripts/local_up.sh
python -m lab.tools.issuer token --sub admin-001 --role n2sf-admin --ttl 3600   # 관리자 토큰(state/issuer 의 시험 열쇠)
# 관리 대시보드 http://127.0.0.1:8087/ui/admin/  경로 관제 http://127.0.0.1:8087/ui/pathctl/
```

VM 환경의 화면 주소, 시연 순서, 관리자 토큰 두 개로 승인하는 법은 `docs/demo_runbook.md` 에 있다.

시험 토큰: `python -m lab.tools.issuer token --sub user-001` (provision 이 state/issuer 에 만든 시험 열쇠로 서명).

## 주장 수위

문서와 화면은 근거가 있는 만큼만 말한다(NFR-POL-06). OHTTP 는 기관 밖 구간에서 전송·인증 계층의 귀속과 연결을 끊고(비연결·비귀속, 조건 C1~C4), 노드 처리의 확인은 확인서·처리 증거 대조(경로 ③)가 맡는다. 현행 확인서는 노드에게 기관 서명 정보를 보이므로(O01 경로 ③ 결과) 외부용 확인서(O2)는 12/7 뒤 과제다. 쓰지 않는 표현은 `frontend/shared/claims.ts` 에 모았고 시험이 확인한다.

## 주의

- 시험 자료와 번호는 모두 합성이다. 실제 개인정보나 기관 문서를 넣지 않는다.
- AI 모델은 같은 입력에 같은 답을 내는 모의 모델이다(`lab/services/model.py`, `lab/models/`). 노드 VM 에서는 공개 소형 언어 모델(gpt2, 고정 리비전, greedy)로 바꿀 수 있다(`backend/node/serving/README.md`). 가중치는 저장소에 넣지 않는다.
- 노드의 원격 증명(TEE)은 이 환경에 없다. 노드의 OHTTP 공개 키는 프로비저닝이 직접 나눠 준다.
- 시험 관측(릴레이·노드가 본 것)은 실험자 자료이며 실제 운영에서는 볼 수 없다. 화면은 배너를 붙여 보인다.
- 시험 열쇠(state/)와 화면 빌드 산출물(frontend/dist, node_modules)은 저장소에 넣지 않는다.
