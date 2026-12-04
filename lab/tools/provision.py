"""프로비저닝: 열쇠를 만들고, 자료를 등급 등록부에 올리고, 기준집·문구 지문 색인·정책 묶음을 만들어 영역별 폴더에 나눠 담는다.

영역마다 자기 일에 필요한 열쇠만 받는다(NFR-SEC-03 키 분리). 시험 열쇠는 실행 때마다 새로 만들고 저장소에 넣지 않는다.
  core     : 기관 확인서 키(서명), 공용 경계 키(기관 공용 자료, 외부용 확인서 서명), 기관 HMAC 키, 등록부·자료, 카탈로그,
             정책 묶음(서명본)과 검증용 공개키(정책·노드 증거·분류자·카탈로그·사용자), 시험 발급자 JWKS
  dlp      : 기준집(서명본)과 검증 공개키, 문구 지문 색인(HMAC 표), 기관 HMAC 에서 나눈 dlp 하위 키
  egress   : 외부 노드의 OHTTP 공개 키 설정, 정책 묶음(서명본)과 정책 검증 공개키, 공용 경계 공개키 링
  node     : 외부 노드의 OHTTP 비밀키, 노드 증거 키, 공용 경계 공개키 링(기관 확인서 공개키는 받지 않는다)
  node_int : 내부 노드의 노드 증거 키, 기관 확인서 공개키
  terminal : 카탈로그(공개), 사용자 선언 서명 키, 자료 사본
  issuer   : 시험 발급자 비밀 JWK(실제 Keycloak 을 대신하는 실습용)
  admin    : 정책 서명 키(관리자, control 이 정지 해제 서명에 쓴다)
  pathmon  : 정책 묶음(서명본)과 정책 검증 공개키, OHTTP 공개 키 설정(상태 화면용)
  control  : 정책 묶음(서명본)과 정책 검증 공개키, 시험 발급자 JWKS, 행위자 참조용 HMAC 키

공용 경계 키(FR-CRT-06)는 승인된 기관 게이트웨이들이 함께 쓰는 '기관 공용' 자료다. 처음 만드는 기관은 새로 만들고
(키 ID config.SHARED_BOUNDARY_KID), 다른 기관(예: 실험용 기관 B)은 --shared-boundary-key 로 그 파일을 받아 같은 키·같은 키 ID 를 쓴다.
비밀키는 core 상태 폴더에만 두고, 노드·릴레이·단말 폴더에는 두지 않는다. 기관별 경계 키는 만들지 않는다.

실행: python -m lab.tools.provision --datasets lab/datasets --out state
      python -m lab.tools.provision --out state_b --shared-boundary-key state/core/keys/boundary_shared_signing.json   (기관 B)
"""
from __future__ import annotations

import argparse
import base64
import os
import shutil
from pathlib import Path

from backend.catalog.store import CatalogStore
from backend.common.canonical import derive_key, sha256_hex
from backend.common.grade import Grade
from backend.common.policy import finalize_source, sign_bundle
from backend.common.signing import SigningKey, sign_object
from backend.common.text import normalize_content
from backend.dlp.engines.baseline.baseline import compile_baseline, load_source
from backend.dlp.engines.baseline.fingerprint import SentenceIndex
from backend.gateway.core.labels.registry import RegistryStore
from backend.ohttp.capsule import generate_keypair, key_config
from lab import config
from lab.store import load_signing_key, read_json, write_json
from lab.tools import issuer

ROOT = Path(__file__).resolve().parents[2]
POLICY_SOURCE = ROOT / "config" / "policy" / "policy.json"
DLP_SUBKEYS = ("sentence-index", "dlp-findings", "evidence", "inspection")


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def shared_boundary_key(path: Path | None = None) -> SigningKey:
    """기관 공용 경계 키. 파일을 주면 그 키(다른 기관이 만든 것)를, 없으면 새로 만든다."""
    if path is None:
        return SigningKey.generate(config.SHARED_BOUNDARY_KID)
    key = load_signing_key(path)
    if key.key_id != config.SHARED_BOUNDARY_KID:
        raise ValueError(f"공용 경계 키 ID 가 {config.SHARED_BOUNDARY_KID} 가 아니다")
    return key


