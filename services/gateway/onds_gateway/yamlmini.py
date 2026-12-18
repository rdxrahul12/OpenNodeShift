# OpenNodeShift — minimal YAML subset parser (AGPL-3.0-or-later)
"""Small YAML reader for OpenAPI specs, standard library only.

Supports the subset OpenAPI documents use in practice: block mappings and
lists, inline flow maps/lists, single/double quoted strings, numbers,
booleans, null, comments and block scalars (`|`, `>`). Anchors, aliases,
multiple documents and custom tags are not supported.
"""

from __future__ import annotations

import json
import re
from typing import Any


def _strip_comment(line: str) -> str:
    quote = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in (" ", "\t")):
            return line[:i]
        i += 1
    return line


def _scalar(text: str) -> Any:
    s = text.strip()
    if s == "":
        return None
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            return json.loads(s)
        except Exception:
            return s[1:-1]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+([eE][+-]?\d+)?", s):
        return float(s)
    if s.startswith("{") or s.startswith("["):
        try:
            return json.loads(s)
        except Exception:
            return _flow(s)
    return s


def _flow(text: str) -> Any:
    """Very small flow parser for unquoted YAML keys ({a: 1, b: [x, y]})."""
    s = text.strip()
    if s.startswith("{") and s.endswith("}"):
        out: dict[str, Any] = {}
        inner = s[1:-1].strip()
        if not inner:
            return out
        for part in _split_flow(inner):
            if ":" in part:
                k, _, v = part.partition(":")
                out[str(_scalar(k.strip()))] = _scalar(v.strip())
        return out
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_scalar(p.strip()) for p in _split_flow(inner)]
    return s


def _split_flow(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote = None
    cur = ""
    for ch in text:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            cur += ch
        elif ch in "{[":
            depth += 1
            cur += ch
        elif ch in "}]":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _split_key(text: str) -> tuple[str, str] | None:
    """Split 'key: value' at the first colon outside quotes and flow brackets."""
    quote = None
    depth = 0
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        elif ch == ":" and depth == 0:
            if i + 1 == len(text) or text[i + 1] in (" ", "\t"):
                return text[:i], text[i + 1:]
    return None


def _parse_map(lines, i: int, indent: int) -> tuple[dict[str, Any], int]:
    out: dict[str, Any] = {}
    while i < len(lines):
        ind, content = lines[i]
        if ind < indent:
            break
        if ind > indent:
            i += 1
            continue
        if content.startswith("- ") or content == "-":
            break
        kv = _split_key(content)
        if kv is None:
            raise ValueError("unsupported YAML line: " + content[:40])
        key = str(_scalar(kv[0].strip()))
        rest = kv[1].strip()
        if rest in ("|", ">", "|-", ">-", "|+", ">+"):
            style = rest[0]
            chomp = rest[-1] if rest[-1] in ("-", "+") else ""
            block: list[str] = []
            base = None
            i += 1
            while i < len(lines) and lines[i][0] > indent:
                raw_ind, raw = lines[i]
                if base is None:
                    base = raw_ind
                block.append(" " * max(0, raw_ind - base) + raw)
                i += 1
            joiner = " " if style == ">" else "\n"
            text = joiner.join(block)
            if chomp != "-":
                text += "\n"
            out[key] = text
            continue
        if rest == "":
            if i + 1 < len(lines) and lines[i + 1][0] > indent:
                val, i = _parse_block(lines, i + 1, lines[i + 1][0])
                out[key] = val
            elif i + 1 < len(lines) and lines[i + 1][0] == indent and lines[i + 1][1].startswith("-"):
                val, i = _parse_list(lines, i + 1, indent)
                out[key] = val
            else:
                out[key] = None
                i += 1
        else:
            out[key] = _scalar(rest)
            i += 1
    return out, i


def _parse_list(lines, i: int, indent: int) -> tuple[list[Any], int]:
    out: list[Any] = []
    while i < len(lines):
        ind, content = lines[i]
        if ind != indent or not (content.startswith("- ") or content == "-"):
            break
        item = content[1:].strip()
        if item == "":
            if i + 1 < len(lines) and lines[i + 1][0] > indent:
                val, i = _parse_block(lines, i + 1, lines[i + 1][0])
                out.append(val)
            else:
                out.append(None)
                i += 1
            continue
        kv = _split_key(item)
        if kv is not None:
            key = str(_scalar(kv[0].strip()))
            rest = kv[1].strip()
            entry: dict[str, Any] = {}
            i += 1
            if rest in ("|", ">", "|-", ">-"):
                style = rest[0]
                block = []
                base = None
                while i < len(lines) and lines[i][0] > indent:
                    raw_ind, raw = lines[i]
                    if base is None:
                        base = raw_ind
                    block.append(" " * max(0, raw_ind - base) + raw)
                    i += 1
                entry[key] = ((" " if style == ">" else "\n").join(block)) + ("\n" if not rest.endswith("-") else "")
            elif rest == "":
                if i < len(lines) and lines[i][0] > indent + 1:
                    val, i = _parse_block(lines, i, lines[i][0])
                    entry[key] = val
                elif i < len(lines) and lines[i][0] > indent and lines[i][1].startswith("-"):
                    val, i = _parse_list(lines, i, lines[i][0])
                    entry[key] = val
                else:
                    entry[key] = None
            else:
                entry[key] = _scalar(rest)
            # Remaining keys of this list entry (indent > list indent).
            if i < len(lines) and lines[i][0] > indent and not lines[i][1].startswith("- "):
                sub, i = _parse_map(lines, i, lines[i][0])
                entry.update(sub)
            out.append(entry)
        else:
            out.append(_scalar(item))
            i += 1
    return out, i


def _parse_block(lines, i: int, indent: int) -> tuple[Any, int]:
    if i >= len(lines):
        return None, i
    if lines[i][1].startswith("- ") or lines[i][1] == "-":
        return _parse_list(lines, i, indent)
    return _parse_map(lines, i, indent)


def parse_yaml(text: str) -> Any:
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        no_comment = _strip_comment(raw).rstrip()
        if not no_comment.strip():
            continue
        if no_comment.strip() in ("---", "..."):
            continue
        if "\t" in no_comment[: len(no_comment) - len(no_comment.lstrip())]:
            no_comment = no_comment.replace("\t", "  ")
        indent = len(no_comment) - len(no_comment.lstrip(" "))
        lines.append((indent, no_comment.strip()))
    if not lines:
        return {}
    value, _ = _parse_block(lines, 0, lines[0][0])
    return value
