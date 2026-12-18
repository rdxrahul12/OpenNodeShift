# OpenNodeShift — native connector manifests (AGPL-3.0-or-later)
"""Built-in native connectors: GitHub, Slack, Jira, Notion and Nextcloud.

Each manifest is our own definition (clean-room) written for the connector
interface in research/specs/connectors.md §3.8. Requests are built from fixed
path templates, allowlisted query/body fields and the credential injected at
egress. No third-party SDK is used; everything runs on the Python standard
library. Base URLs can be overridden (Jira Data Center, self-hosted Nextcloud,
local mock servers in tests).
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
from typing import Any


def _s(desc: str = "", enum: list[str] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "string"}
    if desc:
        out["description"] = desc
    if enum:
        out["enum"] = enum
    return out


def _i(desc: str = "", minimum: int | None = None, maximum: int | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"type": "integer"}
    if desc:
        out["description"] = desc
    if minimum is not None:
        out["minimum"] = minimum
    if maximum is not None:
        out["maximum"] = maximum
    return out


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(required or []),
            "additionalProperties": False}


def _canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


_GH_REPO = {"owner": _s("Repository owner"), "repo": _s("Repository name")}
_SLACK_CHANNEL = {"channel": _s("Channel id")}
_NOTION_PARENT = {"parent_id": _s("Parent page id"), "parent_type": _s("page_id or database_id", ["page_id", "database_id"])}

NATIVE_PROVIDERS: dict[str, dict[str, Any]] = {
    "github": {
        "title": "GitHub",
        "base_url": "https://api.github.com",
        "auth": "bearer",
        "actions": {
            "repos.get": {"title": "Get repository", "class": "read", "method": "GET",
                          "path": "/repos/{owner}/{repo}",
                          "schema": _obj(_GH_REPO, ["owner", "repo"])},
            "issues.list": {"title": "List repository issues", "class": "read", "method": "GET",
                            "path": "/repos/{owner}/{repo}/issues",
                            "query_params": ["state", "per_page"],
                            "schema": _obj({**_GH_REPO, "state": _s("Issue state", ["open", "closed", "all"]),
                                            "per_page": _i("Items per page", 1, 100)}, ["owner", "repo"])},
            "issues.get": {"title": "Get an issue", "class": "read", "method": "GET",
                           "path": "/repos/{owner}/{repo}/issues/{number}",
                           "schema": _obj({**_GH_REPO, "number": _s("Issue number")}, ["owner", "repo", "number"])},
            "issues.create": {"title": "Create an issue", "class": "write", "method": "POST",
                              "path": "/repos/{owner}/{repo}/issues", "body_style": "json",
                              "body_props": ["title", "body"],
                              "schema": _obj({**_GH_REPO, "title": _s("Issue title"), "body": _s("Issue body")},
                                             ["owner", "repo", "title"])},
            "issues.comment": {"title": "Comment on an issue", "class": "write", "method": "POST",
                               "path": "/repos/{owner}/{repo}/issues/{number}/comments", "body_style": "json",
                               "body_props": ["body"],
                               "schema": _obj({**_GH_REPO, "number": _s("Issue number"), "body": _s("Comment text")},
                                              ["owner", "repo", "number", "body"])},
            "pulls.list": {"title": "List pull requests", "class": "read", "method": "GET",
                           "path": "/repos/{owner}/{repo}/pulls", "query_params": ["state", "per_page"],
                           "schema": _obj({**_GH_REPO, "state": _s("Pull request state", ["open", "closed", "all"]),
                                           "per_page": _i("Items per page", 1, 100)}, ["owner", "repo"])},
            "pulls.create": {"title": "Create a pull request", "class": "write", "method": "POST",
                             "path": "/repos/{owner}/{repo}/pulls", "body_style": "json",
                             "body_props": ["title", "head", "base", "body"],
                             "schema": _obj({**_GH_REPO, "title": _s("Pull request title"),
                                             "head": _s("Source branch"), "base": _s("Target branch"),
                                             "body": _s("Pull request body")},
                                            ["owner", "repo", "title", "head", "base"])},
            "search.code": {"title": "Search code", "class": "read", "method": "GET",
                            "path": "/search/code", "query_params": ["q"],
                            "schema": _obj({"q": _s("Search query")}, ["q"])},
        },
    },
    "slack": {
        "title": "Slack",
        "base_url": "https://slack.com",
        "auth": "bearer",
        "actions": {
            "channels.list": {"title": "List channels", "class": "read", "method": "GET",
                              "path": "/api/conversations.list", "query_params": ["limit"],
                              "schema": _obj({"limit": _i("Maximum channels", 1, 200)})},
            "messages.history": {"title": "Read channel messages", "class": "read", "method": "GET",
                                 "path": "/api/conversations.history", "query_params": ["channel", "limit"],
                                 "schema": _obj({**_SLACK_CHANNEL, "limit": _i("Maximum messages", 1, 100)},
                                                ["channel"])},
            "messages.search": {"title": "Search messages", "class": "read", "method": "GET",
                                "path": "/api/search.messages", "query_params": ["query", "count"],
                                "schema": _obj({"query": _s("Search query"), "count": _i("Maximum results", 1, 100)},
                                               ["query"])},
            "messages.post": {"title": "Post a message", "class": "send", "method": "POST",
                              "path": "/api/chat.postMessage", "body_style": "json",
                              "body_props": ["channel", "text"],
                              "schema": _obj({**_SLACK_CHANNEL, "text": _s("Message text")}, ["channel", "text"])},
            "messages.delete": {"title": "Delete a message", "class": "delete", "method": "POST",
                                "path": "/api/chat.delete", "body_style": "json",
                                "body_props": ["channel", "ts"],
                                "schema": _obj({**_SLACK_CHANNEL, "ts": _s("Message timestamp")}, ["channel", "ts"])},
        },
    },
    "jira": {
        "title": "Jira",
        "base_url": "https://api.atlassian.com",
        "auth": "bearer",
        "actions": {
            "projects.list": {"title": "List Jira projects", "class": "read", "method": "GET",
                              "path": "/rest/api/3/project", "schema": _obj({})},
            "issues.search": {"title": "Search Jira issues", "class": "read", "method": "GET",
                              "path": "/rest/api/3/search", "query_params": ["jql", "maxResults"],
                              "schema": _obj({"jql": _s("JQL query"), "maxResults": _i("Maximum issues", 1, 50)},
                                             ["jql"])},
            "issues.get": {"title": "Get a Jira issue", "class": "read", "method": "GET",
                           "path": "/rest/api/3/issue/{key}",
                           "schema": _obj({"key": _s("Issue key")}, ["key"])},
            "issues.create": {"title": "Create a Jira issue", "class": "write", "method": "POST",
                              "path": "/rest/api/3/issue", "body_style": "jira_issue",
                              "body_props": ["project", "title", "description", "issue_type"],
                              "schema": _obj({"project": _s("Project key"), "title": _s("Issue summary"),
                                              "description": _s("Issue description"),
                                              "issue_type": _s("Issue type name")},
                                             ["project", "title"])},
            "issues.comment": {"title": "Comment on a Jira issue", "class": "write", "method": "POST",
                               "path": "/rest/api/3/issue/{key}/comment", "body_style": "jira_comment",
                               "body_props": ["text"],
                               "schema": _obj({"key": _s("Issue key"), "text": _s("Comment text")}, ["key", "text"])},
            "issues.transition": {"title": "Transition a Jira issue", "class": "write", "method": "POST",
                                  "path": "/rest/api/3/issue/{key}/transitions", "body_style": "jira_transition",
                                  "body_props": ["transition_id"],
                                  "schema": _obj({"key": _s("Issue key"), "transition_id": _s("Transition id")},
                                                 ["key", "transition_id"])},
        },
    },
    "notion": {
        "title": "Notion",
        "base_url": "https://api.notion.com",
        "auth": "bearer",
        "extra_headers": {"Notion-Version": "2022-06-28"},
        "actions": {
            "search": {"title": "Search Notion", "class": "read", "method": "POST",
                       "path": "/v1/search", "body_style": "json", "body_props": ["query"],
                       "schema": _obj({"query": _s("Search text")})},
            "pages.get": {"title": "Get a Notion page", "class": "read", "method": "GET",
                          "path": "/v1/pages/{id}", "schema": _obj({"id": _s("Page id")}, ["id"])},
            "blocks.list": {"title": "List page blocks", "class": "read", "method": "GET",
                            "path": "/v1/blocks/{id}/children", "query_params": ["page_size"],
                            "schema": _obj({"id": _s("Page or block id"), "page_size": _i("Blocks per page", 1, 100)},
                                           ["id"])},
            "pages.create": {"title": "Create a Notion page", "class": "write", "method": "POST",
                             "path": "/v1/pages", "body_style": "notion_page",
                             "body_props": ["parent_id", "parent_type", "title"],
                             "schema": _obj({**_NOTION_PARENT, "title": _s("Page title")}, ["parent_id", "title"])},
            "blocks.append": {"title": "Append a paragraph block", "class": "write", "method": "PATCH",
                              "path": "/v1/blocks/{id}/children", "body_style": "notion_append",
                              "body_props": ["text"],
                              "schema": _obj({"id": _s("Block or page id"), "text": _s("Paragraph text")},
                                             ["id", "text"])},
        },
    },
    "nextcloud": {
        "title": "Nextcloud",
        "base_url": "https://cloud.example",
        "auth": "basic",
        "actions": {
            "files.list": {"title": "List Nextcloud files", "class": "read", "method": "PROPFIND",
                           "path": "/remote.php/dav/files/{user}/", "schema": _obj({})},
            "files.read": {"title": "Read a Nextcloud file", "class": "read", "method": "GET",
                           "path": "/remote.php/dav/files/{user}/{path}",
                           "schema": _obj({"path": _s("File path")}, ["path"])},
            "files.upload": {"title": "Upload a Nextcloud file", "class": "write", "method": "PUT",
                             "path": "/remote.php/dav/files/{user}/{path}", "body_style": "raw_text",
                             "body_props": ["content"],
                             "schema": _obj({"path": _s("File path"), "content": _s("File text")}, ["path", "content"])},
            "files.create_folder": {"title": "Create a Nextcloud folder", "class": "write", "method": "MKCOL",
                                    "path": "/remote.php/dav/files/{user}/{path}",
                                    "schema": _obj({"path": _s("Folder path")}, ["path"])},
            "files.delete": {"title": "Delete a Nextcloud file", "class": "delete", "method": "DELETE",
                             "path": "/remote.php/dav/files/{user}/{path}",
                             "schema": _obj({"path": _s("File path")}, ["path"])},
        },
    },
}


def provider_hosts(provider: str, base_url: str) -> list[str]:
    host = (urllib.parse.urlparse(base_url).hostname or "").lower()
    hosts = [host] if host else []
    if provider == "jira":
        hosts.append("*.atlassian.net")
    return hosts


def native_actions(provider: str, slug: str) -> dict[str, dict[str, Any]]:
    spec = NATIVE_PROVIDERS[provider]
    out: dict[str, dict[str, Any]] = {}
    used: set[str] = set()
    for key, a in spec["actions"].items():
        tool = re.sub(r"[^a-z0-9_.]", "_", (slug + "." + key).lower())[:64]
        base = tool
        n = 2
        while tool in used:
            tool = base[:58] + f"_{n}"
            n += 1
        used.add(tool)
        path_params = [p for p in re.findall(r"\{(\w+)\}", a["path"]) if p != "user"]
        action = {
            "action_key": key,
            "tool_name": tool,
            "title": a["title"],
            "class": a["class"],
            "default_level": "allow" if a["class"] == "read" else "ask",
            "review_state": "confirmed",
            "provider": provider,
            "method": a["method"],
            "path": a["path"],
            "path_params": path_params,
            "query_params": list(a.get("query_params") or []),
            "body_style": a.get("body_style"),
            "body_props": list(a.get("body_props") or []),
            "input_schema": a["schema"],
            "output_schema": {},
        }
        action["schema_hash"] = hashlib.sha256(_canonical({
            "method": action["method"], "path": action["path"], "schema": action["input_schema"],
        }).encode("utf-8")).hexdigest()
        out[key] = action
    return out


def build_native_request(provider: str, act: dict[str, Any], args: dict[str, Any],
                         base_url: str, username: str | None = None) -> tuple[str, str, dict[str, Any], bytes | None, dict[str, str]]:
    spec = NATIVE_PROVIDERS[provider]
    method = act["method"]
    path = act["path"]
    if username is not None:
        path = path.replace("{user}", urllib.parse.quote(username, safe=""))
    for pname in act.get("path_params") or []:
        if pname not in args:
            raise ValueError("missing path field " + pname)
        safe = "/" if (provider == "nextcloud" and pname == "path") else ""
        path = path.replace("{" + pname + "}", urllib.parse.quote(str(args[pname]), safe=safe))
    if "{user}" in path:
        raise ValueError("missing account user")
    query = {p: args[p] for p in act.get("query_params") or [] if p in args and args[p] is not None}
    headers: dict[str, str] = dict(spec.get("extra_headers") or {})
    body: bytes | None = None
    style = act.get("body_style")
    if style == "json":
        payload = {p: args[p] for p in act.get("body_props") or [] if p in args}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif style == "raw_text":
        body = str(args.get("content") or "").encode("utf-8")
        headers["Content-Type"] = "text/plain; charset=utf-8"
    elif style == "jira_issue":
        fields: dict[str, Any] = {
            "project": {"key": args["project"]},
            "summary": args["title"],
            "issuetype": {"name": args.get("issue_type") or "Task"},
        }
        if args.get("description"):
            fields["description"] = args["description"]
        body = json.dumps({"fields": fields}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif style == "jira_comment":
        body = json.dumps({"body": args["text"]}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif style == "jira_transition":
        body = json.dumps({"transition": {"id": str(args["transition_id"])}}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif style == "notion_page":
        ptype = args.get("parent_type") or "page_id"
        body = json.dumps({
            "parent": {ptype: args["parent_id"]},
            "properties": {"title": [{"text": {"content": args["title"]}}]},
        }, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif style == "notion_append":
        body = json.dumps({"children": [{
            "object": "block", "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": args["text"]}}]},
        }]}, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if method == "PROPFIND":
        headers.setdefault("Depth", "1")
    return method, path, query, body, headers
