"""릴레이·노드 제어 도구. 해당 컨테이너 안에서 자기 자신(127.0.0.1)에게 명령한다.

사용: python -m lab.tools.ctl relay mode tamper_request
      python -m lab.tools.ctl relay observed
      python -m lab.tools.ctl relay clear
      python -m lab.tools.ctl node mode swap_response
"""
from __future__ import annotations

import json
import sys

import httpx

PORTS = {"relay": 8082, "node": 8083}


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in PORTS:
        print(__doc__)
        sys.exit(2)
    target, cmd = sys.argv[1], sys.argv[2]
    base = f"http://127.0.0.1:{PORTS[target]}/admin"
    if cmd == "mode" and len(sys.argv) == 4:
        r = httpx.post(f"{base}/mode/{sys.argv[3]}")
        print(f"{target} 모드: {r.json().get('mode', r.json())}")
    elif cmd == "clear":
        httpx.post(f"{base}/clear")
        print("관찰 기록을 비웠습니다.")
    elif cmd == "observed":
        state = httpx.get(f"{base}/state").json()
        print(f"현재 모드: {state['mode']}")
        for o in state["observed"][-5:]:
            seen = o["readable_text_seen"]
            print(f"- 경로 {o['path']:<5} {o['bytes']:>5}바이트  앞부분(16진수) {o['first_bytes_hex']}")
            print(f"  중계자가 읽은 글자: {seen!r}" if seen else "  중계자가 읽은 글자: 없음(암호문)")
    else:
        print(json.dumps(httpx.get(f"{base}/state").json(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
