"""Brain — local Ollama or OpenJarvis chat/tool calling.

Ollama is the default local provider. OpenJarvis can be selected as a local
OpenAI-compatible inference endpoint; MATE retains its own memory, tools, and
approval checks. A smaller model can be selected for speed.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

import httpx

from mate.config import settings

log = logging.getLogger(__name__)


@dataclass
class Message:
    role: str  # system | user | assistant | tool
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None
    name: str | None = None

    def as_dict(self, *, openai: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            result["tool_calls"] = self.tool_calls
        if openai and self.tool_call_id:
            result["tool_call_id"] = self.tool_call_id
        if openai and self.name:
            result["name"] = self.name
        return result


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    id: str = ""


@dataclass
class BrainResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""
    latency_ms: int = 0


class Brain:
    """Routes requests to the right model. Local-first."""

    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=300.0)
        self._primary = settings.mate_primary_model
        self._fast = settings.mate_fast_model
        self._model_tags: set[str] | None = None
        self._model_tags_checked_at = 0.0

    @staticmethod
    def _openjarvis_url(path: str) -> str:
        base = settings.openjarvis_base_url.rstrip("/")
        return f"{base}/{path.lstrip('/')}"

    @staticmethod
    def _openjarvis_headers() -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if settings.openjarvis_api_key:
            headers["Authorization"] = f"Bearer {settings.openjarvis_api_key}"
        return headers

    async def _available_models(self) -> set[str] | None:
        """Cache local model tags briefly so voice can pick a fast model without failing cold."""
        now = time.monotonic()
        if self._model_tags is not None and now - self._model_tags_checked_at < 60:
            return self._model_tags
        try:
            if settings.mate_brain_backend == "openjarvis":
                response = await self.client.get(self._openjarvis_url("models"), timeout=2.0)
                response.raise_for_status()
                rows = response.json().get("data", [])
                self._model_tags = {row.get("id", "") for row in rows if row.get("id")}
            else:
                response = await self.client.get(f"{settings.ollama_host}/api/tags", timeout=2.0)
                response.raise_for_status()
                self._model_tags = {
                    model.get("name", "") for model in response.json().get("models", [])
                }
            self._model_tags_checked_at = now
            return self._model_tags
        except Exception as exc:  # noqa: BLE001 - chat itself will surface server errors.
            log.debug("Could not list installed local models before routing: %s", exc)
            return None

    async def health(self) -> dict:
        """Check the configured local model backend and available models."""
        if settings.mate_brain_backend == "openjarvis":
            base = settings.openjarvis_base_url.rstrip("/")
            health_url = base[:-3] + "/health" if base.endswith("/v1") else base + "/health"
            try:
                response = await self.client.get(health_url, timeout=5.0)
                response.raise_for_status()
                models = await self._available_models()
                return {
                    "ok": True,
                    "models": sorted(models or []),
                    "host": health_url,
                    "backend": "openjarvis",
                }
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "error": str(exc), "host": health_url, "backend": "openjarvis"}
        try:
            r = await self.client.get(f"{settings.ollama_host}/api/tags")
            r.raise_for_status()
            tags = [m.get("name", "") for m in r.json().get("models", [])]
            return {"ok": True, "models": tags, "host": settings.ollama_host, "backend": "ollama"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e), "host": settings.ollama_host, "backend": "ollama"}

    async def _openjarvis_chat(
        self, messages: list[Message], tools: list[dict] | None, chosen: str, started: float
    ) -> BrainResponse:
        payload: dict[str, Any] = {
            "model": chosen,
            "messages": [message.as_dict(openai=True) for message in messages],
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        response = await self.client.post(
            self._openjarvis_url("chat/completions"),
            json=payload,
            headers=self._openjarvis_headers(),
        )
        response.raise_for_status()
        data = response.json()
        message = data.get("choices", [{}])[0].get("message", {})
        calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            function = raw.get("function", {})
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {"raw": arguments}
            calls.append(
                ToolCall(
                    name=function.get("name", ""),
                    arguments=arguments if isinstance(arguments, dict) else {},
                    id=raw.get("id", ""),
                )
            )
        return BrainResponse(
            content=message.get("content") or "",
            tool_calls=calls,
            model=data.get("model") or chosen,
            latency_ms=int((time.time() - started) * 1000),
        )

    async def _stream_openjarvis(
        self, messages: list[Message], tools: list[dict] | None, chosen: str
    ) -> AsyncGenerator[dict[str, Any], None]:
        started = time.monotonic()
        payload: dict[str, Any] = {
            "model": chosen,
            "messages": [message.as_dict(openai=True) for message in messages],
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        content: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        async with self.client.stream(
            "POST",
            self._openjarvis_url("chat/completions"),
            json=payload,
            headers=self._openjarvis_headers(),
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw_data = line[5:].strip()
                if raw_data == "[DONE]":
                    break
                try:
                    chunk = json.loads(raw_data)
                except json.JSONDecodeError:
                    log.warning("Skipping malformed OpenJarvis stream chunk")
                    continue
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    token = delta.get("content") or ""
                    if token:
                        content.append(token)
                        yield {"type": "token", "token": token}
                    for ordinal, call in enumerate(delta.get("tool_calls") or []):
                        index = int(call.get("index", ordinal))
                        current = calls.setdefault(index, {"id": "", "name": "", "arguments": ""})
                        current["id"] = call.get("id") or current["id"]
                        function = call.get("function", {})
                        current["name"] = function.get("name") or current["name"]
                        current["arguments"] += function.get("arguments") or ""
                if chunk.get("error"):
                    raise RuntimeError(str(chunk["error"]))
        parsed: list[ToolCall] = []
        for current in calls.values():
            try:
                arguments = json.loads(current["arguments"] or "{}")
            except json.JSONDecodeError:
                arguments = {"raw": current["arguments"]}
            parsed.append(ToolCall(current["name"], arguments, current["id"]))
        yield {
            "type": "result",
            "content": "".join(content),
            "tool_calls": parsed,
            "model": chosen,
            "latency_ms": int((time.monotonic() - started) * 1000),
        }

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
        fast: bool = False,
        model: str | None = None,
    ) -> BrainResponse:
        """Single-turn chat with optional tool calling via the selected local provider."""
        import time

        t0 = time.time()
        chosen = model or (self._fast if fast else self._primary)
        if fast and model is None:
            installed = await self._available_models()
            if installed is not None and chosen not in installed and f"{chosen}:latest" not in installed:
                log.warning("Fast model %s is not installed; using %s for this request", chosen, self._primary)
                chosen = self._primary
        if settings.mate_brain_backend == "openjarvis":
            try:
                return await self._openjarvis_chat(messages, tools, chosen, t0)
            except Exception as exc:
                log.warning("OpenJarvis local backend failed: %s", exc)
                if settings.has_cloud_key:
                    return await self._cloud_chat(messages, tools, t0)
                raise RuntimeError(
                    f"OpenJarvis is unreachable at {settings.openjarvis_base_url}. "
                    "Start `jarvis serve` and check its local model. "
                    f"({exc})"
                ) from exc
        payload: dict[str, Any] = {
            "model": chosen,
            "messages": [m.as_dict() for m in messages],
            "stream": False,
            "think": False if fast else settings.mate_think,
            "options": {
                "num_ctx": min(settings.mate_num_ctx, 4096) if fast else settings.mate_num_ctx,
                "temperature": 0.7,
            },
        }
        if tools:
            payload["tools"] = tools

        try:
            r = await self.client.post(f"{settings.ollama_host}/api/chat", json=payload)
            r.raise_for_status()
            data = r.json()
            msg = data.get("message", {})
            content = msg.get("content", "")
            tool_calls = []
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function", {})
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"raw": args}
                tool_calls.append(ToolCall(name=fn.get("name", ""), arguments=args, id=tc.get("id", "")))
            return BrainResponse(content=content, tool_calls=tool_calls, model=chosen, latency_ms=int((time.time() - t0) * 1000))
        except Exception as e:
            log.warning("Local brain failed (%s), trying cloud fallback", e)
            if settings.has_cloud_key:
                return await self._cloud_chat(messages, tools, t0)
            raise RuntimeError(f"Ollama unreachable at {settings.ollama_host}. Is Ollama running? ({e})") from e

    async def stream_chat(
        self,
        messages: list[Message],
        tools: list[dict] | None = None,
        fast: bool = False,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Stream content tokens and finish with a structured result event.

        Tool-call deltas are accumulated and returned only in the final result;
        visible content tokens can be rendered immediately by the client.
        """
        import time

        chosen = self._fast if fast else self._primary
        if settings.mate_brain_backend == "openjarvis":
            if fast:
                installed = await self._available_models()
                if installed is not None and chosen not in installed and f"{chosen}:latest" not in installed:
                    chosen = self._primary
            async for event in self._stream_openjarvis(messages, tools, chosen):
                yield event
            return
        started = time.monotonic()
        payload: dict[str, Any] = {
            "model": chosen,
            "messages": [m.as_dict() for m in messages],
            "stream": True,
            "think": settings.mate_think,
            "options": {"num_ctx": settings.mate_num_ctx, "temperature": 0.7},
        }
        if tools:
            payload["tools"] = tools

        content_parts: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        async with self.client.stream("POST", f"{settings.ollama_host}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    log.warning("Skipping malformed Ollama stream chunk")
                    continue

                message = chunk.get("message", {})
                token = message.get("content", "")
                if token:
                    content_parts.append(token)
                    yield {"type": "token", "token": token}

                for ordinal, call in enumerate(message.get("tool_calls") or []):
                    index = int(call.get("index", ordinal))
                    current = calls.setdefault(index, {"id": "", "name": "", "arguments": {}})
                    current["id"] = call.get("id") or current["id"]
                    function = call.get("function", {})
                    current["name"] = function.get("name") or current["name"]
                    args = function.get("arguments", {})
                    if isinstance(args, dict):
                        current["arguments"].update(args)
                    elif isinstance(args, str):
                        current["arguments"] = str(current["arguments"]) + args

                if chunk.get("error"):
                    raise RuntimeError(str(chunk["error"]))
                if chunk.get("done"):
                    break

        parsed_calls: list[ToolCall] = []
        for current in calls.values():
            args = current["arguments"]
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {"raw": args}
            parsed_calls.append(ToolCall(name=current["name"], arguments=args, id=current["id"]))

        yield {
            "type": "result",
            "content": "".join(content_parts),
            "tool_calls": parsed_calls,
            "model": chosen,
            "latency_ms": int((time.monotonic() - started) * 1000),
        }

    async def _cloud_chat(self, messages: list[Message], tools: list[dict] | None, t0: float) -> BrainResponse:
        import time

        # OpenAI-compatible fallback (works with OpenAI; point base URL via env if needed)
        headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": settings.mate_cloud_model,
            "messages": [m.as_dict(openai=True) for m in messages],
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        r = await self.client.post("https://api.openai.com/v1/chat/completions", json=payload, headers=headers)
        r.raise_for_status()
        data = r.json()
        msg = data["choices"][0]["message"]
        tool_calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc["function"]
            try:
                args = json.loads(fn.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(ToolCall(name=fn["name"], arguments=args, id=tc.get("id", "")))
        return BrainResponse(content=msg.get("content") or "", tool_calls=tool_calls, model=settings.mate_cloud_model, latency_ms=int((time.time() - t0) * 1000))

    async def close(self) -> None:
        await self.client.aclose()
