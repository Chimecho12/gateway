"""감사 기록 보기. 게이트웨이가 남긴 최근 판정 기록을 요약해 보여 준다.

사용: python -m lab.terminal.audit --last 5
"""
from __future__ import annotations

import argparse
import time

import httpx

from lab import config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--last", type=int, default=5)
    records = httpx.get(f"{config.CORE_URL}/audit", params={"n": ap.parse_args().last}, timeout=config.HTTP_TIMEOUT).json()
    for r in records:
        when = time.strftime("%H:%M:%S", time.localtime(r["ts"]))
        print(f"{when}  {r['action']:<5} 등급 {r.get('aggregate_grade', '-'):<2} 경로 {str(r.get('transport')):<8} 코드 {', '.join(r['codes'])}")
        for c in (r.get("statement") or {}).get("components", []):
            rules = ", ".join(e["rule_id"] for e in c["evidence"]) or "-"
            print(f"    {c['cid']:<4}{c['kind']:<10} 등급 {c['grade']}  결정 주체 {c['basis_kind']:<10} 정적 근거 {rules}")


if __name__ == "__main__":
    main()
