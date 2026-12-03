"""영역별 상태 폴더에서 게이트웨이 구성요소를 조립한다."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

from backend.catalog.store import CatalogStore
from backend.common.canonical import derive_key
from backend.common.grade import Grade
from backend.common.signing import KeyRing
from backend.gateway.certificate.builder import CertificateIssuer
from backend.gateway.evidence.baseline import Baseline, load_baseline
from backend.gateway.evidence.engine import EvidenceEngine
from backend.gateway.grading.resolver import GradeResolver
from backend.gateway.inspection.engine import InspectionEngine
from backend.gateway.inspection.rules import risky_prompt_inspector
from backend.gateway.labels.registry import RegistryStore
from backend.gateway.labels.sentence_index import SentenceIndex
from backend.gateway.labels.session import ResponseLedger, SessionStore
from backend.gateway.pipeline import GatewayPipeline
from backend.gateway.policy.egress import Destination, EgressPolicy
from lab import config
from lab.store import load_ring, load_signing_key, read_json


@dataclass
class CoreRuntime:
    pipeline: GatewayPipeline
    policy: EgressPolicy
    node_keys: KeyRing
    baseline: Baseline
    registry: RegistryStore


def load_catalog(state: Path) -> CatalogStore:
    doc = read_json(state / "catalog.json")
    return CatalogStore.from_signed(doc["templates"], doc["slot_types"], load_ring(state / "rings" / "catalog_admin.json"))


def load_documents(state: Path) -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted((state / "documents").glob("*.txt"))}


def build_core(state: Path) -> CoreRuntime:
    """서명이 하나라도 맞지 않으면 예외가 나고 서비스는 기동하지 않는다(실패 시 차단)."""
    inst_key = base64.b64decode(read_json(state / "keys" / "inst_key.json")["key"])
    catalog = load_catalog(state)
    registry = RegistryStore.build(read_json(state / "registry.json"), load_documents(state), load_ring(state / "rings" / "classifier.json"))
    index = SentenceIndex.build(registry, key=derive_key(inst_key, "sentence-index"))
    baseline = load_baseline(read_json(state / "baseline.json"), load_ring(state / "rings" / "baseline_admin.json"))
    sessions = SessionStore(derive_key(inst_key, "session"))
    ledger = ResponseLedger()
    policy = EgressPolicy(
        [
            Destination(config.EXT_MODEL, Grade.O, frozenset({config.EXT_MODEL}), config.EXT_NODE_KEY_ID, True, "외부 상용 AI(공개 등급만, OHTTP 경유)"),
            Destination(config.INT_MODEL, Grade.S, frozenset({config.INT_MODEL}), config.INT_NODE_KEY_ID, False, "기관 내부 AI(민감 등급까지, 가정)"),
        ],
        version="POL-LAB-1",
    )
    pipeline = GatewayPipeline(
        catalog=catalog,
        registry=registry,
        resolver=GradeResolver(catalog, registry, index, sessions, ledger, load_ring(state / "rings" / "users.json")),
        evidence=EvidenceEngine(baseline, key=derive_key(inst_key, "evidence")),
        sessions=sessions,
        ledger=ledger,
        policy=policy,
        inspection=InspectionEngine([risky_prompt_inspector()], key=derive_key(inst_key, "inspection")),
        issuer=CertificateIssuer(load_signing_key(state / "keys" / "gateway_signing.json"), derive_key(inst_key, "body-salt"), ttl_seconds=120),
    )
    return CoreRuntime(pipeline, policy, load_ring(state / "rings" / "nodes.json"), baseline, registry)
