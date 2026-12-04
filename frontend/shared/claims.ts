// 화면 문구의 주장 수위(NFR-POL-06). 효과를 말하는 문장은 여기 것만 쓴다.
// tests/generated.test.ts 가 화면 소스에서 BANNED_PHRASES 를 찾고, testkit/scenarios/test_frontend.py(UI07)가 문서에서 찾는다(이 파일은 제외).

export const CLAIMS = {
  ohttpScope: "기본 정책은 외부 AI 송신에 OHTTP 를 요구한다. 평문·OHTTP 단독 경로는 서명된 실험 정책과 실험자 역할을 요구한다.",
  ohttpEffect:
    "조건 C1~C4(부록 9) 아래에서, 경로 ③ 의 외부 노드는 외부용 확인서 v2(공용 경계 키 서명, 기관 식별 필드는 커밋먼트 안)만 받아 O01 은 관측 기준 2판으로 기준 충족이다(1판 기준으로는 공용 경계 키 ID 와 운반 헤더가 세져 미충족). 같은 조건의 귀속 실험에서 O2 의 a 는 1/N 근처(구간이 1/N 포함), 현행 확인서 O1 은 1 에 가까웠다.",
  anonymitySet:
    "외부용 확인서의 공용 경계 키는 승인된 기관 수(익명 집합 N)만큼만 가린다. N 이 작거나 한 기관만 쓰면 가림 효과가 없다. 클라이언트 익명 인증(Privacy Pass 등)은 범위 밖이다.",
  ohttpEnd: "OHTTP 보호는 AI 쪽 OHTTP 게이트웨이가 캡슐을 여는 곳에서 끝난다. 그 뒤 노드 처리는 확인서·처리 증거 대조(경로 ③)로만 확인한다.",
  inside: "실습의 기관 내부 구간에는 N2SF 통제를 적용한다. mTLS는 발표 이후 적용 항목이다.",
  controlScope: "관제가 통제하는 것은 기관 쪽 송신 정책과 키·릴레이 선택뿐이다. 릴레이와 노드는 기관이 통제하지 않는다.",
  mapping: "통제 ID 는 원문 확인된 IF-2, IF-14, N2SF-ORG1-1, N2SF-ORG1-2 외에는 '부록 1 확인 필요'로 표시한다.",
  noRaw: "이 화면에는 원문과 사용자·단말 식별자 원값이 없다. 참조값은 기관 키 HMAC 이다.",
} as const;

/** 근거를 넘는 표현. 화면·문서에 쓰지 않는다. */
export const BANNED_PHRASES: readonly string[] = [
  "막는다",
  "전구간",
  "익명화",
  "N2SF 준수 완료",
  "기밀성 보장",
  "기업망",
  "DLP가 못 거른",
  "DLP 가 못 거른",
];
