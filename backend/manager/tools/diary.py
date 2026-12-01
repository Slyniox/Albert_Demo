"""
Diary search tool for Jarvis.

This adapter deliberately reuses backend/diary/prompt_builder.py so the agent uses
the same embedding, FAISS retrieval, reranking, and formatting pipeline as
normal retrieval.
"""

from __future__ import annotations

from typing import Any


def search_diary(
    query: str,
    *,
    top_k: int = 30,
    max_full_entries: int = 5,
    max_summaries: int = 3,
) -> str:
    """
    Search the user's diary and return the existing formatted memory context.

    Defaults intentionally match the current normal pipeline configuration.
    The registry exposes only `query` to the model; retrieval limits remain
    controlled by the application.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    query = query.strip()
    if len(query) > 500:
        raise ValueError("query is too long (maximum 500 characters)")

    # Import lazily so importing the tool registry does not initialize the
    # diary retrieval stack unless this tool is actually called.
    from backend.diary.prompt_builder import build_memory_context

    result = build_memory_context(
        [query],
        top_k,
        max_full_entries,
        max_summaries,
    )

    if not result or not str(result).strip():
        return "No relevant diary entries were found for this query."

    return str(result).strip()
