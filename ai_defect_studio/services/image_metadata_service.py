from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from ai_defect_studio.domain.project import Project, utc_now_iso


class ImageMetadataService:
    """Persist global image tags and module-specific processed-view tags."""

    FILE_NAME = "metadata_tags.json"

    def path(self, project: Project) -> Path:
        return project.root / "images" / self.FILE_NAME

    def load(self, project: Project) -> dict[str, object]:
        path = self.path(project)
        if not path.is_file():
            return self._empty_payload()
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self._empty_payload()
        if not isinstance(payload, dict):
            return self._empty_payload()
        image_tags = payload.get("image_tags", {})
        view_tags = payload.get("view_tags", {})
        payload["image_tags"] = image_tags if isinstance(image_tags, dict) else {}
        payload["view_tags"] = view_tags if isinstance(view_tags, dict) else {}
        return payload

    def image_tags(
        self,
        project: Project,
        image_id: str,
        *,
        payload: dict[str, object] | None = None,
    ) -> list[str]:
        data = payload or self.load(project)
        mapping = data.get("image_tags", {})
        if not isinstance(mapping, dict):
            return []
        return self._normalize_tags(mapping.get(image_id, []))

    def view_tags(
        self,
        project: Project,
        module_id: str,
        image_id: str,
        *,
        payload: dict[str, object] | None = None,
    ) -> list[str]:
        data = payload or self.load(project)
        modules = data.get("view_tags", {})
        if not isinstance(modules, dict):
            return []
        mapping = modules.get(module_id, {})
        if not isinstance(mapping, dict):
            return []
        return self._normalize_tags(mapping.get(image_id, []))

    def set_image_tags(
        self,
        project: Project,
        image_ids: Iterable[str],
        tags: Iterable[str],
    ) -> list[str]:
        payload = self.load(project)
        mapping = payload["image_tags"]
        assert isinstance(mapping, dict)
        normalized = self._normalize_tags(tags)
        self._set_for_images(mapping, image_ids, normalized)
        self._save(project, payload)
        return normalized

    def set_view_tags(
        self,
        project: Project,
        module_id: str,
        image_ids: Iterable[str],
        tags: Iterable[str],
    ) -> list[str]:
        if not module_id:
            raise ValueError("设置视图 Tag 前请先选择流程模块。")
        payload = self.load(project)
        modules = payload["view_tags"]
        assert isinstance(modules, dict)
        mapping = modules.setdefault(module_id, {})
        if not isinstance(mapping, dict):
            mapping = {}
            modules[module_id] = mapping
        normalized = self._normalize_tags(tags)
        self._set_for_images(mapping, image_ids, normalized)
        if not mapping:
            modules.pop(module_id, None)
        self._save(project, payload)
        return normalized

    def remove_images(self, project: Project, image_ids: Iterable[str]) -> None:
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        if not selected_ids:
            return
        payload = self.load(project)
        changed = False
        image_tags = payload["image_tags"]
        view_tags = payload["view_tags"]
        assert isinstance(image_tags, dict)
        assert isinstance(view_tags, dict)
        for image_id in selected_ids:
            changed = image_tags.pop(image_id, None) is not None or changed
        for module_id, mapping in list(view_tags.items()):
            if not isinstance(mapping, dict):
                continue
            for image_id in selected_ids:
                changed = mapping.pop(image_id, None) is not None or changed
            if not mapping:
                view_tags.pop(module_id, None)
        if changed:
            self._save(project, payload)

    @staticmethod
    def _set_for_images(
        mapping: dict[str, object],
        image_ids: Iterable[str],
        tags: list[str],
    ) -> None:
        for image_id in {str(value) for value in image_ids if str(value)}:
            if tags:
                mapping[image_id] = list(tags)
            else:
                mapping.pop(image_id, None)

    @staticmethod
    def _normalize_tags(tags: object) -> list[str]:
        if isinstance(tags, str):
            values = [tags]
        elif isinstance(tags, Iterable):
            values = list(tags)
        else:
            values = []
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            tag = str(value).strip()
            key = tag.casefold()
            if not tag or key in seen:
                continue
            seen.add(key)
            normalized.append(tag)
        return normalized

    def _save(self, project: Project, payload: dict[str, object]) -> None:
        path = self.path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload["schema_version"] = 1
        payload["updated_at"] = utc_now_iso()
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def _empty_payload() -> dict[str, object]:
        return {
            "schema_version": 1,
            "image_tags": {},
            "view_tags": {},
        }
