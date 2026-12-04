# FR-TST-05 발표 전 축소판: AT01(H 대 O0), AN01, O1 대 O2(N = 2)

> 시험 관측 자료: 실제 운영에서는 볼 수 없음. 실험자가 시험 환경에서만 모은 결과다.

`python -m testkit.observation.experiment` 가 만든다. 판정 기준은 측정 전에 고정했다(criteria.md 2판, 고정일 2026-12-04T14:24+09:00, 시드 20261207). 기관 2곳, 기관당 학습 40건·시험 60건.
요청은 실제 BHTTP·HPKE 캡슐 코드로 봉하고 노드 쪽에서 열어, 노드가 보는 것으로만 귀속했다. O1·O2 의 확인서는 실제 발급 코드로 만들었고 노드 사전 확인을 통과했다.
O1·O2 조건: 기관 2곳이 같은 공용 경계 키(boundary_kid bnd-2026-12)·같은 릴레이·같은 OHTTP 키 설정을 쓰고 같은 시계로 번갈아 보냈다. 기관마다 다른 것은 기관 확인서 키, 기관 HMAC 키, 세션, 정책·등록부·카탈로그 판 값이다.

| 구성 | 내용 | n | a | Wilson 95% | 1/N | 기대 | 기준 | 판정 |
|---|---|---|---|---|---|---|---|---|
| H | 경로 ① + 기관 API 키(현행 상용 API 방식) | 120 | 1.00 | [0.97, 1.00] | 0.50 | 1에 가까움 | Wilson 95% 하한 > 1/N, a ≥ 0.9 | 기준 충족 |
| O0 | 경로 ②(OHTTP 단독, 식별자 없음) | 120 | 0.56 | [0.47, 0.64] | 0.50 | 1/N 근처 | Wilson 95% 구간이 1/N 을 포함 | 기준 충족 |
| AN01 | O0 + 캡슐 안 기관 API 키(C3 위반) | 120 | 1.00 | [0.97, 1.00] | 0.50 | a ≈ 1(조건 C3 위반이면 이점이 사라짐) | Wilson 95% 하한 > 1/N, a ≥ 0.9 | 기준 충족 |
| O1 | 경로 ③ + 현행 확인서(기관 키 서명·세션 연쇄) | 120 | 1.00 | [0.97, 1.00] | 0.50 | 1에 가까움(부록 7 AT01) | Wilson 95% 하한 > 1/N | 기준 충족 |
| O2 | 경로 ③ + 외부용 확인서 v2(공용 경계 키) | 120 | 0.51 | [0.42, 0.60] | 0.50 | 1/N 근처 | Wilson 95% 구간이 1/N 을 포함 | 기준 충족 |

노드가 본 기관 식별 필드(관측 기준 2판과 이전 기준 1판, 이름만):

| 구성 | 2판 기관 식별 필드 | 이전 기준(1판) | 노드 사전 확인 통과 |
|---|---|---|---|
| O1 | certificate.catalog_hash, certificate.device_posture_hash, certificate.policy_version, certificate.registry_snapshot, certificate.request_ref, certificate.scope_version, certificate.session.prev_cert_hash, certificate.session.session_key, certificate.sig.key_id, certificate.terminal_ref, certificate.user_ref | certificate.catalog_hash, certificate.device_posture_hash, certificate.policy_version, certificate.registry_snapshot, certificate.request_ref, certificate.scope_version, certificate.session.prev_cert_hash, certificate.session.session_key, certificate.sig.key_id, certificate.terminal_ref, certificate.user_ref, header.n2sf-certificate, header.n2sf-salt | 200/200 |
| O2 | 없음 | certificate.boundary_kid, header.n2sf-certificate | 200/200 |

해석: 조건 C1~C4 아래에서 O0·O2 의 이점이 성립한다. AN01 처럼 캡슐 안에 기관 키를 넣거나(C3 위반) O1 처럼 기관 키로 서명한 현행 확인서를 넣으면 귀속이 다시 1 에 가까워진다.
O2 의 공용 경계 키는 승인된 기관 수(익명 집합 N)만큼만 가린다. N 이 작거나 한 기관만 쓰면 가림 효과가 없고, 클라이언트 익명 인증(Privacy Pass 등)은 이 범위 밖이다.
OHTTP 는 전송·인증 계층의 귀속과 연결을 끊는다(비연결·비귀속). 내용 자체가 기관을 드러내는 경우는 이 실험 범위 밖이다(중립 내용).

12/7 뒤: AT02, AT03, LK01, AN02, AN03, AN04, AN05
