// 화면 문구의 주장 수위(NFR-POL-06). 효과를 말하는 문장은 여기 것만 쓴다.
// tests/generated.test.ts 가 화면 소스에서 BANNED_PHRASES 를 찾고, testkit/scenarios/test_frontend.py(UI07)가 문서에서 찾는다(이 파일은 제외).

export const CLAIMS = {
  ohttpScope: "DLP 를 통과한 모든 요청에 OHTTP 를 적용한다. 보호 구간은 경계 VM egress 부터 AI 쪽 OHTTP 게이트웨이까지의 기관 밖 구간이다.",
  ohttpEffect: "OHTTP 는 전송·인증 계층의 귀속과 연결을 끊는다(비연결·비귀속). 조건 C1~C4(부록 9)가 모두 성립할 때만 그렇다.",
  ohttpEnd: "OHTTP 보호는 AI 쪽 OHTTP 게이트웨이가 캡슐을 여는 곳에서 끝난다. 그 뒤 노드 처리는 확인서·처리 증거 대조(경로 ③)로만 확인한다.",
  inside: "기관 안(업무망·경계 VM 내부)은 mTLS 와 N2SF 통제가 맡는다.",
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
