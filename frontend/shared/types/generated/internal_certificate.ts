/* 생성물: 손으로 고치지 않는다.
 * 원본: backend/common/schemas/internal_certificate.schema.json (urn:n2sf:gateway:internal-certificate:2)
 * 다시 만들기: cd frontend && npm run gen
 */

export type Hex64 = string;
export type Grade = "O" | "S" | "C";

/**
 * 내부 확인서(DR-SCH-03, cert_version 2) / dlp-svc 가 PASS 를 낸 요청에만 core 가 발급하고 기관 확인서 키(Ed25519)로 서명한다. 서명 대상은 sig 를 뺀 객체의 JCS. 사용자 sub·단말 ID·요청 ID 는 기관 HMAC 참조값만 담는다. 경계 VM 저장소에 보관하고, 외부용 확인서(FR-CRT-03~06)가 들어오기 전까지 캡슐 안에도 넣는다.
 */
export interface InternalCertificate {
  cert_version: "2";
  request_ref: Hex64;
  user_ref: Hex64;
  terminal_ref: Hex64;
  nonce: string;
  issued_at: number;
  expires_at: number;
  dest_id: string;
  grade_ceiling: Grade;
  aggregate_grade: Grade;
  labels: {
    cid: string;
    kind: "slot" | "document" | "rag_chunk" | "history" | "free_text";
    grade: Grade;
    claimed: Grade;
    basis_kind: "slot_type" | "registry" | "ledger" | "author" | "unresolved";
    basis_hash: Hex64;
  }[];
  dlp: {
    engine_id: string;
    contract_version: string;
    verdict: "PASS";
    findings_digest: Hex64;
    statement_digest: Hex64;
  };
  device_posture_hash: Hex64;
  scope_version: string;
  policy_version: string;
  session: {
    session_key: Hex64;
    prev_cert_hash: Hex64 | null;
    floor_before: Grade;
    floor_after: Grade;
  };
  template: {
    template_id: string;
    version: number;
    entry_hash: string;
  };
  manifest_hash: Hex64;
  body_digest: Hex64;
  registry_snapshot: string;
  catalog_hash: string;
  sig: {
    key_id: string;
    value: string;
  };
}

export const InternalCertificateSchemaId = "urn:n2sf:gateway:internal-certificate:2" as const;
