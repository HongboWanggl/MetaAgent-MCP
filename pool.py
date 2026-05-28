"""
SkillPool：Skill 资产存储层。
"""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from meta_agent.config import SKILL_WORKSPACE

STATUS_DRAFT = "draft"
STATUS_TESTING = "testing"
STATUS_ACTIVE = "active"
STATUS_DEPRECATED = "deprecated"


@dataclass
class Skill:
    name: str
    version: int = 1
    status: str = STATUS_DRAFT
    category: str = "general"
    description: str = ""
    description_embedding: list[float] | None = None
    prose: str = ""
    code_tools: list[dict[str, str]] = field(default_factory=list)
    test_cases: list[dict[str, Any]] = field(default_factory=list)
    success_count: int = 0
    fail_count: int = 0
    audit_passed: bool = False
    audit_failures: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "version": self.version, "status": self.status,
            "category": self.category, "description": self.description,
            "prose": self.prose, "code_tools": self.code_tools,
            "test_cases": self.test_cases, "success_count": self.success_count,
            "fail_count": self.fail_count, "audit_passed": self.audit_passed,
            "audit_failures": self.audit_failures,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }

    def to_index_entry(self) -> dict[str, Any]:
        return {
            "name": self.name, "version": self.version, "status": self.status,
            "category": self.category, "description": self.description,
            "description_embedding": self.description_embedding,
            "success_count": self.success_count, "fail_count": self.fail_count,
            "updated_at": self.updated_at,
        }


class SkillPool:

    def __init__(self, workspace_dir: Path | str | None = None) -> None:
        self._root = Path(workspace_dir) if workspace_dir else Path(SKILL_WORKSPACE)
        self._index_path = self._root / "skill_index.json"
        self._sandbox = self._root / "sandbox"
        self._root.mkdir(parents=True, exist_ok=True)
        self._sandbox.mkdir(parents=True, exist_ok=True)

    def _load_index(self) -> dict[str, dict]:
        if not self._index_path.is_file():
            return {}
        try:
            data = json.loads(self._index_path.read_text(encoding="utf-8"))
            return {item["name"]: item for item in data.get("skills", [])}
        except (json.JSONDecodeError, KeyError):
            return {}

    def _save_index(self, index: dict[str, dict]) -> None:
        payload = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "skills": sorted(index.values(), key=lambda s: s.get("name", "")),
        }
        self._index_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def load(self, name: str) -> Skill | None:
        skill_path = self._root / name / "skill.yaml"
        if not skill_path.is_file():
            return None
        with open(skill_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return self._dict_to_skill(data)

    def exists(self, name: str) -> bool:
        return (self._root / name / "skill.yaml").is_file()

    def save(self, skill: Skill) -> None:
        skill.updated_at = datetime.now(timezone.utc).isoformat()
        if not skill.created_at:
            skill.created_at = skill.updated_at

        skill_dir = self._root / skill.name
        skill_yaml = skill_dir / "skill.yaml"

        if skill_yaml.is_file():
            with open(skill_yaml, encoding="utf-8") as f:
                old_data = yaml.safe_load(f) or {}
            old_version = old_data.get("version", skill.version)
            archive_name = f"v{old_version}_{skill.updated_at.replace(':', '')}.yaml"
            shutil.copy2(skill_yaml, skill_dir / archive_name)
            skill.version = old_version + 1

        skill_dir.mkdir(parents=True, exist_ok=True)
        with open(skill_yaml, "w", encoding="utf-8") as f:
            yaml.dump(skill.to_dict(), f, allow_unicode=True, sort_keys=False)

        index = self._load_index()
        index[skill.name] = skill.to_index_entry()
        self._save_index(index)

    def list_by_status(self, status: str | None = None) -> list[Skill]:
        index = self._load_index()
        result: list[Skill] = []
        for entry in index.values():
            if status and entry.get("status") != status:
                continue
            skill = self.load(entry["name"])
            if skill:
                result.append(skill)
        return result

    def promote(self, name: str, status: str = STATUS_ACTIVE) -> bool:
        skill = self.load(name)
        if not skill:
            return False
        skill.status = status
        self.save(skill)
        return True

    def record_result(self, name: str, success: bool) -> None:
        skill = self.load(name)
        if not skill:
            return
        if success:
            skill.success_count += 1
        else:
            skill.fail_count += 1
        self.save(skill)

    def rebuild_embeddings(self) -> None:
        from meta_agent.retriever import embed_text
        index = self._load_index()
        for name, entry in index.items():
            desc = entry.get("description", "")
            if desc and entry.get("description_embedding") is None:
                entry["description_embedding"] = embed_text(desc)
        self._save_index(index)

    def get_sandbox_dir(self, name: str) -> Path:
        d = self._sandbox / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_code_tools(self, skill: Skill) -> list[Path]:
        sandbox = self.get_sandbox_dir(skill.name)
        written: list[Path] = []
        for tool in skill.code_tools:
            filename = tool.get("file", "")
            source = tool.get("source", "")
            if not filename or not source:
                continue
            fpath = sandbox / filename
            fpath.write_text(source, encoding="utf-8")
            written.append(fpath)
        return written

    def _dict_to_skill(self, data: dict) -> Skill:
        return Skill(
            name=data.get("name", ""), version=data.get("version", 1),
            status=data.get("status", STATUS_DRAFT),
            category=data.get("category", "general"),
            description=data.get("description", ""),
            prose=data.get("prose", ""),
            code_tools=data.get("code_tools", []),
            test_cases=data.get("test_cases", []),
            success_count=data.get("success_count", 0),
            fail_count=data.get("fail_count", 0),
            audit_passed=data.get("audit_passed", False),
            audit_failures=data.get("audit_failures", []),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )


_pool_singleton: SkillPool | None = None


def get_skill_pool() -> SkillPool:
    global _pool_singleton
    if _pool_singleton is None:
        _pool_singleton = SkillPool()
    return _pool_singleton
