"""Small, backend-independent registry for Jarvis function tools.
"""

import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from .schemas import TOOL_SCHEMAS


class ToolError(Exception):
    """Raised when a tool call cannot be validated or executed."""


@dataclass(frozen=True)
class Tool:
    name: str
    schema: dict
    handler: Optional[Callable] = None


class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, Tool] = {}

    def register(self, name: str, handler: Callable, schema: Optional[dict] = None):
        """Register or replace a handler for a declared tool."""
        if not callable(handler):
            raise TypeError(f"Handler for '{name}' must be callable.")

        schema = schema or self._schema_for(name)
        if schema is None:
            raise ValueError(f"No schema declared for tool '{name}'.")

        self._tools[name] = Tool(name=name, schema=schema, handler=handler)

    def unregister(self, name: str):
        self._tools.pop(name, None)

    def schemas(self):
        """Return schemas for tools that are both declared and registered."""
        return [
            tool.schema
            for tool in self._tools.values()
            if tool.handler is not None
        ]

    def declared_schemas(self):
        """Return all model-facing schemas, including not-yet-wired tools."""
        return list(TOOL_SCHEMAS)

    def names(self):
        return tuple(self._tools.keys())

    def is_registered(self, name: str) -> bool:
        return name in self._tools and self._tools[name].handler is not None

    async def execute(self, name: str, arguments: Any) -> dict:
        """Validate and execute one tool call; always return a structured result."""
        tool = self._tools.get(name)
        if tool is None or tool.handler is None:
            return {
                "ok": False,
                "tool": name,
                "error": f"Tool '{name}' is not registered.",
            }

        try:
            parsed_arguments = self._parse_arguments(arguments)
            self._validate_arguments(tool.schema, parsed_arguments)

            handler = tool.handler
            if inspect.iscoroutinefunction(handler):
                result = await handler(**parsed_arguments)
            else:
                # Retrieval handlers are currently synchronous and may block
                # on embedding, reranking, disk I/O or network requests.
                result = await asyncio.to_thread(handler, **parsed_arguments)

            return {
                "ok": True,
                "tool": name,
                "result": result,
            }

        except Exception as exc:
            return {
                "ok": False,
                "tool": name,
                "error": str(exc),
            }

    @staticmethod
    def _parse_arguments(arguments: Any) -> dict:
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ToolError(f"Tool arguments are not valid JSON: {exc}") from exc

        if not isinstance(arguments, dict):
            raise ToolError("Tool arguments must be a JSON object.")

        return arguments

    @staticmethod
    def _schema_for(name: str):
        for schema in TOOL_SCHEMAS:
            if schema.get("function", {}).get("name") == name:
                return schema
        return None

    @staticmethod
    def _validate_arguments(schema: dict, arguments: dict):
        """Validate the deliberately small JSON-schema subset used by our tools."""
        function = schema.get("function", {})
        parameters = function.get("parameters", {})
        properties = parameters.get("properties", {})
        required = parameters.get("required", [])

        missing = [key for key in required if key not in arguments]
        if missing:
            raise ToolError(f"Missing required argument(s): {', '.join(missing)}")

        if parameters.get("additionalProperties") is False:
            unexpected = [key for key in arguments if key not in properties]
            if unexpected:
                raise ToolError(
                    f"Unexpected argument(s): {', '.join(unexpected)}"
                )

        for key, value in arguments.items():
            definition = properties.get(key)
            if definition is None:
                continue

            expected_type = definition.get("type")
            if expected_type == "string" and not isinstance(value, str):
                raise ToolError(f"Argument '{key}' must be a string.")
            if expected_type == "string" and not value.strip():
                raise ToolError(f"Argument '{key}' cannot be empty.")


# Global registry: handlers are attached during application startup/integration.
registry = ToolRegistry()

# Declare known tools now. They remain unavailable for execution until a
# handler is registered in the subsequent implementation steps.
for _schema in TOOL_SCHEMAS:
    _name = _schema["function"]["name"]
    registry._tools[_name] = Tool(name=_name, schema=_schema, handler=None)


def register_tool(name: str, handler: Callable, schema: Optional[dict] = None):
    registry.register(name, handler, schema)


async def execute_tool(name: str, arguments: Any) -> dict:
    return await registry.execute(name, arguments)


def get_tool_schemas(registered_only: bool = False):
    """Return OpenAI tool definitions for the next model request."""
    if registered_only:
        return registry.schemas()
    return registry.declared_schemas()
