"""직접 질문 보내기. 원하는 문장과 자료로 요청을 만들어 게이트웨이의 판정을 본다.

사용: python -m lab.terminal.ask --text "교육 일정을 요약해 줘" --doc D-1001
옵션: --declare O|S|C|none   작성자 등급 선언(기본 O, none은 선언 없이 전송)
      --model ext-ai|int-ai  목적지(기본 ext-ai: 외부 AI)
      --transport ohttp|plain|ohttp-only(경로 ② 실험 정책일 때만)
"""
from __future__ import annotations

import argparse

from lab import config
from lab.terminal.client import ACTION_KO, Terminal
from lab.terminal.scenarios import _sid


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--doc", action="append", default=[])
    ap.add_argument("--declare", default="O", choices=["O", "S", "C", "none"])
    ap.add_argument("--model", default=config.EXT_MODEL, choices=[config.EXT_MODEL, config.INT_MODEL])
    ap.add_argument("--transport", default="ohttp", choices=["ohttp", "plain", "ohttp-only"])
    a = ap.parse_args()
    t = Terminal()
    declare = None if a.declare == "none" else a.declare
    text = a.text.replace("\\n", "\n")
    builder = t.client.request("TPL-QA-DOC-01" if a.doc else "TPL-FREE-01", _sid(), model=a.model)
    for doc_id in a.doc:
        if doc_id not in t.documents:
            raise SystemExit(f"업무 단말에 없는 자료: {doc_id}. 가진 자료: {', '.join(sorted(t.documents))}")
        builder.document(doc_id, claimed="O")
    builder.free_text(text, declare=declare, claimed=declare or "O")
    reply = t.send(builder.build(claimed_grade=declare or "O"), transport=a.transport)
    print(f"판정 : {reply.action} ({ACTION_KO.get(reply.action, '?')})   등급: {reply.grade or '-'}   경로: {reply.transport or '-'}")
    print(f"코드 : {', '.join(reply.codes)}")
    for e in reply.explain:
        print(f"  {e['code']}: {e['meaning']}")
    for n in reply.notices:
        print(f"근거 : {n}")
    if reply.content:
        print(f"응답 : {reply.content}")


if __name__ == "__main__":
    main()
