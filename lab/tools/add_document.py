"""자료를 등급 등록부 원본에 추가한다. 추가한 뒤에는 프로비저닝을 다시 해야 반영된다.

사용: python -m lab.tools.add_document --id D-1101 --grade O --file 내문서.txt --law "공표된 공공데이터" --detail "보도자료"
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from lab.store import read_json, write_json


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True, help="D-와 숫자 4~8자리. 예: D-1101")
    ap.add_argument("--grade", required=True, choices=["O", "S", "C"])
    ap.add_argument("--file", required=True, help="UTF-8 텍스트 파일 경로")
    ap.add_argument("--law", required=True, help="등급 근거(법령·조항)")
    ap.add_argument("--detail", default="")
    ap.add_argument("--datasets", default="lab/datasets")
    a = ap.parse_args()
    if not re.fullmatch(r"D-[0-9]{4,8}", a.id):
        raise SystemExit("자료 ID는 D-1101처럼 'D-' 뒤에 숫자 4~8자리여야 합니다.")
    datasets = Path(a.datasets)
    src_path = datasets / "registry_source.json"
    source = read_json(src_path)
    if any(d["doc_id"] == a.id for d in source["documents"]):
        raise SystemExit(f"이미 있는 자료 ID: {a.id}")
    Path(a.file).read_text(encoding="utf-8")  # UTF-8인지 확인
    name = f"{a.grade}_{a.id}_{Path(a.file).name}"
    shutil.copyfile(a.file, datasets / "documents" / name)
    source["documents"].append({"doc_id": a.id, "file": name, "grade": a.grade, "basis": {"law": a.law, "detail": a.detail}})
    write_json(src_path, source)
    print(f"추가함: {a.id} (등급 {a.grade}). 프로비저닝을 다시 실행하세요.")


if __name__ == "__main__":
    main()
