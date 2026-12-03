"""모의 AI 모델.

실습의 판정은 응답 품질과 무관하므로, 같은 입력에 항상 같은 답을 내는 간단한 모델을 쓴다.
실제 모델을 붙이려면 generate 함수만 바꾸면 된다(입력: OpenAI 형식 messages, 출력: 문자열).
"""
from __future__ import annotations

MODEL_ID = "mock-llm-1"


def generate(messages: list[dict]) -> str:
    user = messages[-1]["content"]
    docs = user.count("[자료 ")
    first_line = next((line for line in user.splitlines() if line.strip()), "")
    return f"[모의 응답] 요청 {len(user)}자, 자료 {docs}건을 받았습니다. 요청 첫 줄: {first_line[:40]}"
