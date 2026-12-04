"""관측 시나리오·비식별 축소 실험의 계산과 고정 기준(FR-TST-04 O01, FR-TST-05 축소판).

OX01 Wilson 구간 값과 판정 규칙
OX02 고정 기준(criteria.py)과 criteria.md 가 같음
OX03 AT01 축소판·AN01: 실제 캡슐 코드로 돌린 결과가 기준을 충족하고 같은 시드면 같은 결과, 결과에 원문·키 없음
OX04 O01 요약: 경로별 판정(① 평문 보임, ②③ 암호문·기관 식별 0, 기록 없음은 전제 미충족)
OX05 경로 비교 JSON 변환
OX06 결과 쓰기는 원문 칸을 거부
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from testkit.observation import criteria, experiment, live, paths, report
from testkit.observation.stats import judge, wilson

ROOT = Path(__file__).resolve().parents[2]


def test_ox01_wilson_interval_and_fixed_judgement():
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-4)
    lo, hi = wilson(120, 120)
    assert lo == pytest.approx(0.9690, abs=1e-4) and hi == 1.0
    with pytest.raises(ValueError):
        wilson(3, 0)
    assert judge("near_one", 1.0, 0.97, 1.0, 0.5, 0.9) == "met"
    assert judge("near_one", 0.85, 0.78, 0.9, 0.5, 0.9) == "not_met"
    assert judge("at_chance", 0.55, 0.46, 0.64, 0.5, 0.9) == "met"
    assert judge("at_chance", 0.7, 0.61, 0.78, 0.5, 0.9) == "not_met"


def test_ox02_criteria_doc_matches_constants():
    text = (ROOT / "docs" / "observation" / "criteria.md").read_text(encoding="utf-8")
    for needle in (f"고정일: {criteria.FIXED_AT}", f"시드: {criteria.SEED}", f"기관 수 N = {criteria.INSTITUTIONS}",
                   f"기관당 학습 {criteria.TRAIN_PER_INSTITUTION}건, 시험 {criteria.TEST_PER_INSTITUTION}건",
                   f"정상 요청 {criteria.O01_REQUESTS_PER_PATH}건", f"최대 {criteria.O01PLUS_SAMPLES}건", "a ≥ 0.9", "1/N 을 포함"):
        assert needle in text, needle
    assert criteria.NEAR_ONE == 0.9


def test_ox03_reduced_attribution_experiment_meets_fixed_criteria():
    a = experiment.run()
    b = experiment.run()
    for name in ("H", "O0", "AN01"):
        assert a["configs"][name]["verdict"] == "met", (name, a["configs"][name])
        assert a["configs"][name]["correct"] == b["configs"][name]["correct"]
        assert a["configs"][name]["n"] == criteria.INSTITUTIONS * criteria.TEST_PER_INSTITUTION
    assert a["configs"]["H"]["inst_fields_seen"] == ["header.authorization"]
    assert a["configs"]["O0"]["inst_fields_seen"] == []
    assert a["configs"]["AN01"]["inst_fields_seen"] == ["header.x-api-key"]
    assert report.forbidden_keys(a) == []
    assert "lab-" not in json.dumps(a)  # 합성 API 키 값은 결과에 남지 않는다


def _rec(observer: str, path: str, plain: bool, fields: list[str]) -> dict:
    return {"obs_version": "1", "ts": 1.0, "observer": observer, "observer_id": "x", "endpoint": "/", "path": path, "src_addr": "10.0.0.1",
            "content_type": "message/ohttp-req" if path == "ohttp" else "application/json", "bytes": 100, "body_sha256": "0" * 64,
            "plaintext_visible": plain, "inst_fields_present": bool(fields), "inst_fields": fields}


def test_ox04_o01_summary_verdicts():
    ok = [{"action": "PASS", "codes": ["PASS"], "policy_version": "p"}]
    plain = live.summarize("plain", [live.Cut([_rec("relay", "plain", True, [])], [_rec("node", "plain", True, [])])], ok)
    assert plain["verdict"] == "met"
    two = live.summarize("ohttp-only", [live.Cut([_rec("relay", "ohttp", False, [])], [_rec("node", "ohttp", True, [])])], ok)
    assert two["verdict"] == "met"
    three = live.summarize("ohttp", [live.Cut([_rec("relay", "ohttp", False, [])], [_rec("node", "ohttp", True, ["certificate.sig.key_id"])])], ok)
    assert three["verdict"] == "not_met" and three["node"]["connection_fields"] == []
    assert "certificate.sig.key_id" in three["note"]
    leak = live.summarize("ohttp", [live.Cut([_rec("relay", "ohttp", True, [])], [])], ok)
    assert leak["verdict"] == "not_met"
    none = live.summarize("ohttp-only", [live.Cut([], [])], [{"action": "BLOCK", "codes": ["B-APV"]}])
    assert none["verdict"] == "precondition"


def test_ox05_path_comparison_json():
    rows = [
        {"aid": "R01", "path": "ohttp-only", "tag": "path-table", "action": "PASS", "codes": ["PASS"], "ok": True, "policy_version": "p-2"},
        {"aid": "R01", "path": "ohttp", "tag": "path-table", "action": "BLOCK", "codes": ["D-DRF"], "ok": True, "policy_version": "p-3"},
        {"aid": "R02", "path": "ohttp", "tag": "other", "action": "BLOCK", "codes": ["D-RPL"], "ok": True, "policy_version": "p-3"},
    ]
    d = paths.build(rows)
    r01 = next(r for r in d["rows"] if r["aid"] == "R01")
    assert r01 == {"aid": "R01", "title": r01["title"], "path2": "통과(탐지 못함)", "path3": "BLOCK D-DRF", "expect3": "BLOCK D-DRF", "ok": True}
    assert next(r for r in d["rows"] if r["aid"] == "R02")["path3"] == "-"
    assert d["policy_version"] == "p-2, p-3"


def test_ox06_report_rejects_raw_fields(tmp_path):
    with pytest.raises(ValueError):
        report.write("bad", {"generated_at": 1, "rows": [{"text": "원문"}]}, ["x"], tmp_path)
    jp, mp = report.write("good", {"generated_at": 1, "rows": []}, ["# t"], tmp_path)
    assert jp.read_bytes().endswith(b"\n") and b"\r\n" not in mp.read_bytes()
