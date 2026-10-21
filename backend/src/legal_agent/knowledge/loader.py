"""Đọc các file YAML trong data/knowledge/ thành model."""

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from legal_agent.knowledge.models import Checklist, LegalSources, Taxonomy

TAXONOMY_FILE = "taxonomy.yaml"
CHECKLIST_FILE = "checklist.yaml"
LEGAL_SOURCES_FILE = "legal_sources.yaml"


class KnowledgeFileError(Exception):
    """File tri thức không đọc được hoặc sai cấu trúc."""


@dataclass(frozen=True)
class KnowledgeBase:
    taxonomy: Taxonomy
    checklist: Checklist
    legal_sources: LegalSources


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


def load_knowledge(knowledge_dir: Path) -> KnowledgeBase:
    return KnowledgeBase(
        taxonomy=_load(knowledge_dir / TAXONOMY_FILE, Taxonomy),
        checklist=_load(knowledge_dir / CHECKLIST_FILE, Checklist),
        legal_sources=load_legal_sources(knowledge_dir),
    )
