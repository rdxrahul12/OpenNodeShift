# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Anthropic and Google model provider adapters.

Both adapters speak the internal canonical chat shape used by providers.py and
only pass masked messages upstream. Keys stay inside the adapter.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .providers import Provider, ProviderError, _approx_tokens, _flatten


def _open_json(req: urllib.request.Request, timeout: float) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ProviderError("provider_rate_limited") from exc
        raise ProviderError("provider_error") from exc
    except TimeoutError as exc:
        raise ProviderError("provider_timeout") from exc
    except Exception as exc:
        raise ProviderError("provider_unavailable") from exc


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1",
                 timeout: float = 60.0, model_map: dict[str, str] | None = None,
                 max_tokens: int = 1024, version: str = "2023-06-01") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.model_map = model_map or {}
        self.max_tokens = max_tokens
        self.version = version

    def _body(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict[str, Any]:
        upstream_model = self.model_map.get(model, self.model_map.get("auto", model))
        system_parts: list[str] = []
        chat_messages: list[dict[str, Any]] = []
        for m in messages:
            role = str(m.get("role") or "user")
            content = _flatten(m.get("content", ""))
            if role == "system":
                system_parts.append(content)
            elif role == "assistant":
                chat_messages.append({"role": "assistant", "content": content})
            else:
                chat_messages.append({"role": "user", "content": content})
        if not chat_messages:
            chat_messages.append({"role": "user", "content": ""})
        body: dict[str, Any] = {
            "model": upstream_model,
            "messages": chat_messages,
            "max_tokens": int(params.get("max_tokens") or self.max_tokens),
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        if params.get("temperature") is not None:
            body["temperature"] = params["temperature"]
        if params.get("top_p") is not None:
            body["top_p"] = params["top_p"]
        stop = params.get("stop")
        if isinstance(stop, str):
            body["stop_sequences"] = [stop]
        elif isinstance(stop, list):
            body["stop_sequences"] = [str(s) for s in stop]
        return body

    def chat(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict:
        body = self._body(model, messages, **params)
        req = urllib.request.Request(
            self.base_url + "/messages",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": self.version,
            },
            method="POST",
        )
        data = _open_json(req, self.timeout)
        parts = []
        for block in data.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
        content = "".join(parts)
        usage = data.get("usage") or {}
        inp = int(usage.get("input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
        if not inp:
            inp = sum(_approx_tokens(_flatten(m.get("content", ""))) for m in messages)
        if not out:
            out = _approx_tokens(content)
        return {
            "content": content,
            "model_used": data.get("model") or body["model"],
            "usage": {"prompt_tokens": inp, "completion_tokens": out, "total_tokens": inp + out},
        }


class GoogleProvider(Provider):
    name = "google"

    def __init__(self, api_key: str, base_url: str = "https://generativelanguage.googleapis.com/v1beta",
                 timeout: float = 60.0, model_map: dict[str, str] | None = None) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.model_map = model_map or {}

    def chat(self, model: str, messages: list[dict[str, Any]], **params: Any) -> dict:
        upstream_model = self.model_map.get(model, self.model_map.get("auto", model))
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []
        for m in messages:
            role = str(m.get("role") or "user")
            text = _flatten(m.get("content", ""))
            if role == "system":
                system_parts.append(text)
            elif role == "assistant":
                contents.append({"role": "model", "parts": [{"text": text}]})
            else:
                contents.append({"role": "user", "parts": [{"text": text}]})
        generation: dict[str, Any] = {}
        if params.get("temperature") is not None:
            generation["temperature"] = params["temperature"]
        if params.get("top_p") is not None:
            generation["topP"] = params["top_p"]
        if params.get("max_tokens") is not None:
            generation["maxOutputTokens"] = params["max_tokens"]
        stop = params.get("stop")
        if isinstance(stop, str):
            generation["stopSequences"] = [stop]
        elif isinstance(stop, list):
            generation["stopSequences"] = [str(s) for s in stop]
        body: dict[str, Any] = {"contents": contents}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if generation:
            body["generationConfig"] = generation
        url = f"{self.base_url}/models/{upstream_model}:generateContent?key={self.api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        data = _open_json(req, self.timeout)
        parts: list[str] = []
        candidates = data.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            content = candidates[0].get("content") or {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
        text = "".join(parts)
        usage = data.get("usageMetadata") or {}
        inp = int(usage.get("promptTokenCount") or 0)
        out = int(usage.get("candidatesTokenCount") or 0)
        if not inp:
            inp = sum(_approx_tokens(_flatten(m.get("content", ""))) for m in messages)
        if not out:
            out = _approx_tokens(text)
        return {
            "content": text,
            "model_used": upstream_model,
            "usage": {"prompt_tokens": inp, "completion_tokens": out, "total_tokens": inp + out},
        }
