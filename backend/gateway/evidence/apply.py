"""근거 적용과 등급 근거서 작성.

결정 규칙의 근거는 구성요소 등급을 올린다(내리지 않는다).
- I-EVD: 정적 근거로 등급이 올라감
- D-EVD: 작성자 선언·클라이언트 표지보다 근거 등급이 높음(선언·근거 불일치)
- D-REG: 등록부가 O·S로 정한 자료에서 더 높은 근거가 나옴(등록부 재분류 요청 대상)
등급 근거서는 구성요소마다 등급, 결정 주체, 정적 근거(법적 연결 사슬)를 모은 기록이며,
해시가 확인서에 서명된다. 원문은 들어가지 않는다.
"""
from __future__ import annotations

from dataclasses import replace

from backend.common.canonical import hash_obj
from backend.common.grade import Grade, highest
from backend.gateway.grading.resolver import Resolution

from .engine import EvidenceResult
from .baseline import Baseline


def apply_evidence(res: Resolution, ev: EvidenceResult) -> list[str]:
    codes: list[str] = []
    updated = []
    for comp in res.components:
        floor = ev.decisive_floor.get(comp.cid)
        if floor is not None and floor > comp.grade:
            codes.append("I-EVD")
            if floor > comp.claimed:
                codes.append("D-EVD")
            if comp.basis_kind == "registry":
                codes.append("D-REG")
            comp = replace(comp, grade=floor, notes=comp.notes + ("정적 근거로 상향",))
        updated.append(comp)
    res.components = updated
    if updated:
        res.aggregate = max(res.aggregate, highest(c.grade for c in updated))
    return list(dict.fromkeys(codes))


def build_statement(res: Resolution, ev: EvidenceResult, baseline: Baseline) -> dict:
    by_cid: dict[str, list[dict]] = {}
    for item in ev.items:
        by_cid.setdefault(item.cid, []).append(item.to_record())
    for up in res.upgrades:
        by_cid.setdefault(up["cid"], []).append(
            {
                "rule_id": "REG-FP",
                "title": "등록 S·C 자료 문구 일치",
                "cid": up["cid"],
                "grade": up["to"],
                "strength": "DECISIVE",
                "tier": "REGISTRY",
                "legal_chain": [f"등급 등록부 {', '.join(up['doc_ids'])}", "국가 사이버보안 기본지침 제2조 민감등급 업무정보 다목(주요 내용 문장·문구)"],
                "ho": None,
                "span_digest": None,
            }
        )
    return {
        "baseline_version": baseline.version,
        "baseline_hash": baseline.baseline_hash,
        "aggregate_grade": str(res.aggregate),
        "session_floor": str(res.session_floor),
        "components": [
            {
                "cid": c.cid,
                "kind": c.kind,
                "grade": str(c.grade),
                "claimed": str(c.claimed),
                "basis_kind": c.basis_kind,
                "basis_hash": c.basis_hash(),
                "notes": list(c.notes),
                "evidence": by_cid.get(c.cid, []),
            }
            for c in res.components
        ],
    }


def statement_digest(statement: dict) -> str:
    return hash_obj(statement)


def notices(statement: dict, only_above: Grade | None = None) -> list[str]:
    """사용자 안내문. 일치한 원문은 보여 주지 않고 규칙 이름과 법적 근거만 보여 준다."""
    lines = []
    for comp in statement["components"]:
        for e in comp["evidence"]:
            if only_above is not None and Grade.parse(e["grade"]) <= only_above:
                continue
            kind = "결정 근거" if e["strength"] == "DECISIVE" else "경보"
            lines.append(f"[{comp['cid']}] {e['title']} → 최소 {e['grade']} ({kind}): " + " → ".join(e["legal_chain"]))
    return lines
