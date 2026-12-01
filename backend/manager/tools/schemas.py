"""OpenAI-compatible function schemas exposed by Jarvis."""

SEARCH_DIARY_SCHEMA = {
    "type": "function",
    "function": {
        "name": "search_diary",
        "description": (
            "Search the user's personal diary for relevant past events, "
            "people, projects, experiences, decisions and personal information."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A focused, self-contained semantic search query.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}

WEB_SEARCH_SCHEMA = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the web for external information, current facts, "
            "technical documentation and recent developments."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A precise, self-contained web search query.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}

# The order here is the order in which tools are presented to the model.
TOOL_SCHEMAS = (
	WEB_SEARCH_SCHEMA,
    SEARCH_DIARY_SCHEMA,
)
