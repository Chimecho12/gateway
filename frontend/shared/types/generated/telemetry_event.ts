/* 생성물: 손으로 고치지 않는다.
 * 원본: backend/common/schemas/telemetry_event.schema.json (urn:n2sf:telemetry:event:1)
 * 다시 만들기: cd frontend && npm run gen
 */

export type Hex64 = string;

/**
 * 텔레메트리 이벤트 v1(DR-SCH-07) / core·egress 가 단계마다 경계 VM 내부의 pathmon(N2SF_PATHMON_URL, POST /v1/events)으로만 보낸다. 원문·식별자 원값은 넣지 않는다. request_ref·terminal_ref 는 기관 HMAC 참조값, 크기는 구간값만 남긴다.
 */
export interface TelemetryEvent {
  event_version: "1";
  ts: number;
  source: "core" | "egress";
  request_ref: Hex64 | null;
  terminal_ref: Hex64 | null;
  stage:
    | "auth"
    | "posture"
    | "format"
    | "dlp"
    | "certificate"
    | "send"
    | "import"
    | "deliver"
    | "record"
    | "egress_sent"
    | "egress_failed";
  transport: ("plain" | "ohttp-only" | "ohttp" | "internal") | null;
  relay_id: string | null;
  dest_id: string | null;
  key_id: number | null;
  key_config_sha256: Hex64 | null;
  /**
   * 12/7 뒤 원격 증명 결과 자리. 지금은 null
   */
  attestation: string | null;
  req_bytes_bucket: number | null;
  resp_kind: "json" | "ohttp" | "error" | "none" | null;
  latency_ms: number;
  verdict: "pass" | "block" | "hold" | "skipped" | "unknown" | "error";
  codes: string[];
  policy_version: string | null;
}

export const TelemetryEventSchemaId = "urn:n2sf:telemetry:event:1" as const;
