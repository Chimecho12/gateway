"""감사 기록 보기. 게이트웨이가 남긴 최근 판정 기록을 요약해 보여 준다.

사용: python -m lab.terminal.audit --last 5
"""
from __future__ import annotations

import argparse
import time

import httpx

from lab import config
from backend.common import http as safe_http
from backend.common.oidc import ADMIN_ROLE
from lab.terminal.client import access_token


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--last", type=int, default=5)
    headers = {"authorization": f"Bearer {access_token('admin-001', ADMIN_ROLE)}"}
    with httpx.Client(timeout=config.HTTP_TIMEOUT) as client:
        response = safe_http.request(client, "GET", f"{config.CORE_URL}/v1/verdicts", params={"limit": ap.parse_args().last}, headers=headers)
    if response.status_code != 200:
        ap.exit(1, f"판정 기록 조회 실패(HTTP {response.status_code})\n")
    listing = response.json()
    for r in reversed(listing["records"]):
        when = time.strftime("%H:%M:%S", time.localtime(r["ts"]))
        print(f"{when}  {r['action']:<5} 등급 {r.get('aggregate_grade') or '-':<2} 경로 {str(r.get('path_mode')):<10} 코드 {', '.join(r['codes'])}")
        detail = r.get("detail", {})
        rules = detail.get("evidence", {})
        for c in detail.get("components", []):
            print(f"    {c['cid']:<4}{c['kind']:<10} 등급 {c['grade']}  결정 주체 {c['basis_kind']}")
        if rules:
            print(f"    정적 근거: 결정 {', '.join(rules.get('decisive_rules', [])) or '-'} / 경보 {', '.join(rules.get('advisory_rules', [])) or '-'}")


if __name__ == "__main__":
    main()
