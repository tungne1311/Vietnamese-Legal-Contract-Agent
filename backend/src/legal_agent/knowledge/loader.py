"""Đọc các file YAML trong data/knowledge/ thành model."""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from legal_agent.knowledge.models import (
    Checklist,
    CitedLaws,
    Drafting,
    LegalSources,
    Taxonomy,
    VbplStatuses,
    XStyle,
)

TAXONOMY_FILE = "taxonomy.yaml"
CHECKLIST_FILE = "checklist.yaml"
LEGAL_SOURCES_FILE = "legal_sources.yaml"
CITED_LAWS_FILE = "cited_laws.yaml"  # việc 5.4: văn bản hay viện dẫn ở phần "Căn cứ"
VBPL_STATUS_FILE = "cited_laws_vbpl.json"  # do `legal-agent corpus status` ghi
STYLE_FILE = "style.yaml"  # việc 6.3: quy ước văn phong của X
DRAFTING_FILE = "drafting.yaml"  # việc 6.4: phiếu soạn dự thảo


class KnowledgeFileError(Exception):
    """File tri thức không đọc được hoặc sai cấu trúc."""


@dataclass(frozen=True)
class KnowledgeBase:
    taxonomy: Taxonomy
    checklist: Checklist
    legal_sources: LegalSources
    cited_laws: CitedLaws = field(default_factory=lambda: CitedLaws(documents={}))
    vbpl_status: VbplStatuses = field(
        default_factory=lambda: VbplStatuses(checked=date.min, documents={})
    )
    style: XStyle | None = None  # None: chỉ trong test dựng tay
    drafting: Drafting | None = None


def _load[M: BaseModel](path: Path, model: type[M]) -> M:
    try:
        with path.open(encoding="utf-8") as f:
            raw = yaml.safe_load(f)
        return model.model_validate(raw)
    except (OSError, yaml.YAMLError) as exc:
        raise KnowledgeFileError(f"{path.name}: {exc}") from exc
    except ValidationError as exc:
        raise KnowledgeFileError(f"{path.name}: sai cấu trúc\n{exc}") from exc


def load_legal_sources(knowledge_dir: Path) -> LegalSources:
    return _load(knowledge_dir / LEGAL_SOURCES_FILE, LegalSources)


def load_cited_laws(knowledge_dir: Path) -> CitedLaws:
    return _load(knowledge_dir / CITED_LAWS_FILE, CitedLaws)


def load_vbpl_status(knowledge_dir: Path) -> VbplStatuses:
    """Tình trạng hiệu lực đã lấy từ vbpl.vn; chưa chạy `corpus status` thì rỗng."""
    path = knowledge_dir / VBPL_STATUS_FILE
    if not path.exists():
        return VbplStatuses(checked=date.min, documents={})
    try:
        return VbplStatuses.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise KnowledgeFileError(f"{path.name}: {exc}") from exc
    except ValidationError as exc:
        raise KnowledgeFileError(f"{path.name}: sai cấu trúc\n{exc}") from exc


def save_vbpl_status(knowledge_dir: Path, statuses: VbplStatuses) -> Path:
    path = knowledge_dir / VBPL_STATUS_FILE
    data = statuses.model_dump(mode="json")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def load_knowledge(knowledge_dir: Path) -> KnowledgeBase:
    return KnowledgeBase(
        taxonomy=_load(knowledge_dir / TAXONOMY_FILE, Taxonomy),
        checklist=_load(knowledge_dir / CHECKLIST_FILE, Checklist),
        legal_sources=load_legal_sources(knowledge_dir),
        cited_laws=load_cited_laws(knowledge_dir),
        vbpl_status=load_vbpl_status(knowledge_dir),
        style=_load(knowledge_dir / STYLE_FILE, XStyle),
        drafting=_load(knowledge_dir / DRAFTING_FILE, Drafting),
    )
