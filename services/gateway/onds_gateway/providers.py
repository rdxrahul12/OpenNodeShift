# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Provider adapters. The MVP ships an echo provider (tests/dev) and a generic
OpenAI-compatible HTTP provider. The gateway only ever passes masked text here.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ProviderError(RuntimeError):
    """Safe provider failure. Message must not contain provider body text."""


class Provider:
    name = "base"

    def chat(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict:
        raise NotImplementedError

    def stream_chat(self, model: str, messages: list[dict[str, Any]], on_delta, **params: Any) -> dict:
        """Stream text pieces to on_delta, then return the same shape as chat()."""
        out = self.chat(model, messages, **params)
        text = out.get("content") or ""
        step = 24
        for i in range(0, len(text), step):
            on_delta(text[i:i + step])
        return out


def _approx_tokens(text: str) -> int:
    return max(1, (len(text or "") + 3) // 4)


class EchoProvider(Provider):
    """Local fake provider. Echoes the last user message (placeholders intact).

    Used in tests and for the first quickstart so you can see masking at work
    without any external API key.
    """

    name = "echo"

    def __init__(self, recorder: list | None = None) -> None:
        self.recorder = recorder if recorder is not None else []

    def chat(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict:
        self.recorder.append({"model": model, "messages": json.loads(json.dumps(messages)), "params": params})
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                c = m.get("content", "")
                if isinstance(c, list):
                    last_user = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
                else:
                    last_user = str(c)
                break
        content = "Masked echo: " + last_user
        prompt_tokens = sum(_approx_tokens(_flatten(m.get("content", ""))) for m in messages)
        completion_tokens = _approx_tokens(content)
        return {
            "content": content,
            "model_used": model,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }


def _flatten(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


class OpenAICompatProvider(Provider):
    """Proxy masked messages to any OpenAI-compatible chat completions endpoint."""

    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str = "", timeout: float = 60.0,
                 model_map: dict[str, str] | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.model_map = model_map or {}

    def chat(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict:
        upstream_model = self.model_map.get(model, self.model_map.get("auto", model))
        body: dict[str, Any] = {"model": upstream_model, "messages": messages}
        for k in ("temperature", "top_p", "max_tokens", "stop", "response_format"):
            if k in params and params[k] is not None:
                body[k] = params[k]
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderError("provider_rate_limited") from exc
            raise ProviderError("provider_error") from exc
        except TimeoutError as exc:
            raise ProviderError("provider_timeout") from exc
        except Exception as exc:
            raise ProviderError("provider_unavailable") from exc
        try:
            message = data["choices"][0]["message"]
        except Exception as exc:
            raise ProviderError("provider_bad_response") from exc
        usage = data.get("usage") or {}
        return {
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls"),
            "model_used": data.get("model") or upstream_model,
            "usage": {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            },
        }

    def stream_chat(self, model: str, messages: list[dict[str, Any]], on_delta, **params: Any) -> dict:
        upstream_model = self.model_map.get(model, self.model_map.get("auto", model))
        body: dict[str, Any] = {"model": upstream_model, "messages": messages, "stream": True}
        for k in ("temperature", "top_p", "max_tokens", "stop", "response_format"):
            if k in params and params[k] is not None:
                body[k] = params[k]
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        parts: list[str] = []
        usage = None
        model_used = upstream_model
        finish = "stop"
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderError("provider_rate_limited") from exc
            raise ProviderError("provider_error") from exc
        except TimeoutError as exc:
            raise ProviderError("provider_timeout") from exc
        except Exception as exc:
            raise ProviderError("provider_unavailable") from exc
        try:
            with resp:
                for raw in resp:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except Exception:
                        continue
                    if isinstance(obj.get("usage"), dict):
                        usage = obj["usage"]
                    if obj.get("model"):
                        model_used = obj["model"]
                    for ch in obj.get("choices") or []:
                        delta = ch.get("delta") or {}
                        if isinstance(delta.get("content"), str) and delta["content"]:
                            parts.append(delta["content"])
                            on_delta(delta["content"])
                        if ch.get("finish_reason"):
                            finish = ch["finish_reason"]
        except Exception as exc:
            raise ProviderError("provider_unavailable") from exc
        content = "".join(parts)
        if not isinstance(usage, dict):
            prompt_tokens = sum(_approx_tokens(_flatten(m.get("content", ""))) for m in messages)
            completion_tokens = _approx_tokens(content)
            usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            }
        return {
            "content": content,
            "model_used": model_used,
            "finish_reason": finish,
            "usage": {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            },
        }
