# n2sf-lab: 단일 PC N2SF 실습 묶음

PC 한 대에서 "공공기관이 생성형 AI를 안전하게 쓰는 환경(N2SF 모델 2)"의 축소판을 띄우고,
등급(C/S/O) 통제와 사업자 구간 공격 차단을 실험하는 묶음이다.
따라 하는 순서는 함께 제공되는 가이드와 `commands.txt`에 있다.

## 폴더
```
n2sf-lab/
  commands.txt            가이드의 모든 명령어(Phase 순)
  docker-compose.yml      영역 4개(네트워크)와 컨테이너 7개 정의(dlp-svc 포함)
  Dockerfile              공통 이미지
  requirements.txt        기본 의존성(고정 판)
  requirements-dlp.txt    dlp-svc 선택 엔진(Presidio). 없어도 시험·회귀는 통과한다
  backend/                핵심 로직(서비스와 무관하게 재사용 가능)
    common/               등급, 정규화, JCS 해시, 서명, 기관 HMAC 참조값, 스키마(판 표시), 판정 코드 사전,
                          정책 묶음, 텔레메트리 이벤트
    catalog/              서명된 템플릿·슬롯 타입
    gateway/core/         고정 단계 파이프라인(인증 → 단말 상태 → 형식 → 내용 판정 → 확인서 → 송신 → 반입 판정 → 전달 → 기록),
                          라벨 읽기, 매니페스트, 내부 확인서, 반입 판정, 판정 기록. 등급은 계산하지 않는다
    gateway/egress/       송신 검사 경계(TransportGuard)
    dlp/                  내용 판정 서비스(dlp-svc): 등급 결합, 정적 근거 기준집, 문구 지문, 위험 요청, 범위표
    node/                 노드 사전 확인, 처리 증거 v1, 모델 파일 해시
    ohttp/                OHTTP(RFC 9458) 캡슐, Binary HTTP(RFC 9292)
  config/
    dlp_scope/scope.yaml  dlp-svc 적용 범위표(8 항목 × 5 대상, 시험 기본값)
    policy/policy.json    정책 묶음 원본(provision 이 서명한다)
  lab/                    실습 환경
    services/             영역별 서비스(core 8080, egress 8081, relay 8082, node 8083, node_int 8084, dlp 8085)
    models/               모의 모델의 가중치 파일 역할(SHA-256 이 승인 모델 해시)
    terminal/             업무 단말 도구(시나리오 실행, 직접 질문, 기록 보기, 지연 측정). OIDC 토큰을 붙인다
    tools/                프로비저닝(키 분리), 시험 발급자(issuer), 격리 확인, 릴레이·노드 제어, 자료·규칙 추가
    datasets/             시험 자료(모두 합성)와 등급 등록부 원본
  testkit/                자동 시험(pytest)과 시험용 클라이언트, 지연 측정(bench/latency.py)
  scripts/                전체 시나리오 실행, Docker 없이 띄우기
  docs/                   설계 문서
```

## 빠른 확인(Docker 없이, 기능만)
```
pip install -r requirements.txt
python -m pytest -q
bash scripts/local_up.sh && bash scripts/suite.sh local; bash scripts/local_down.sh
```
시험 토큰: `python -m lab.tools.issuer token --sub user-001` (provision 이 state/issuer 에 만든 시험 열쇠로 서명).
판정 기록: `GET http://127.0.0.1:8080/v1/verdicts`, 코드 사전: `GET /v1/codes`.

## 주의
- 시험 자료와 번호는 모두 합성이다. 실제 개인정보나 기관 문서를 넣지 않는다.
- AI 모델은 같은 입력에 같은 답을 내는 모의 모델이다(`lab/services/model.py`, `lab/models/`).
- 노드의 원격 증명(TEE)은 이 환경에 없다. 노드의 OHTTP 공개 키는 프로비저닝이 직접 나눠 준다.
- 시험 열쇠(state/)는 실행 때마다 새로 만들며 저장소에 넣지 않는다.
