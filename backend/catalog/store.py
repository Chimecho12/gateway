"""서명된 템플릿 카탈로그·슬롯 타입 사전 적재와 조회."""
from __future__ import annotations

import json
from pathlib import Path

from backend.common.canonical import hash_obj
from backend.common.grade import Grade
from backend.common.signing import KeyRing, strip_signature, verify_object

from .models import ANY_BRACES, PLACEHOLDER, SlotSpec, SlotType, TemplateEntry

DATA_DIR = Path(__file__).parent / "data"


class CatalogError(Exception):
    """카탈로그 적재 실패. 게이트웨이는 이 경우 기동하지 않는다(실패 시 차단)."""


class CatalogStore:
    def __init__(self, templates: dict[tuple[str, int], TemplateEntry], slot_types: dict[str, SlotType], catalog_hash: str) -> None:
        self._templates = templates
        self._slot_types = slot_types
        self.catalog_hash = catalog_hash

    @classmethod
    def from_signed(cls, templates_doc: list[dict], slot_types_doc: list[dict], ring: KeyRing) -> "CatalogStore":
        slot_types: dict[str, SlotType] = {}
        for raw in slot_types_doc:
            if not verify_object(ring, raw):
                raise CatalogError(f"슬롯 타입 서명 불일치: {raw.get('type_id')}")
            grade = Grade.parse(raw["grade"])
            if grade != Grade.O:
                raise CatalogError("슬롯 타입은 O만 등록할 수 있다")
            slot_types[raw["type_id"]] = SlotType(
                type_id=raw["type_id"],
                kind=raw["kind"],
                values=tuple(raw.get("values", [])),
                pattern=raw.get("pattern"),
                minimum=raw.get("min"),
                maximum=raw.get("max"),
                max_len=int(raw.get("max_len", 64)),
                grade=grade,
                entry_hash=hash_obj(strip_signature(raw)),
            )

        templates: dict[tuple[str, int], TemplateEntry] = {}
        for raw in templates_doc:
            if not verify_object(ring, raw):
                raise CatalogError(f"템플릿 서명 불일치: {raw.get('template_id')}")
            entry = cls._build_template(raw, slot_types)
            templates[(entry.template_id, entry.version)] = entry

        catalog_hash = hash_obj(
            {
                "templates": sorted(t.entry_hash for t in templates.values()),
                "slot_types": sorted(s.entry_hash for s in slot_types.values()),
            }
        )
        return cls(templates, slot_types, catalog_hash)

    @staticmethod
    def _build_template(raw: dict, slot_types: dict[str, SlotType]) -> TemplateEntry:
        grade = Grade.parse(raw["grade"])
        if grade != Grade.O:
            raise CatalogError("템플릿은 O만 등록할 수 있다")
        user = raw["user"]
        system = raw.get("system")
        specs = tuple(SlotSpec(s["name"], s["type_id"], bool(s.get("required", True))) for s in raw.get("slots", []))
        declared = {s.name for s in specs}
        for spec in specs:
            if spec.type_id not in slot_types:
                raise CatalogError(f"정의되지 않은 슬롯 타입: {spec.type_id}")
        # 자리표시자 문법 검사: 허용 문법 밖의 {{...}}는 거부한다.
        for text in filter(None, [user, system]):
            for found in ANY_BRACES.findall(text):
                if not PLACEHOLDER.fullmatch(found):
                    raise CatalogError(f"허용되지 않은 자리표시자: {found}")
        if system and PLACEHOLDER.search(system):
            raise CatalogError("system 문구에는 자리표시자를 둘 수 없다")
        used_slots = {m.group(1)[5:] for m in PLACEHOLDER.finditer(user) if m.group(1).startswith("slot:")}
        if used_slots != declared:
            raise CatalogError(f"선언 슬롯과 사용 슬롯 불일치: {sorted(declared)} / {sorted(used_slots)}")
        for single in ("docs", "free"):
            if user.count("{{" + single + "}}") > 1:
                raise CatalogError(f"{{{{{single}}}}}는 한 번만 쓸 수 있다")
        return TemplateEntry(
            template_id=raw["template_id"],
            version=int(raw["version"]),
            system=system,
            user=user,
            slots=specs,
            grade=grade,
            description=raw.get("description", ""),
            entry_hash=hash_obj(strip_signature(raw)),
        )

    @staticmethod
    def load_sources() -> tuple[list[dict], list[dict]]:
        """서명 전 원본(저장소에 두는 카탈로그 소스)을 읽는다. 서명은 tools 또는 시험 고정값이 붙인다."""
        templates = json.loads((DATA_DIR / "templates.json").read_text(encoding="utf-8"))
        slot_types = json.loads((DATA_DIR / "slot_types.json").read_text(encoding="utf-8"))
        return templates, slot_types

    def template(self, template_id: str, version: int) -> TemplateEntry | None:
        return self._templates.get((template_id, version))

    def slot_type(self, type_id: str) -> SlotType | None:
        return self._slot_types.get(type_id)
