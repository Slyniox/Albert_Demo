import requests
from firecrawl import Firecrawl
import os
from pathlib import Path
import json
import logging


CONFIG_FILE = Path(__file__).resolve().parents[2] / "manager" / "config.json"
with CONFIG_FILE.open("r", encoding="utf-8") as config_file:
    config = json.load(config_file)


logger = logging.getLogger(__name__)


def configured_api_key(environment_name: str, config_name: str) -> str:
    value = os.environ.get(environment_name)
    if value is None:
        value = config["web"].get(config_name, "")
    if not isinstance(value, str):
        return ""

    value = value.strip()
    # Treat the sample values as unset so they don't trigger an
    # authenticated request with a placeholder token.
    if value.upper() in {"BRAVE_KEY", "FIRECRAWL_KEY"}:
        return ""
    return value


FIRECRAWL_API_KEY = configured_api_key("FIRECRAWL_API_KEY", "firecrawl_api_key")
BRAVE_API_KEY = configured_api_key("BRAVE_API_KEY", "brave_api_key")
BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"

firecrawl = Firecrawl(api_key=FIRECRAWL_API_KEY) if FIRECRAWL_API_KEY else None


def search_firecrawl(query: str, max_results: int = 6) -> list[str]:
    """Search with Firecrawl when Brave Search credentials are unavailable."""
    if firecrawl is None:
        logger.error("FIRECRAWL_API_KEY is not configured; web-search fallback is unavailable")
        return []

    result_limit = min(max_results, 6)
    if result_limit <= 0:
        return []

    try:
        result = firecrawl.search(
            f"{query} -site:youtube.com",
            limit=result_limit,
            exclude_domains=["youtube.com"],
        )
        urls = []
        seen = set()
        for item in getattr(result, "web", None) or []:
            url = getattr(item, "url", None)
            if url and url not in seen:
                urls.append(url)
                seen.add(url)
            if len(urls) >= result_limit:
                break
        logger.info("Firecrawl Search: %d URLs returned for '%s'", len(urls), query)
        return urls
    except Exception as e:
        logger.error("Firecrawl Search API error: %s", e)
        return []


brave_session = requests.Session()
brave_session.headers.update({
    "Accept": "application/json",
    "Accept-Encoding": "gzip",
    "X-Subscription-Token": BRAVE_API_KEY or "",
})

def search_brave(query: str, max_results: int = 6) -> list[str]:
    """
    Search the web using Brave Search API.
    Returns URLs for the shared web retrieval pipeline.
    """

    if not BRAVE_API_KEY:
        logger.error("BRAVE_SEARCH_API_KEY is not configured")
        return []

    # Preserve existing source exclusions
    search_query = f"{query} -site:youtube.com"

    params = {
        "q": search_query,
        "count": min(max_results, 6),
        "country": "FR",
        "safesearch": "moderate",
    }

    try:
        response = brave_session.get(
            BRAVE_SEARCH_URL,
            params=params,
            timeout=(3, 8),
        )

        response.raise_for_status()
        data = response.json()

        results = data.get("web", {}).get("results", [])

        urls = []
        seen = set()

        for item in results:
            url = item.get("url")

            if url and url not in seen:
                urls.append(url)
                seen.add(url)

            if len(urls) >= max_results:
                break

        logger.info(
            "Brave Search: %d URLs returned for '%s'",
            len(urls),
            query,
        )

        return urls

    except requests.RequestException as e:
        logger.error("Brave Search API error: %s", e)
        return []

    except (ValueError, TypeError) as e:
        logger.error("Brave Search response parsing error: %s", e)
        return []
