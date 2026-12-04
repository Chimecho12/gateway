"""측정 전에 고정한 판정 기준(FR-TST-05 발표 전 축소판, O01, O01+). docs/observation/criteria.md 와 같아야 한다(시험이 대조).

바꾸려면 측정 전에 이 파일과 criteria.md 를 함께 고치고 FIXED_AT 을 새로 적는다. 결과를 본 뒤 기준을 고치지 않는다.
"""
from __future__ import annotations

FIXED_AT = "2026-12-04"
SEED = 20261207
INSTITUTIONS = 2  # N. 우연 수준은 1/N
TRAIN_PER_INSTITUTION = 40  # 귀속자(노드 운영자)가 미리 보는 기관별 요청 수
TEST_PER_INSTITUTION = 60  # 판정에 쓰는 기관별 요청 수(n = N × 60)
NEAR_ONE = 0.9

# 구성: (판정 종류, 기대 문구, 기준 문구)
AT01 = {
    "H": ("near_one", "1에 가까움", "Wilson 95% 하한 > 1/N, a ≥ 0.9"),
    "O0": ("at_chance", "1/N 근처", "Wilson 95% 구간이 1/N 을 포함"),
}
AN01 = ("near_one", "a ≈ 1(조건 C3 위반이면 이점이 사라짐)", "Wilson 95% 하한 > 1/N, a ≥ 0.9")
LATER = ["O1", "O2", "AT02", "AT03", "LK01", "AN02", "AN03", "AN04", "AN05"]

O01_REQUESTS_PER_PATH = 3
O01_EXPECT = {
    "plain": "중계자가 평문을 봄(릴레이 평문 보임 ≥ 1)",
    "ohttp-only": "릴레이는 암호문(평문 보임 0), 노드의 기관 식별 필드 0",
    "ohttp": "릴레이는 암호문(평문 보임 0), 노드의 기관 식별 필드 0",
}
O01PLUS_SAMPLES = 5
O01PLUS_EXPECT = {"plain": "중계자가 평문을 봄(노출 = 표본 수)", "ohttp-only": "노출 0건", "ohttp": "노출 0건"}
