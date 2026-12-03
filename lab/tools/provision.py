"""프로비저닝: 열쇠를 만들고, 자료를 등급 등록부에 올리고, 등급 근거 기준집을 컴파일해 영역별 폴더에 나눠 담는다.

영역마다 자기 일에 필요한 것만 받는다(논문의 '등급별 암호키 소유'와 같은 원칙).
  core     : 게이트웨이 서명 키, 기관 키, 등록부·자료, 기준집, 카탈로그, 검증용 공개키들
  egress   : 외부 노드의 OHTTP 공개 키 설정만
  node     : 외부 노드의 OHTTP 비밀키, 증거 서명 키, 게이트웨이 공개키
  node_int : 내부 노드의 증거 서명 키, 게이트웨이 공개키
  terminal : 카탈로그(공개), 사용자 서명 키, 자료 사본

실행: python -m lab.tools.provision --datasets lab/datasets --out state
"""
from __future__ import annotations

import argparse
import base64
import os
import shutil
from pathlib import Path

from backend.catalog.store import CatalogStore
from backend.common.signing import SigningKey, sign_object
from backend.gateway.evidence.baseline import compile_baseline, load_source
from backend.gateway.labels.registry import RegistryStore
from backend.ohttp.capsule import generate_keypair, key_config
from lab import config
from lab.store import read_json, write_json


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def provision(datasets: Path, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    source = read_json(datasets / "registry_source.json")
    docs = {}
    for item in source["documents"]:
        docs[item["doc_id"]] = {**item, "content": (datasets / "documents" / item["file"]).read_text(encoding="utf-8").strip()}
    public_texts = read_json(datasets / "public_texts.json")

    admin = SigningKey.generate("CAT-ADMIN-01")
    classifier = SigningKey.generate("CLS-001")
    baseline_admin = SigningKey.generate("GEB-ADMIN-01")
    gateway = SigningKey.generate("GW-01")
    node_ext = SigningKey.generate(config.EXT_NODE_KEY_ID)
    node_int = SigningKey.generate(config.INT_NODE_KEY_ID)
    users = [SigningKey.generate(uid) for uid in source.get("users", ["user-001"])]

    templates, slot_types = CatalogStore.load_sources()
    catalog = {"templates": [sign_object(admin, t) for t in templates], "slot_types": [sign_object(admin, s) for s in slot_types]}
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
    ohttp_sk, ohttp_pk = generate_keypair()

    core = out / "core"
    write_json(core / "catalog.json", catalog)
    write_json(core / "registry.json", registry)
    write_json(core / "baseline.json", baseline)
    for doc_id, d in docs.items():
        (core / "documents").mkdir(parents=True, exist_ok=True)
        (core / "documents" / f"{doc_id}.txt").write_text(d["content"], encoding="utf-8")
    write_json(core / "keys" / "gateway_signing.json", gateway.to_record())
    write_json(core / "keys" / "inst_key.json", {"key": b64(os.urandom(32))})
    write_json(core / "rings" / "catalog_admin.json", [admin.verify_key().to_record()])
    write_json(core / "rings" / "classifier.json", [classifier.verify_key().to_record()])
    write_json(core / "rings" / "baseline_admin.json", [baseline_admin.verify_key().to_record()])
    write_json(core / "rings" / "users.json", [u.verify_key().to_record() for u in users])
    write_json(core / "rings" / "nodes.json", [node_ext.verify_key().to_record(), node_int.verify_key().to_record()])

    (out / "egress").mkdir(parents=True)
    write_json(out / "egress" / "ohttp_key_config.json", {"key_config": b64(key_config(config.OHTTP_KEY_ID, ohttp_pk))})

    write_json(out / "node" / "ohttp_private.json", {"key_id": config.OHTTP_KEY_ID, "private": b64(ohttp_sk)})
    write_json(out / "node" / "evidence_signing.json", node_ext.to_record())
    write_json(out / "node" / "gateway_ring.json", [gateway.verify_key().to_record()])
    write_json(out / "node_int" / "evidence_signing.json", node_int.to_record())
    write_json(out / "node_int" / "gateway_ring.json", [gateway.verify_key().to_record()])

    term = out / "terminal"
    write_json(term / "catalog.json", catalog)
    write_json(term / "rings" / "catalog_admin.json", [admin.verify_key().to_record()])
    for u in users:
        write_json(term / "keys" / f"{u.key_id}.json", u.to_record())
    for doc_id, d in docs.items():
        (term / "documents").mkdir(parents=True, exist_ok=True)
        (term / "documents" / f"{doc_id}.txt").write_text(d["content"], encoding="utf-8")
    (out / "relay").mkdir(parents=True)

    decisive = [r["spec"]["rule_id"] for r in baseline["rules"] if r["strength"] == "DECISIVE"]
    return {"documents": {g: sum(1 for d in docs.values() if d["grade"] == g) for g in "OSC"}, "decisive_rules": decisive, "rules_total": len(baseline["rules"])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default="lab/datasets")
    ap.add_argument("--out", default="state")
    args = ap.parse_args()
    summary = provision(Path(args.datasets), Path(args.out))
    d = summary["documents"]
    print("프로비저닝 완료")
    print(f"  등급 등록부: 공개(O) {d['O']}건, 민감(S) {d['S']}건, 기밀(C) {d['C']}건")
    print(f"  등급 근거 기준집: 규칙 {summary['rules_total']}개 중 결정 규칙 {len(summary['decisive_rules'])}개")
    print("  결정 규칙: " + ", ".join(summary["decisive_rules"]))
    print(f"  영역별 폴더: {args.out}/core, egress, node, node_int, terminal, relay")


if __name__ == "__main__":
    main()
