# OpenNodeShift — projects (AGPL-3.0-or-later)
"""Reusable project setups: name, instructions, default model, knowledge bases
and members. See research/specs/chat-knowledge.md section 3.7.

A project scopes automatic knowledge retrieval to its knowledge bases and adds
its instructions to the system prompt. Membership grants access to the project
and its knowledge bases; document-level allow lists still apply.
"""

from __future__ import annotations

import secrets
import time
from typing import Any, Callable


class ProjectError(Exception):
    def __init__(self, code: str, message: str, http: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http = http


class ProjectStore:
    def __init__(self, workspace_id: str = "default",
                 on_change: Callable[[dict[str, Any]], None] | None = None,
                 initial: dict[str, Any] | None = None) -> None:
        self.workspace_id = workspace_id
        self.on_change = on_change
        self.projects: dict[str, dict[str, Any]] = {}
        if isinstance(initial, dict) and isinstance(initial.get("projects"), dict):
            self.projects = initial["projects"]

    def snapshot(self) -> dict[str, Any]:
        return {"projects": self.projects}

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change(self.snapshot())

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    @staticmethod
    def _str_list(value: Any, field: str) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise ProjectError("invalid_request", f"{field} must be a list of ids.")
        return list(dict.fromkeys(value))

    @staticmethod
    def _instructions(value: Any) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ProjectError("invalid_request", "instructions must be text.")
        if len(value) > 8000:
            raise ProjectError("invalid_request", "instructions must be 8000 characters or fewer.")
        return value

    def create(self, actor: str, name: str, description: str = "", instructions: str = "",
               default_model: str | None = None, kb_ids: Any = None,
               member_ids: Any = None) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip():
            raise ProjectError("invalid_request", "name is required.")
        project = {
            "id": "prj_" + secrets.token_hex(6),
            "object": "project",
            "workspace_id": self.workspace_id,
            "name": name.strip(),
            "description": str(description or "")[:2000],
            "instructions": self._instructions(instructions),
            "default_model": default_model if isinstance(default_model, str) and default_model else None,
            "kb_ids": self._str_list(kb_ids, "kb_ids"),
            "member_ids": self._str_list(member_ids, "member_ids"),
            "created_by": actor,
            "created_at": self._now(),
            "updated_at": self._now(),
        }
        self.projects[project["id"]] = project
        self._changed()
        return project

    def can_access(self, actor: str, project: dict[str, Any], is_admin: bool = False) -> bool:
        if project["workspace_id"] != self.workspace_id:
            return False
        if is_admin or project["created_by"] == actor:
            return True
        return actor in project["member_ids"]

    def get_for(self, actor: str, project_id: str, is_admin: bool = False) -> dict[str, Any]:
        project = self.projects.get(project_id)
        if project is None or project["workspace_id"] != self.workspace_id:
            raise ProjectError("not_found", "The project was not found.", 404)
        if not self.can_access(actor, project, is_admin):
            raise ProjectError("forbidden", "You do not have access to this project.", 403)
        return project

    def list_for(self, actor: str, is_admin: bool = False) -> list[dict[str, Any]]:
        return [p for p in self.projects.values()
                if p["workspace_id"] == self.workspace_id and self.can_access(actor, p, is_admin)]

    def update(self, project_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        project = self.projects.get(project_id)
        if project is None or project["workspace_id"] != self.workspace_id:
            raise ProjectError("not_found", "The project was not found.", 404)
        if "name" in fields:
            if not isinstance(fields["name"], str) or not fields["name"].strip():
                raise ProjectError("invalid_request", "name must be text.")
            project["name"] = fields["name"].strip()
        if "description" in fields:
            project["description"] = str(fields["description"] or "")[:2000]
        if "instructions" in fields:
            project["instructions"] = self._instructions(fields["instructions"])
        if "default_model" in fields:
            model = fields["default_model"]
            project["default_model"] = model if isinstance(model, str) and model else None
        if "kb_ids" in fields:
            project["kb_ids"] = self._str_list(fields["kb_ids"], "kb_ids")
        if "member_ids" in fields:
            project["member_ids"] = self._str_list(fields["member_ids"], "member_ids")
        project["updated_at"] = self._now()
        self._changed()
        return project

    def delete(self, project_id: str) -> bool:
        project = self.projects.get(project_id)
        if project is None or project["workspace_id"] != self.workspace_id:
            raise ProjectError("not_found", "The project was not found.", 404)
        self.projects.pop(project_id, None)
        self._changed()
        return True
