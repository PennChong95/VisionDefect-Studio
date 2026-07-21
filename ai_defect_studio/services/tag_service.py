from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.artifact_state_service import ArtifactStateService


class TagService:
    def add_tag(
        self,
        project: Project,
        name: str,
        display_name: str = "",
        color: str = "#FF5C7A",
        shortcut: str = "",
        module_id: str | None = None,
    ) -> Tag:
        tags = self.list_tags(project, module_id=module_id)
        if any(tag.name == name for tag in tags):
            raise ValueError(f"Tag already exists: {name}")

        next_id = max((tag.id for tag in tags), default=-1) + 1
        tag = Tag(
            id=next_id,
            name=name,
            display_name=display_name or name,
            color=color,
            shortcut=shortcut,
        )
        self.save_tags(project, tags + [tag], module_id=module_id)
        return tag

    def list_tags(self, project: Project, module_id: str | None = None) -> list[Tag]:
        path = self.tags_path(project, module_id=module_id)
        if module_id is not None and not path.exists():
            legacy_path = self.tags_path(project)
            if legacy_path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(legacy_path.read_text(encoding="utf-8"), encoding="utf-8")
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return [Tag.from_dict(item) for item in data.get("classes", [])]

    def rename_tag(
        self,
        project: Project,
        tag_id: int,
        name: str,
        display_name: str = "",
        module_id: str | None = None,
    ) -> Tag:
        tags = self.list_tags(project, module_id=module_id)
        if any(tag.id != tag_id and tag.name == name for tag in tags):
            raise ValueError(f"Tag already exists: {name}")

        updated_tags: list[Tag] = []
        renamed: Tag | None = None
        for tag in tags:
            if tag.id == tag_id:
                renamed = Tag(
                    id=tag.id,
                    name=name,
                    display_name=display_name or name,
                    color=tag.color,
                    shortcut=tag.shortcut,
                )
                updated_tags.append(renamed)
            else:
                updated_tags.append(tag)

        if renamed is None:
            raise ValueError(f"Tag not found: {tag_id}")

        self.save_tags(project, updated_tags, module_id=module_id)
        return renamed

    def delete_tag(self, project: Project, tag_id: int, module_id: str | None = None) -> None:
        tags = [tag for tag in self.list_tags(project, module_id=module_id) if tag.id != tag_id]
        self.save_tags(project, tags, module_id=module_id)

    def save_tags(self, project: Project, tags: list[Tag], module_id: str | None = None) -> None:
        path = self.tags_path(project, module_id=module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"classes": [tag.to_dict() for tag in tags]}
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
            file.write("\n")
        if module_id is None:
            ArtifactStateService().mark_all_modules_data_changed(project, "工程标签已变更")
        else:
            ArtifactStateService().mark_data_changed(project, module_id, "模块标签已变更")

    def tags_path(self, project: Project, module_id: str | None = None) -> Path:
        return module_path(project, module_id, "configs", "classes.json")