def provision(datasets: Path, out: Path, policy_source: Path = POLICY_SOURCE, experimental_ohttp_only: bool = False,
              shared_boundary: Path | None = None) -> dict:
    boundary = shared_boundary_key(shared_boundary)  # out 을 지우기 전에 읽는다
    if out.exists():
        shutil.rmtree(out)
    source = read_json(datasets / "registry_source.json")
    docs = {}
    for item in source["documents"]:
        docs[item["doc_id"]] = {**item, "content": (datasets / "documents" / item["file"]).read_text(encoding="utf-8").strip()}
    public_texts = read_json(datasets / "public_texts.json")

    # 열쇠(용도마다 따로)
    catalog_admin = SigningKey.generate("CAT-ADMIN-01")
    classifier = SigningKey.generate("CLS-001")
    baseline_admin = SigningKey.generate("GEB-ADMIN-01")
    inst_cert = SigningKey.generate("INST-CERT-01")  # 기관 확인서 키
    policy_admin = SigningKey.generate("POL-ADMIN-01")  # 정책 서명 키
    node_ext = SigningKey.generate(config.EXT_NODE_KEY_ID)  # 노드 증거 키
    node_int = SigningKey.generate(config.INT_NODE_KEY_ID)
    users = [SigningKey.generate(uid) for uid in source.get("users", ["user-001"])]
    hmac_master = os.urandom(32)  # 기관 HMAC 키
    issuer_private, issuer_jwks = issuer.generate()  # 시험 발급자 키

    templates, slot_types = CatalogStore.load_sources()
    catalog = {"templates": [sign_object(catalog_admin, t) for t in templates], "slot_types": [sign_object(catalog_admin, s) for s in slot_types]}
    registry = [
        sign_object(
            classifier,
            {
                "doc_id": doc_id,
                "version": 1,
                "content_sha256": RegistryStore.content_hash(d["content"]),
                "grade": d["grade"],
                "basis": d["basis"],
                "classifier_id": classifier.key_id,
                "classified_at": source.get("classified_at", "2026-11-29T00:00:00+09:00"),
            },
        )
        for doc_id, d in docs.items()
    ]
    open_corpus = [d["content"] for d in docs.values() if d["grade"] == "O" and not d.get("exclude_from_open_corpus")] + public_texts
    baseline = compile_baseline(load_source(), open_corpus, source.get("baseline_version", "GEB-LAB-1"), baseline_admin)
    dlp_keys = {label: derive_key(hmac_master, label) for label in DLP_SUBKEYS}
    index = SentenceIndex.build(((doc_id, Grade.parse(d["grade"]), normalize_content(d["content"])) for doc_id, d in docs.items()), dlp_keys["sentence-index"])
    ohttp_sk, ohttp_pk = generate_keypair()
    ohttp_config = key_config(config.OHTTP_KEY_ID, ohttp_pk)

    policy_src = read_json(policy_source)
    if experimental_ohttp_only:
        policy_src["experiments"]["ohttp_only"] = True
    bundle = sign_bundle(policy_admin, finalize_source(policy_src, {config.EXT_DEST: sha256_hex(ohttp_config)}))

    core = out / "core"
    write_json(core / "catalog.json", catalog)
    write_json(core / "registry.json", registry)
    for doc_id, d in docs.items():
        (core / "documents").mkdir(parents=True, exist_ok=True)
        (core / "documents" / f"{doc_id}.txt").write_text(d["content"], encoding="utf-8")
    write_json(core / "keys" / "inst_cert_signing.json", inst_cert.to_record())
    write_json(core / "keys" / config.SHARED_BOUNDARY_KEY_FILE, boundary.to_record())
    write_json(core / "keys" / "hmac_key.json", {"key": b64(hmac_master)})
    write_json(core / "rings" / "catalog_admin.json", [catalog_admin.verify_key().to_record()])
    write_json(core / "rings" / "classifier.json", [classifier.verify_key().to_record()])
    write_json(core / "rings" / "users.json", [u.verify_key().to_record() for u in users])
    write_json(core / "rings" / "nodes.json", [node_ext.verify_key().to_record(), node_int.verify_key().to_record()])
    write_json(core / "rings" / "policy.json", [policy_admin.verify_key().to_record()])
    write_json(core / "policy" / "policy_bundle.json", bundle)
    write_json(core / "oidc" / "jwks.json", issuer_jwks)
    write_json(core / "oidc" / "config.json", {"issuer": issuer.ISSUER, "audience": issuer.AUDIENCE, "algorithms": [issuer.ALGORITHM], "allowed_roles": ["n2sf-user"]})

    dlp = out / "dlp"
    write_json(dlp / "baseline.json", baseline)
    write_json(dlp / "rings" / "baseline_admin.json", [baseline_admin.verify_key().to_record()])
    write_json(dlp / "fingerprint.json", index.to_record())
    write_json(dlp / "keys" / "dlp_hmac.json", {label: b64(key) for label, key in dlp_keys.items()})

    egress = out / "egress"
    write_json(egress / "ohttp_key_config.json", {"key_config": b64(ohttp_config)})
    write_json(egress / "policy" / "policy_bundle.json", bundle)
    write_json(egress / "rings" / "policy.json", [policy_admin.verify_key().to_record()])
    write_json(egress / "rings" / config.SHARED_BOUNDARY_RING_FILE, [boundary.verify_key().to_record()])
    egress_key = {"key": b64(os.urandom(32))}
    for service in (core, egress):
        write_json(service / "keys" / "core_to_egress.json", egress_key)

    write_json(out / "node" / "ohttp_private.json", {"key_id": config.OHTTP_KEY_ID, "private": b64(ohttp_sk)})
    write_json(out / "node" / "evidence_signing.json", node_ext.to_record())
    write_json(out / "node" / config.SHARED_BOUNDARY_RING_FILE, [boundary.verify_key().to_record()])
    write_json(out / "node_int" / "evidence_signing.json", node_int.to_record())
    write_json(out / "node_int" / "inst_cert_ring.json", [inst_cert.verify_key().to_record()])

    term = out / "terminal"
    write_json(term / "catalog.json", catalog)
    write_json(term / "rings" / "catalog_admin.json", [catalog_admin.verify_key().to_record()])
    for u in users:
        write_json(term / "keys" / f"{u.key_id}.json", u.to_record())
    for doc_id, d in docs.items():
        (term / "documents").mkdir(parents=True, exist_ok=True)
        (term / "documents" / f"{doc_id}.txt").write_text(d["content"], encoding="utf-8")
    pathmon = out / "pathmon"
    telemetry_keys = {source: b64(os.urandom(32)) for source in ("core", "egress")}
    for service, key in telemetry_keys.items():
        write_json(out / service / "keys" / "telemetry.json", {service: key})
    write_json(pathmon / "keys" / "telemetry.json", telemetry_keys)
    write_json(pathmon / "policy" / "policy_bundle.json", bundle)
    write_json(pathmon / "rings" / "policy.json", [policy_admin.verify_key().to_record()])
    write_json(pathmon / "ohttp_key_config.json", {"key_id": config.OHTTP_KEY_ID, "key_config": b64(ohttp_config)})
    control = out / "control"  # 관리망 제어(8087): 정책 묶음·검증 공개키·관리자 토큰 검증값·행위자 참조용 HMAC 키
    write_json(control / "policy" / "policy_bundle.json", bundle)
    write_json(control / "rings" / "policy.json", [policy_admin.verify_key().to_record()])
    write_json(control / "oidc" / "jwks.json", issuer_jwks)
    write_json(control / "oidc" / "config.json", {"issuer": issuer.ISSUER, "audience": issuer.AUDIENCE, "algorithms": [issuer.ALGORITHM], "allowed_roles": ["n2sf-user", "n2sf-admin"]})
    write_json(control / "keys" / "actor_hmac.json", {"key": b64(os.urandom(32))})
    (out / "relay").mkdir(parents=True)
    write_json(out / "issuer" / issuer.KEY_FILE, issuer_private)
    write_json(out / "admin" / "keys" / "policy_signing.json", policy_admin.to_record())
    for live in ("policy_live", "obs", "control_data"):  # Compose 가 붙이는 쓰기 폴더(운영 중 정책, 시험 관측, control 이력)
        (out / live).mkdir(parents=True, exist_ok=True)

    decisive = [r["spec"]["rule_id"] for r in baseline["rules"] if r["strength"] == "DECISIVE"]
    return {
        "documents": {g: sum(1 for d in docs.values() if d["grade"] == g) for g in "OSC"},
        "decisive_rules": decisive,
        "rules_total": len(baseline["rules"]),
        "policy_version": bundle["policy_version"],
        "experimental_ohttp_only": bundle["experiments"]["ohttp_only"],
        "boundary_kid": boundary.key_id,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default="lab/datasets")
    ap.add_argument("--out", default="state")
    ap.add_argument("--policy", default=str(POLICY_SOURCE))
    ap.add_argument("--experimental-ohttp-only", action="store_true", help="경로 ② 실험 정책을 켠 정책 묶음으로 서명한다")
    ap.add_argument("--shared-boundary-key", default=None, help="다른 기관이 만든 공용 경계 키 파일(기관 공용 자료). 없으면 새로 만든다")
    args = ap.parse_args()
    shared = Path(args.shared_boundary_key) if args.shared_boundary_key else None
    summary = provision(Path(args.datasets), Path(args.out), Path(args.policy), args.experimental_ohttp_only, shared)
    d = summary["documents"]
    print("프로비저닝 완료")
    print(f"  등급 등록부: 공개(O) {d['O']}건, 민감(S) {d['S']}건, 기밀(C) {d['C']}건")
    print(f"  등급 근거 기준집: 규칙 {summary['rules_total']}개 중 결정 규칙 {len(summary['decisive_rules'])}개")
    print("  결정 규칙: " + ", ".join(summary["decisive_rules"]))
    print(f"  정책 묶음: {summary['policy_version']} (경로 ② 실험 정책 {'켬' if summary['experimental_ohttp_only'] else '끔'})")
    print(f"  공용 경계 키: {summary['boundary_kid']} ({'받은 기관 공용 파일' if shared else '새로 만듦'})")
    print(f"  영역별 폴더: {args.out}/core, dlp, egress, node, node_int, terminal, relay, issuer, admin, pathmon, control")


if __name__ == "__main__":
    main()
