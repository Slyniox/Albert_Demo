"""Native OpenAI tool-calling loop used only by Jarvis Advanced mode."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
from typing import Any, Callable

import httpx

from .tools import execute_tool, get_tool_schemas, register_tool


# Import adapters lazily at module import time and register them once.
# These adapters reuse Jarvis' existing diary RAG and Brave/web retrieval.
try:
    from .tools.diary import search_diary
    register_tool("search_diary", search_diary)
except ImportError:
    pass

try:
    from .tools.web import web_search
    register_tool("web_search", web_search)
except ImportError:
    pass


MAX_TOOL_ROUNDS = 4
MAX_TOOL_CALLS_PER_ROUND = 3
MAX_CONCURRENT_TOOLS = 2


class AgentLoopError(RuntimeError):
    """Raised when the backend cannot complete an Advanced-mode turn."""


def _tool_call_key(name: str, arguments: Any) -> str:
    try:
        normalized = json.dumps(arguments, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        normalized = repr(arguments)
    return hashlib.sha256(f"{name}:{normalized}".encode()).hexdigest()


def _content_for_tool_result(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)


def _tool_status_details(name: str, arguments: Any) -> tuple[str, str]:
    """Return a UI stage and concise progress detail for a tool call."""
    stage_by_tool = {
        "search_diary": "tool_diary",
        "web_search": "tool_web",
    }
    stage = stage_by_tool.get(name, "tool_execution")

    parsed = arguments
    if isinstance(arguments, str):
        try:
            parsed = json.loads(arguments)
        except (TypeError, ValueError):
            parsed = {}
    query = parsed.get("query") if isinstance(parsed, dict) else None

    if name == "search_diary":
        detail = f'Searching diary for: {query}' if query else "Searching diary entries"
    elif name == "web_search":
        detail = f'Searching the web for: {query}' if query else "Searching the web"
    else:
        detail = f"Running {name or 'tool'}"

    return stage, detail[:180]


async def run_agent_loop(
    body: dict,
    client: httpx.AsyncClient,
    *,
    model_url: str,
    on_event: Callable[[dict], None] | None = None,
    max_tool_rounds: int = MAX_TOOL_ROUNDS,
    max_tool_calls_per_round: int = MAX_TOOL_CALLS_PER_ROUND,
    max_concurrent_tools: int = MAX_CONCURRENT_TOOLS,
) -> dict:
    """Run native OpenAI tool calls until the model returns a normal answer.

    `body` must already contain the planner's retrieval context and model
    settings. It is copied so the caller's request is not mutated.
    """
    request_body = copy.deepcopy(body)
    request_body.pop("pipeline", None)
    request_body["stream"] = False

    schemas = get_tool_schemas(registered_only=True)
    if not schemas:
        raise AgentLoopError(
            "Advanced mode has no registered tools. Check tools/__init__.py "
            "and the diary/web adapter integration."
        )

    request_body["tools"] = schemas
    request_body["tool_choice"] = "auto"
    seen_calls: set[str] = set()
    semaphore = asyncio.Semaphore(max_concurrent_tools)

    async def emit(stage: str, state: str = "started", detail: str | None = None):
        if on_event:
            event = {"type": "status", "stage": stage, "state": state}
            if detail:
                event["detail"] = detail
            result = on_event(event)
            if asyncio.iscoroutine(result):
                await result

    async def execute_one(call: dict, round_index: int, call_index: int) -> dict:
        call_id = call.get("id") or f"call_{round_index}_{call_index}"
        function = call.get("function") or {}
        name = function.get("name") or ""
        arguments = function.get("arguments", "{}")

        key = _tool_call_key(name, arguments)
        status_stage, status_detail = _tool_status_details(name, arguments)
        await emit(status_stage, "started", status_detail)

        if key in seen_calls:
            result = {
                "ok": False,
                "tool": name,
                "error": "Repeated identical tool call blocked to prevent a loop.",
            }
        else:
            seen_calls.add(key)
            async with semaphore:
                result = await execute_tool(name, arguments)

        await emit(
            status_stage,
            "completed" if result.get("ok") else "failed",
            f"{name or 'Tool'} {'completed' if result.get('ok') else 'finished with an error'}",
        )

        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": name,
            "content": _content_for_tool_result(result),
        }

    for round_index in range(max_tool_rounds + 1):
        response = await client.post(
            f"{model_url.rstrip('/')}/v1/chat/completions",
            json=request_body,
        )
        if response.is_error:
            raise AgentLoopError(
                f"Model API returned HTTP {response.status_code}: "
                f"{response.text[:2000]}"
            )
        try:
            payload = response.json()
            choice = payload["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AgentLoopError(
                f"Invalid OpenAI chat-completion response: {response.text[:2000]}"
            ) from exc

        calls = message.get("tool_calls") or []
        if not calls:
            return payload

        # Preserve the model's assistant tool-call message exactly as returned.
        request_body["messages"].append(message)

        if round_index >= max_tool_rounds:
            # One final tool-disabled turn prevents an endless tool-call loop.
            for index, call in enumerate(calls):
                call_id = call.get("id") or f"call_limit_{index}"
                fn = call.get("function") or {}
                request_body["messages"].append({
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": fn.get("name", ""),
                    "content": _content_for_tool_result({
                        "ok": False,
                        "error": "Advanced mode reached its tool-round limit. "
                                 "Answer using the information already gathered.",
                    }),
                })
            request_body["tools"] = []
            request_body.pop("tool_choice", None)
            await emit("agent", "completed", "Tool limit reached; composing final answer.")
            final_response = await client.post(
                f"{model_url.rstrip('/')}/v1/chat/completions",
                json=request_body,
            )
            if final_response.is_error:
                raise AgentLoopError(
                    f"Final model request failed with HTTP {final_response.status_code}: "
                    f"{final_response.text[:2000]}"
                )

            return final_response.json()

        # Keep the number of executed calls bounded. Extra calls receive an
        # explicit tool error so the model can recover without hanging.
        selected = calls[:max_tool_calls_per_round]
        results = await asyncio.gather(*[
            execute_one(call, round_index, index)
            for index, call in enumerate(selected)
        ])
        for result in results:
            request_body["messages"].append(result)

        for index, call in enumerate(calls[max_tool_calls_per_round:], start=max_tool_calls_per_round):
            call_id = call.get("id") or f"call_{round_index}_{index}"
            fn = call.get("function") or {}
            request_body["messages"].append({
                "role": "tool",
                "tool_call_id": call_id,
                "name": fn.get("name", ""),
                "content": _content_for_tool_result({
                    "ok": False,
                    "tool": fn.get("name", ""),
                    "error": f"Maximum {max_tool_calls_per_round} tool calls per round.",
                }),
            })

        await emit(
            "agent",
            "started",
            f"Reviewing tool results (round {round_index + 1}/{max_tool_rounds})…",
        )

    raise AgentLoopError("Agent loop exited unexpectedly.")
