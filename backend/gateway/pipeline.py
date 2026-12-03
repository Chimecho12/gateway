"""게이트웨이 요청 처리 순서(반출 흐름)와 응답 반입 기록.

  1 파싱·스키마 검증         CDS 변환·검증
  2 구성요소 등급 결정        결정 근거(카탈로그·등록부·원장·작성자 선언·세션·등록 문구 일치)
  3 정적 근거 대조            등급 근거 기준집(결정 규칙은 등급 상향, 경보 규칙은 보류 후보)
  4 권위 본문 재조립          CDS 프로토콜 단절: 클라이언트 바이트를 그대로 넘기지 않는다
  5 완전 피복 대조            매니페스트 밖 내용 탐지
  6 반출 정책                 목적지 등급 상한(기본지침 제66조 ④)
  7 경보·위험 요청            경보 등급이 상한을 넘으면 보류, 위험 요청은 차단
  8 확인서 발급               등급 근거서 해시를 포함해 서명
어느 단계든 예외가 나면 B-ERR로 막는다(실패 시 차단).
감사 기록에는 원문을 넣지 않고 해시·코드·등급·법적 근거만 남긴다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.catalog.store import CatalogStore
from backend.common.canonical import hash_text
from backend.common.grade import Grade
from backend.gateway.certificate.builder import CertificateIssuer, IssuedCertificate, grade_of
from backend.gateway.codes import action_of
from backend.gateway.evidence.apply import apply_evidence, build_statement, notices, statement_digest
from backend.gateway.evidence.engine import EvidenceEngine
from backend.gateway.grading.resolver import GradeResolver, Resolution
from backend.gateway.inspection.engine import InspectionEngine
from backend.gateway.labels.registry import RegistryStore
from backend.gateway.labels.session import LedgerEntry, ResponseLedger, SessionStore
from backend.gateway.manifest.coverage import check_coverage
from backend.gateway.manifest.parser import SchemaViolation, parse_request
from backend.gateway.manifest.renderer import RenderError, render_messages
from backend.gateway.policy.egress import EgressPolicy

MAX_RESPONSE_CHARS = 20000


@dataclass
class Decision:
    action: str  # PASS | BLOCK | HOLD
    codes: list[str]
    aggregate_grade: Grade | None = None
    outbound_body: dict | None = None
    certificate: IssuedCertificate | None = None
    statement: dict | None = None
    notices: list[str] = field(default_factory=list)
    audit: dict = field(default_factory=dict)


class GatewayPipeline:
    def __init__(
        self,
        *,
        catalog: CatalogStore,
        registry: RegistryStore,
        resolver: GradeResolver,
        evidence: EvidenceEngine,
        sessions: SessionStore,
        ledger: ResponseLedger,
        policy: EgressPolicy,
        inspection: InspectionEngine,
        issuer: CertificateIssuer,
        block_on_coverage_mismatch: bool = True,
    ) -> None:
        self._catalog = catalog
        self._registry = registry
        self._resolver = resolver
        self._evidence = evidence
        self._sessions = sessions
        self._ledger = ledger
        self._policy = policy
        self._inspection = inspection
        self._issuer = issuer
        self._block_on_cov = block_on_coverage_mismatch

    def evaluate(self, body: dict | bytes) -> Decision:
        try:
            return self._evaluate(body)
        except Exception as exc:  # 실패 시 차단
            return Decision("BLOCK", ["B-ERR"], audit={"error": type(exc).__name__})

    def _finish(self, codes: list[str], res: Resolution, statement: dict | None, audit: dict, ceiling: Grade | None = None) -> Decision:
        action = action_of(codes)
        shown = notices(statement, only_above=ceiling) if statement and action != "PASS" else []
        return Decision(action, codes, res.aggregate, statement=statement, notices=shown, audit=audit)

    def _evaluate(self, body: dict | bytes) -> Decision:
        try:
            req = parse_request(body)
        except SchemaViolation as exc:
            return Decision("BLOCK", ["B-SCH"], audit={"reason": exc.reason})

        manifest = req.manifest
        res: Resolution = self._resolver.resolve(manifest)
        codes = list(res.codes)
        if "B-SCH" in codes or "B-UNR" in codes:
            return self._finish(codes, res, None, self._audit_base(req.manifest_hash, manifest, res))

        ev = self._evidence.evaluate(res.components)
        codes += apply_evidence(res, ev)
        statement = build_statement(res, ev, self._evidence.baseline)
        audit = self._audit_base(req.manifest_hash, manifest, res)
        audit["evidence"] = {
            "baseline_hash": self._evidence.baseline.baseline_hash,
            "decisive_rules": sorted({e.rule_id for e in ev.items if e.strength == "DECISIVE"}),
            "advisory_rules": sorted({e.rule_id for e in ev.items if e.strength != "DECISIVE"}),
            "statement_digest": statement_digest(statement),
        }

        try:
            rendered = render_messages(res.template, res.parts(), manifest.get("render_options", {}).get("mark_portions", True))
        except RenderError as exc:
            codes.append("B-SCH")
            audit["reason"] = str(exc)
            return self._finish(codes, res, statement, audit)

        coverage = check_coverage(req.client_messages, rendered)
        audit["coverage"] = {"covered": coverage.covered, "first_diff_index": coverage.first_diff_index}
        if not coverage.covered:
            codes.append("D-COV")
            if self._block_on_cov:
                return self._finish(codes, res, statement, audit)

        dest, policy_codes = self._policy.check(req.model, res.aggregate)
        codes += policy_codes
        audit["destination"] = dest.dest_id if dest else None
        ceiling = dest.grade_ceiling if dest else Grade.O
        if policy_codes:
            return self._finish(codes, res, statement, audit, ceiling)

        if any(g > dest.grade_ceiling for g in ev.advisory_floor.values()):
            codes.append("B-HLD")
        inspection = self._inspection.run(res.components)
        codes += inspection.codes
        audit["inspection"] = {"rules": sorted({f.rule_id for f in inspection.findings}), "digest": inspection.digest()}
        if "B-HLD" in codes or inspection.codes:
            return self._finish(codes, res, statement, audit, ceiling)

        outbound = {"model": req.model, "messages": rendered, **req.params}
        session_id = manifest["session"]["session_id"]
        issued = self._issuer.issue(
            manifest=manifest,
            manifest_hash=req.manifest_hash,
            session_key=self._sessions.session_key(session_id),
            prev_cert_hash=self._sessions.last_cert(session_id),
            resolution=res,
            outbound_body=outbound,
            registry_snapshot=self._registry.snapshot_hash,
            catalog_hash=self._catalog.catalog_hash,
            inspection=inspection,
            policy_version=self._policy.version,
            destination=dest,
            evidence={
                "baseline_hash": self._evidence.baseline.baseline_hash,
                "statement_digest": statement_digest(statement),
                "decisive_rules": audit["evidence"]["decisive_rules"],
            },
        )
        codes.append("PASS")
        audit["cert_hash"] = issued.cert_hash
        return Decision(action_of(codes), codes, res.aggregate, outbound, issued, statement, [], audit)

    def commit_response(self, decision: Decision, response_text: object) -> tuple[list[str], LedgerEntry | None]:
        """반입 흐름. 응답 등급은 요청 등급을 상속하고(하향 금지), 세션 하한과 원장을 갱신한다."""
        if decision.action != "PASS" or decision.certificate is None or decision.outbound_body is None:
            return ["B-ERR"], None
        if not isinstance(response_text, str) or len(response_text) > MAX_RESPONSE_CHARS:
            return ["R-LIM"], None
        cert = decision.certificate.cert
        grade = grade_of(cert)
        user_message = decision.outbound_body["messages"][-1]["content"]
        entry = LedgerEntry(
            turn_ref=decision.certificate.cert_hash,
            session_key=cert["session"]["session_key"],
            rendered_user=user_message,
            response_text=response_text,
            response_sha256=hash_text(response_text),
            grade=grade,
        )
        self._ledger.add(entry)
        self._sessions.advance_by_key(cert["session"]["session_key"], grade, decision.certificate.cert_hash)
        return ["PASS"], entry

    @staticmethod
    def _audit_base(manifest_hash: str, manifest: dict, res: Resolution) -> dict:
        return {
            "request_id": manifest["request_id"],
            "manifest_hash": manifest_hash,
            "aggregate_grade": str(res.aggregate),
            "session_floor": str(res.session_floor),
            "components": [
                {"cid": c.cid, "kind": c.kind, "grade": str(c.grade), "basis_kind": c.basis_kind, "basis_hash": c.basis_hash()}
                for c in res.components
            ],
            "label_mismatches": res.label_mismatches,
            "upgrades": res.upgrades,
            "unresolved": res.unresolved_content,
            "schema_errors": res.schema_errors,
        }
