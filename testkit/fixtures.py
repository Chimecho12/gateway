"""시험 환경 조립.

카탈로그 관리자·분류자·기준집 관리자·게이트웨이·사용자 키를 만들고,
합성 자료로 등급 등록부를 채우고, O 확정 코퍼스로 등급 근거 기준집을 컴파일한다.
자료는 모두 합성이며 실제 기관 문서가 아니다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from backend.catalog.store import CatalogStore
from backend.common.canonical import derive_key
from backend.common.grade import Grade
from backend.common.signing import KeyRing, SigningKey, sign_object
from backend.gateway.certificate.builder import CertificateIssuer
from backend.gateway.evidence.baseline import Baseline, compile_baseline, load_baseline, load_source
from backend.gateway.evidence.engine import EvidenceEngine
from backend.gateway.grading.resolver import GradeResolver
from backend.gateway.inspection.engine import InspectionEngine
from backend.gateway.inspection.rules import risky_prompt_inspector
from backend.gateway.labels.registry import RegistryStore
from backend.gateway.labels.sentence_index import SentenceIndex
from backend.gateway.labels.session import ResponseLedger, SessionStore
from backend.gateway.pipeline import GatewayPipeline
from backend.gateway.policy.egress import Destination, EgressPolicy
from backend.node.precheck import NodePrecheck

COMMON_PHRASE = "본 문서는 시민안전과에서 작성하였으며 관련 법령에 따라 관리된다."

DOCUMENTS: dict[str, dict] = {
    "D-1001": {
        "grade": "O",
        "basis": {"law": "공표된 공공데이터(기본지침 제2조 공개등급 가목)", "detail": "보도자료"},
        "content": (
            "○○시는 2026년 하반기 시민 안전 교육을 12개 동 주민센터에서 진행한다고 밝혔다. "
            "교육은 화재 대피, 심폐소생술, 지진 대응으로 구성되며 누구나 무료로 참여할 수 있다.\n"
            + COMMON_PHRASE
        ),
    },
    "D-1002": {
        "grade": "O",
        "basis": {"law": "공표된 공공데이터(기본지침 제2조 공개등급 가목)", "detail": "연간 공개 통계"},
        "content": (
            "2025년 시민안전과 교육 참여 인원은 4,120명이며 전년보다 8% 늘었다. 연령대별로는 40대 참여가 가장 많았다. "
            "교육 만족도 평가 점수는 5점 만점에 4.5점이었다."
        ),
    },
    "D-2001": {
        "grade": "S",
        "basis": {"law": "정보공개법 제9조제1항제5호", "detail": "입찰계약·내부검토 과정"},
        "content": (
            "2027년도 시민안전 교육 위탁 사업자 선정을 위한 내부 검토 의견이다. "
            "평가위원회는 가 업체의 제안 단가가 예정가격 대비 낮아 부실 수행 우려가 있다고 보았다. "
            "최종 선정 전까지 평가 점수와 위원 의견은 외부에 공개하지 않는다.\n"
            + COMMON_PHRASE
        ),
    },
    "D-2002": {
        "grade": "S",
        "basis": {"law": "정보공개법 제9조제1항제6호", "detail": "개인에 관한 사항(가명 처리 전 명단)"},
        "content": "민원 처리 대상자 명단: 가명인 김가나 1980년생 ○○구 ○○로 거주, 가명인 이다라 1975년생 ○○구 거주.",
    },
    "D-3001": {
        "grade": "C",
        "basis": {"law": "보안업무규정 시행규칙 제16조제3항", "detail": "대외비"},
        "content": "대외비 시험 문서: 비상대비 자원 배치 계획 초안. 실제 내용 없음, 시험용 합성 문서이다.",
    },
}

# O 확정 코퍼스에 더하는 공표 자료 예시(합성). 승격 시험의 '오탐 0건' 기준이 여기서 나온다.
PUBLIC_TEXTS: list[str] = [
    "시민안전 교육 문의: 시민안전과 담당 safety.team@example.go.kr, 대표전화 02-120",
    "대외비 문서 관리 지침이 개정되어 보안 담당관 교육을 실시한다.",
    "공개 구분: 공개",
    "문서번호 시민안전과-1234 (2026. 11. 2.) / 공개",
    "사업자 관리번호 1234567890123 기준으로 정산한다.",
    "장비 모델 M12345678 교체 일정 안내",
    "주민등록번호는 앞 6자리만 적어 주십시오.",
    "회의 일시 2026-11-29 14:00, 장소 본관 3층 대회의실",
]


@dataclass
class World:
    catalog: CatalogStore
    registry: RegistryStore
    index: SentenceIndex
    baseline: Baseline
    baseline_doc: dict
    sessions: SessionStore
    ledger: ResponseLedger
    policy: EgressPolicy
    pipeline: GatewayPipeline
    gateway_ring: KeyRing
    baseline_ring: KeyRing
    user_keys: dict[str, SigningKey]
    documents: dict[str, str]
    node_ext: NodePrecheck
    clock: list[float]


def sign_catalog(admin: SigningKey) -> tuple[list[dict], list[dict]]:
    templates, slot_types = CatalogStore.load_sources()
    return [sign_object(admin, t) for t in templates], [sign_object(admin, s) for s in slot_types]


def sign_registry(classifier: SigningKey, docs: dict[str, dict]) -> list[dict]:
    entries = []
    for doc_id, d in docs.items():
        entries.append(
            sign_object(
                classifier,
                {
                    "doc_id": doc_id,
                    "version": 1,
                    "content_sha256": RegistryStore.content_hash(d["content"]),
                    "grade": d["grade"],
                    "basis": d["basis"],
                    "classifier_id": classifier.key_id,
                    "classified_at": "2026-11-29T00:00:00+09:00",
                },
            )
        )
    return entries


def open_corpus(docs: dict[str, dict]) -> list[str]:
    return [d["content"] for d in docs.values() if d["grade"] == "O"] + PUBLIC_TEXTS


def build_world(extra_documents: dict[str, dict] | None = None) -> World:
    """extra_documents는 등록부에만 넣고 O 확정 코퍼스에는 넣지 않는다(오분류 자료 시험용)."""
    admin = SigningKey.generate("CAT-ADMIN-01")
    classifier = SigningKey.generate("CLS-001")
    baseline_admin = SigningKey.generate("GEB-ADMIN-01")
    gateway_key = SigningKey.generate("GW-01")
    users = {uid: SigningKey.generate(uid) for uid in ("user-001", "user-002")}
    inst_key = os.urandom(32)
    clock = [1_800_000_000.0]

    templates, slot_types = sign_catalog(admin)
    catalog = CatalogStore.from_signed(templates, slot_types, KeyRing([admin.verify_key()]))

    all_docs = {**DOCUMENTS, **(extra_documents or {})}
    contents = {doc_id: d["content"] for doc_id, d in all_docs.items()}
    registry = RegistryStore.build(sign_registry(classifier, all_docs), contents, KeyRing([classifier.verify_key()]))
    index = SentenceIndex.build(registry, key=derive_key(inst_key, "sentence-index"))

    baseline_ring = KeyRing([baseline_admin.verify_key()])
    baseline_doc = compile_baseline(load_source(), open_corpus(DOCUMENTS), "GEB-2026-11-29", baseline_admin)
    baseline = load_baseline(baseline_doc, baseline_ring)
    evidence = EvidenceEngine(baseline, key=derive_key(inst_key, "evidence"))

    sessions = SessionStore(derive_key(inst_key, "session"))
    ledger = ResponseLedger()
    user_ring = KeyRing([k.verify_key() for k in users.values()])
    policy = EgressPolicy(
        [
            Destination("ext-ai", Grade.O, frozenset({"ext-gpt2"}), "NODE-EXT-01", True, "외부 상용 AI 모사(OHTTP 경유)"),
            Destination("int-ai", Grade.S, frozenset({"int-llm"}), "NODE-INT-01", False, "기관 내부 S등급 AI(가정)"),
        ],
        version="POL-2026-11-29",
    )
    inspection = InspectionEngine([risky_prompt_inspector()], key=derive_key(inst_key, "inspection"))
    issuer = CertificateIssuer(gateway_key, derive_key(inst_key, "body-salt"), ttl_seconds=120, clock=lambda: clock[0])
    resolver = GradeResolver(catalog, registry, index, sessions, ledger, user_ring)
    pipeline = GatewayPipeline(
        catalog=catalog,
        registry=registry,
        resolver=resolver,
        evidence=evidence,
        sessions=sessions,
        ledger=ledger,
        policy=policy,
        inspection=inspection,
        issuer=issuer,
    )
    gateway_ring = KeyRing([gateway_key.verify_key()])
    node_ext = NodePrecheck("NODE-EXT-01", Grade.O, gateway_ring, clock=lambda: clock[0])
    return World(
        catalog, registry, index, baseline, baseline_doc, sessions, ledger, policy, pipeline,
        gateway_ring, baseline_ring, users, contents, node_ext, clock,
    )
