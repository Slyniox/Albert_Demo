"""
Web search tool for Jarvis.

This adapter reuses manager/build_websearch_context.py, including provider
selection, page fetching, chunking, reranking, and source formatting.
"""

from __future__ import annotations


def web_search(query: str) -> str:
    """
    Search the web for one query and return reranked, source-attributed context.

    The model supplies only the query. URL count, fetching concurrency,
    chunking, and reranking budgets remain controlled by the existing pipeline.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    query = query.strip()
    if len(query) > 500:
        raise ValueError("query is too long (maximum 500 characters)")

    # Lazy import avoids initializing the web retrieval stack when the
    # registry is imported but the tool is not used.
    from ..build_websearch_context import build_websearch_context

    result = build_websearch_context(
        [query],
        query,  # Retained for compatibility; currently unused by the builder.
    )

    if not result or not str(result).strip():
        return "No relevant web results were found for this query."

    return str(result).strip()
