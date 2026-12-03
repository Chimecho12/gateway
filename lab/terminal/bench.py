"""지연 시간 측정. 같은 정상 요청을 여러 번 보내 경로별 지연을 비교한다.

사용: python -m lab.terminal.bench --n 30
"""
from __future__ import annotations

import argparse
import statistics
import time

from lab.terminal.client import Terminal
from lab.terminal.scenarios import _summary


def measure(t: Terminal, transport: str, n: int) -> list[float]:
    out = []
    for _ in range(n):
        body = _summary(t).document("D-1001").free_text("짧게 요약해 주세요.").build()
        start = time.perf_counter()
        reply = t.send(body, transport=transport)
        if reply.action == "PASS":
            out.append((time.perf_counter() - start) * 1000)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    n = ap.parse_args().n
    t = Terminal()
    measure(t, "ohttp", 3)  # 예열
    print(f"{'경로':<8}{'성공':>6}{'중앙값(ms)':>12}{'p95(ms)':>10}")
    for transport in ("plain", "ohttp"):
        xs = sorted(measure(t, transport, n))
        if not xs:
            print(f"{transport:<8}{0:>6}{'-':>12}{'-':>10}")
            continue
        p95 = xs[min(len(xs) - 1, int(len(xs) * 0.95))]
        print(f"{transport:<8}{len(xs):>6}{statistics.median(xs):>12.1f}{p95:>10.1f}")


if __name__ == "__main__":
    main()
