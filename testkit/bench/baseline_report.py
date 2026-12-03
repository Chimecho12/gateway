"""기준집 승격 시험 결과표 출력(적절성 평가 증적용).

실행: python -m testkit.bench.baseline_report
"""
from __future__ import annotations

from testkit.fixtures import build_world


def main() -> None:
    w = build_world()
    b = w.baseline
    print(f"기준집 {b.version}  hash={b.baseline_hash[:16]}  O코퍼스 hash={b.open_corpus_hash[:16]}")
    print(f"{'규칙':<24}{'계층':<9}{'목표':<10}{'결과':<10}{'O 오탐':>6}{'양성 탐지':>10}")
    for r in b.rules:
        p = r.promotion
        print(f"{r.spec.rule_id:<24}{r.spec.tier:<9}{r.spec.target_strength:<10}{r.strength:<10}{p.open_corpus_hits:>6}{p.positives_detected:>6}/{p.positives_total:<3}")


if __name__ == "__main__":
    main()
