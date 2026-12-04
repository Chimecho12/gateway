/* 생성물: 손으로 고치지 않는다.
 * 원본: backend/common/schemas/external_certificate.schema.json (urn:n2sf:gateway:external-certificate:1)
 * 다시 만들기: cd frontend && npm run gen
 */

/**
 * 외부 노드용 최소 확인서 v1
 */
export interface ExternalCertificate {
  xcert_version: "1";
  nonce: string;
  issued_at: number;
  expires_at: number;
  dest_id: string;
  grade_ceiling: "O" | "S" | "C";
  aggregate_grade: "O" | "S" | "C";
  body_digest: string;
  sig: {
    key_id: "BOUNDARY-01";
    value: string;
  };
}

export const ExternalCertificateSchemaId = "urn:n2sf:gateway:external-certificate:1" as const;
