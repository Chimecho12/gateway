"""구성요소별 등급 결정기.

등급을 정할 수 있는 근거(결정 근거)만 사용한다(R3).
  템플릿·슬롯   : 서명된 카탈로그 (O 고정)
  자료·RAG 조각 : 서명된 등급 등록부
  이전 대화     : 응답 원장
  자유 입력     : 작성자 선언(서명) + 등록 문장 정확 일치(상향만)
  세션          : 세션 하한(R4)
검사 계층(DLP 등)의 결과는 여기서 쓰지 않는다. 등급을 바꾸지 못하고 보류만 일으킨다.

규칙
  R1 요청 등급 = 구성요소 등급과 세션 하한의 최댓값
  R2 내용은 있으나 결정 주체가 없으면 S
  R4 세션 하한은 내려가지 않는다
  표지 규칙: 실효 등급 = max(클라이언트 표지, 결정 등급). 표지가 낮으면 D-LBL로 기록한다.
  보류 규칙: 내용 자체를 확보할 수 없으면(미등록 자료, 버전 불일치, 원장에 없는 이전 대화) B-UNR
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.catalog.models import TemplateEntry
from backend.catalog.store import CatalogStore
from backend.common.canonical import hash_obj, hash_text
from backend.common.grade import UNRESOLVED_DEFAULT, Grade, highest
from backend.common.signing import KeyRing
from backend.common.text import normalize_content
from backend.gateway.labels.registry import RegistryStore
from backend.gateway.labels.sentence_index import SentenceIndex
from backend.gateway.labels.session import ResponseLedger, SessionStore
from backend.gateway.manifest.renderer import RenderPart

from .declaration import ATTESTATIONS, declaration_payload


@dataclass(frozen=True)
class ResolvedComponent:
    cid: str
    kind: str
    grade: Grade
    determined: Grade
    claimed: Grade
    basis_kind: str  # catalog | slot_type | registry | ledger | author | unresolved
    basis_ref: dict
    part: RenderPart
    notes: tuple[str, ...] = ()

    def basis_hash(self) -> str:
        return hash_obj({"kind": self.basis_kind, "ref": self.basis_ref})


@dataclass
class Resolution:
    template: TemplateEntry | None
    components: list[ResolvedComponent] = field(default_factory=list)
    session_floor: Grade = Grade.O
    aggregate: Grade = Grade.O
    codes: list[str] = field(default_factory=list)
    upgrades: list[dict] = field(default_factory=list)
    label_mismatches: list[str] = field(default_factory=list)
    unresolved_content: list[str] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)

    def parts(self) -> list[RenderPart]:
        return [c.part for c in self.components]


class GradeResolver:
    def __init__(
        self,
        catalog: CatalogStore,
        registry: RegistryStore,
        index: SentenceIndex,
        sessions: SessionStore,
        ledger: ResponseLedger,
        user_keys: KeyRing,
    ) -> None:
        self._catalog = catalog
        self._registry = registry
        self._index = index
        self._sessions = sessions
        self._ledger = ledger
        self._user_keys = user_keys

    def resolve(self, manifest: dict) -> Resolution:
        tpl_ref = manifest["template"]
        template = self._catalog.template(tpl_ref["template_id"], tpl_ref["version"])
        res = Resolution(template=template)
        if template is None:
            res.schema_errors.append("카탈로그에 없는 템플릿")
            return res

        session_id = manifest["session"]["session_id"]
        res.session_floor = self._sessions.floor(session_id)
        request_id = manifest["request_id"]
        slot_names_seen: set[str] = set()

        for comp in manifest["components"]:
            kind = comp["kind"]
            if kind == "slot":
                resolved = self._resolve_slot(comp, template, slot_names_seen, res)
            elif kind == "document":
                resolved = self._resolve_document(comp, res)
            elif kind == "rag_chunk":
                resolved = self._resolve_rag(comp, res)
            elif kind == "history":
                resolved = self._resolve_history(comp, session_id, res)
            elif kind == "free_text":
                resolved = self._resolve_free_text(comp, request_id, res)
            else:  # 스키마가 막지만 방어적으로 둔다
                res.schema_errors.append(f"알 수 없는 구성요소: {kind}")
                resolved = None
            if resolved is not None:
                if resolved.claimed < resolved.determined:
                    res.label_mismatches.append(resolved.cid)
                res.components.append(resolved)

        grades = [c.grade for c in res.components] + [res.session_floor, Grade.O]
        res.aggregate = max(highest(grades), Grade.parse(manifest["claimed_grade"]))
        if res.label_mismatches:
            res.codes.append("D-LBL")
        if res.upgrades:
            res.codes.append("I-UPG")
        if res.unresolved_content:
            res.codes.append("B-UNR")
        if res.schema_errors:
            res.codes.append("B-SCH")
        return res

    # 구성요소별 결정 ------------------------------------------------------

    @staticmethod
    def _finish(comp: dict, determined: Grade, basis_kind: str, basis_ref: dict, part: RenderPart, notes: tuple[str, ...] = ()) -> ResolvedComponent:
        claimed = Grade.parse(comp["claimed_grade"])
        return ResolvedComponent(
            cid=comp["cid"],
            kind=comp["kind"],
            grade=max(claimed, determined),
            determined=determined,
            claimed=claimed,
            basis_kind=basis_kind,
            basis_ref=basis_ref,
            part=part,
            notes=notes,
        )

    def _resolve_slot(self, comp: dict, template: TemplateEntry, seen: set[str], res: Resolution) -> ResolvedComponent | None:
        name = comp["name"]
        spec = next((s for s in template.slots if s.name == name), None)
        if spec is None or name in seen:
            res.schema_errors.append(f"슬롯 오류: {name}")
            return None
        seen.add(name)
        slot_type = self._catalog.slot_type(spec.type_id)
        if slot_type is None or not slot_type.validate(comp["value"]):
            res.schema_errors.append(f"슬롯 값 형식 위반: {name}")
            return None
        part = RenderPart(cid=comp["cid"], kind="slot", content=comp["value"], slot_name=name)
        return self._finish(comp, slot_type.grade, "slot_type", {"type_id": slot_type.type_id, "entry_hash": slot_type.entry_hash}, part)

    def _resolve_document(self, comp: dict, res: Resolution) -> ResolvedComponent | None:
        found = self._registry.get(comp["doc_id"])
        if found is None or found[0].content_sha256 != comp["content_sha256"]:
            res.unresolved_content.append(comp["cid"])
            return None
        entry, content = found
        part = RenderPart(cid=comp["cid"], kind="document", content=content, label=entry.doc_id)
        return self._finish(comp, entry.grade, "registry", {"doc_id": entry.doc_id, "entry_hash": entry.entry_hash}, part)

    def _resolve_rag(self, comp: dict, res: Resolution) -> ResolvedComponent | None:
        found = self._registry.get(comp["doc_id"])
        start, end = comp["start"], comp["end"]
        if found is None or not 0 <= start < end <= len(found[1]):
            res.unresolved_content.append(comp["cid"])
            return None
        entry, content = found
        chunk = content[start:end]
        if hash_text(normalize_content(chunk)) != comp["chunk_sha256"]:
            res.unresolved_content.append(comp["cid"])
            return None
        part = RenderPart(cid=comp["cid"], kind="rag_chunk", content=chunk, label=entry.doc_id)
        ref = {"doc_id": entry.doc_id, "entry_hash": entry.entry_hash, "start": start, "end": end}
        return self._finish(comp, entry.grade, "registry", ref, part)

    def _resolve_history(self, comp: dict, session_id: str, res: Resolution) -> ResolvedComponent | None:
        entry = self._ledger.get(comp["turn_ref"])
        if entry is None or entry.response_sha256 != comp["response_sha256"]:
            res.unresolved_content.append(comp["cid"])
            return None
        notes: tuple[str, ...] = ()
        if entry.session_key != self._sessions.session_key(session_id):
            notes = ("다른 세션의 대화",)
        part = RenderPart(
            cid=comp["cid"],
            kind="history",
            history_user=entry.rendered_user,
            history_assistant=entry.response_text,
        )
        return self._finish(comp, entry.grade, "ledger", {"turn_ref": entry.turn_ref}, part, notes)

    def _resolve_free_text(self, comp: dict, request_id: str, res: Resolution) -> ResolvedComponent:
        text = comp["text"]
        part = RenderPart(cid=comp["cid"], kind="free_text", content=text)
        determined, basis_kind, basis_ref, notes = self._declared_grade(comp, request_id, text)

        matches = self._index.match(text)
        if matches:
            top = max(m.grade for m in matches)
            if top > determined:
                res.upgrades.append({"cid": comp["cid"], "from": str(determined), "to": str(top), "doc_ids": [m.doc_id for m in matches]})
                determined = top
                notes = notes + ("등록 문장 일치로 상향",)
        return self._finish(comp, determined, basis_kind, basis_ref, part, notes)

    def _declared_grade(self, comp: dict, request_id: str, text: str) -> tuple[Grade, str, dict, tuple[str, ...]]:
        decl = comp.get("declaration")
        if decl is None:
            return UNRESOLVED_DEFAULT, "unresolved", {"reason": "선언 없음"}, ("미선언 → S",)
        att = ATTESTATIONS.get(decl["attestation"])
        declared = Grade.parse(decl["declared_grade"])
        payload = declaration_payload(
            request_id=request_id,
            cid=comp["cid"],
            text=text,
            declared_grade=decl["declared_grade"],
            attestation=decl["attestation"],
            declarant_id=decl["declarant_id"],
        )
        if att is None or att.grade != declared or not self._user_keys.verify(decl["declarant_id"], payload, decl["signature"]):
            return UNRESOLVED_DEFAULT, "unresolved", {"reason": "선언 검증 실패"}, ("선언 무효 → S",)
        ref = {"declarant_id": decl["declarant_id"], "attestation": att.code, "payload_sha256": hash_text(payload.decode("utf-8"))}
        return declared, "author", ref, ()
