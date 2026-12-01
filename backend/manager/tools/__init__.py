"""Jarvis native tool registry and existing retrieval adapters."""
from .registry import (
    ToolError, ToolRegistry, execute_tool, get_tool_schemas,
    register_tool, registry,
)

# Register existing retrieval functions when this package is imported.
# Their heavy retrieval dependencies are imported lazily inside the handlers.
from .diary import search_diary
from .web import web_search

register_tool("search_diary", search_diary)
register_tool("web_search", web_search)

__all__ = [
    "ToolError", "ToolRegistry", "execute_tool", "get_tool_schemas",
    "register_tool", "registry",
]
