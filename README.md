# n2sf-lab: 단일 PC N2SF 실습 묶음

PC 한 대에서 "공공기관이 생성형 AI를 안전하게 쓰는 환경(N2SF 모델 2)"의 축소판을 띄우고,
등급(C/S/O) 통제와 사업자 구간 공격 차단을 실험하는 묶음이다.
따라 하는 순서는 함께 제공되는 가이드와 `commands.txt`에 있다.

## 폴더
```
n2sf-lab/
  commands.txt            가이드의 모든 명령어(Phase 순)
  docker-compose.yml      영역 4개(네트워크)와 컨테이너 6개 정의
  Dockerfile              공통 이미지
  backend/                게이트웨이·노드의 핵심 로직(서비스와 무관하게 재사용 가능)
    common/               등급, 정규화, 해시, 서명
    catalog/              서명된 템플릿·슬롯 타입
    gateway/              매니페스트, 등급 결정, 정적 근거 기준집, 검사, 정책, 확인서, 증거 대조
    node/                 노드 사전 확인, 처리 증거
    ohttp/                OHTTP(RFC 9458) 캡슐, Binary HTTP(RFC 9292)
  lab/                    실습 환경
    services/             영역별 서비스(core, egress, relay, node)
    terminal/             업무 단말 도구(시나리오 실행, 직접 질문, 기록 보기, 지연 측정)
    tools/                프로비저닝, 격리 확인, 릴레이·노드 제어, 자료·규칙 추가
    datasets/             시험 자료(모두 합성)와 등급 등록부 원본
  testkit/                자동 시험(pytest 49건)과 시험용 클라이언트
  scripts/                전체 시나리오 실행, Docker 없이 띄우기
  docs/                   설계 문서
```

## 빠른 확인(Docker 없이, 기능만)
```
pip install -r requirements.txt
python -m pytest -q
bash scripts/local_up.sh && bash scripts/suite.sh local && bash scripts/local_down.sh
```

## 주의
- 시험 자료와 번호는 모두 합성이다. 실제 개인정보나 기관 문서를 넣지 않는다.
- AI 모델은 같은 입력에 같은 답을 내는 모의 모델이다(`lab/services/model.py`).
- 노드의 원격 증명(TEE)은 이 환경에 없다. 노드의 OHTTP 공개 키는 프로비저닝이 직접 나눠 준다.
