"""판정 코드표.

접두어: B=차단·보류, D=탐지(기록), I=정보(기록), N=노드 사전 확인, R=반입(응답).
요구사항 정의서 v1.0의 기존 코드(D-INS, D-SWP, D-DST, D-RPL 등)와 이름이 겹치지 않게 정했다.
B-GRD는 기존 코드의 의미(등급 위반 차단)를 그대로 따른다.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CodeInfo:
    code: str
    action: str  # PASS | BLOCK | HOLD | RECORD
    meaning: str
    basis: str


CODES: dict[str, CodeInfo] = {
    c.code: c
    for c in [
        CodeInfo("PASS", "PASS", "전달 허용", "-"),
        CodeInfo("B-SCH", "BLOCK", "스키마·허용 필드·슬롯 형식·템플릿 위반", "CDS 변환·검증(구조와 필드 값 검증)"),
        CodeInfo("B-UNR", "HOLD", "내용 확보 불가(미등록 자료, 버전 불일치, 확인 안 되는 이전 대화)", "기본지침 제39조의2(분류 의무)"),
        CodeInfo("B-GRD", "BLOCK", "요청 등급이 목적지 등급 상한을 넘음", "기본지침 제66조 ④, 제39조의3"),
        CodeInfo("B-APV", "BLOCK", "승인되지 않은 목적지·모델", "사례집 모델 2 흐름(미승인 AI 차단)"),
        CodeInfo("B-RSK", "BLOCK", "위험 요청(검사 계층)", "U+SASE형 프롬프트 검사, IF-14"),
        CodeInfo("B-HLD", "HOLD", "경보 규칙(미승격 정적 규칙) 등급이 목적지 상한을 넘어 보류(등급은 바꾸지 않음)", "IF-14, 결정·경보 분리(R3)"),
        CodeInfo("I-EVD", "RECORD", "승격된 정적 규칙(결정 규칙)의 근거로 등급 상향", "등급 근거 기준집, 기본지침 제2조 정의"),
        CodeInfo("D-EVD", "RECORD", "작성자 선언·클라이언트 표지보다 정적 근거 등급이 높음(선언·근거 불일치)", "책임 추적, 기본지침 제39조의2"),
        CodeInfo("D-REG", "RECORD", "등록부 등급보다 높은 정적 근거가 나온 자료(등록부 재분류 요청)", "N2SF 2단계 산출물 정합성"),
        CodeInfo("B-ERR", "BLOCK", "내부 오류로 실패 시 차단", "실패 시 차단 원칙"),
        CodeInfo("D-COV", "BLOCK", "매니페스트에 없는 내용이 messages에 포함됨", "CDS 프로토콜 단절, 매니페스트 완전 피복"),
        CodeInfo("D-LBL", "RECORD", "클라이언트 표지가 결정 등급보다 낮음(결정 등급 적용)", "부분 표시와 결정 등급 대조"),
        CodeInfo("I-UPG", "RECORD", "등록 S·C 문장 일치로 등급 상향", "기본지침 제2조 민감등급 다목"),
        CodeInfo("N-OK", "PASS", "노드 사전 확인 통과", "-"),
        CodeInfo("N-SIG", "BLOCK", "확인서 서명 불일치", "검사 우회의 목적지 차단"),
        CodeInfo("N-DST", "BLOCK", "확인서의 목적지 노드가 자신이 아님", "목적지 바꿔치기"),
        CodeInfo("N-GRD", "BLOCK", "확인서 등급이 노드 상한 초과", "기본지침 제66조 ④"),
        CodeInfo("N-EXP", "BLOCK", "확인서 유효기간 경과", "재전송 방지"),
        CodeInfo("N-RPL", "BLOCK", "이미 쓴 확인서 번호(재전송)", "RFC 9458 6.5절(재전송 거부는 서버 책임)"),
        CodeInfo("N-DIG", "BLOCK", "받은 본문이 확인서의 본문 해시와 다름", "검사 후 바꿔치기"),
        CodeInfo("B-TRN", "BLOCK", "전송 구간 실패 또는 노드 거부(세부 코드 T-*, N-*가 함께 기록됨)", "사업자 구간 변조·재전송·목적지 오류"),
        CodeInfo("D-EVI", "BLOCK", "노드 처리 증거가 없거나 확인서·응답과 맞지 않아 응답 반입 보류", "확인서와 처리 증거의 건별 대조(자체 통제)"),
        CodeInfo("T-REQ", "BLOCK", "노드가 요청 캡슐을 열지 못함(전송 중 변조 의심)", "RFC 9458 캡슐 무결성"),
        CodeInfo("T-RES", "BLOCK", "게이트웨이가 응답 캡슐을 열지 못함(전송 중 변조 의심)", "RFC 9458 캡슐 무결성"),
        CodeInfo("T-NET", "BLOCK", "중계 구간 연결 실패 또는 응답 없음", "가용성"),
        CodeInfo("R-LIM", "BLOCK", "응답 형식·크기 위반(반입 거부)", "CDS 반입 흐름 검증"),
    ]
}


def action_of(codes: list[str]) -> str:
    """코드 목록에서 최종 처리를 정한다. BLOCK > HOLD > PASS 순으로 우선한다."""
    actions = {CODES[c].action for c in codes if c in CODES}
    if "BLOCK" in actions:
        return "BLOCK"
    if "HOLD" in actions:
        return "HOLD"
    return "PASS"
