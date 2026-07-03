from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag


class TagService:
    def add_tag(
        self,
        project: Project,
        name: str,
        display_name: str = "",
        color: str = "#FF5C7A",
        shortcut: str = "",
    ) -> Tag:
        tags = self.list_tags(project)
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
        self.save_tags(project, tags + [tag])
        return tag

    def list_tags(self, project: Project) -> list[Tag]:
        path = self.tags_path(project)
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
    ) -> Tag:
        tags = self.list_tags(project)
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

        self.save_tags(project, updated_tags)
        return renamed

    def delete_tag(self, project: Project, tag_id: int) -> None:
        tags = [tag for tag in self.list_tags(project) if tag.id != tag_id]
        self.save_tags(project, tags)

    def save_tags(self, project: Project, tags: list[Tag]) -> None:
        path = self.tags_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"classes": [tag.to_dict() for tag in tags]}
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
            file.write("\n")

    def tags_path(self, project: Project) -> Path:
        return project.root / "configs" / "classes.json"
