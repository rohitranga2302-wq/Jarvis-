"""
Web search tool using DuckDuckGo HTML scraping.
"""

import re
import urllib.parse

import requests
from bs4 import BeautifulSoup

from .base import Permission, Tool, ToolParameter, ToolResult, tool


class WebSearchError(Exception):
    """Exception raised when web search fails."""



class WebSearchTool(Tool):
    """Search the web using DuckDuckGo and return formatted results."""

    name = "web_search"
    description = "Search the web using DuckDuckGo. Returns top results with titles, snippets, and URLs."
    permission = Permission.GUEST

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
            }
        )
        # Initialize parameters in __init__ to avoid mutable default
        self.parameters = [
            ToolParameter(
                name="query",
                type=str,
                description="Search query string",
                required=True,
            ),
            ToolParameter(
                name="max_results",
                type=int,
                description="Maximum number of results to return (default: 5)",
                required=False,
                default=5,
            ),
            ToolParameter(
                name="region",
                type=str,
                description="Search region code (e.g., 'us-en', 'uk-en', 'de-de')",
                required=False,
                default="us-en",
            ),
        ]

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            query = kwargs["query"]
            max_results = kwargs.get("max_results", 5)
            region = kwargs.get("region", "us-en")

            results = self._search_duckduckgo(query, max_results, region)
            return ToolResult(success=True, result=results)

        except requests.RequestException as e:
            return ToolResult(success=False, error=f"Web search failed: {e!s}")
        except (ValueError, KeyError) as e:
            return ToolResult(success=False, error=f"Web search failed: {e!s}")

    def _search_duckduckgo(
        self, query: str, max_results: int, region: str
    ) -> list[dict]:
        """Search DuckDuckGo and parse results."""
        encoded_query = urllib.parse.quote_plus(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded_query}&kl={region}"

        response = self.session.get(url, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        results = []

        # Find result containers
        for result_div in soup.find_all("a", class_="result__snippet"):
            if len(results) >= max_results:
                break

            # Get the parent result container
            container = result_div.find_parent("div", class_="result")
            if not container:
                continue

            # Extract title and URL
            title_elem = container.find("a", class_="result__url")
            snippet_elem = container.find("a", class_="result__snippet")

            if title_elem and snippet_elem:
                title = title_elem.get_text(strip=True)
                url = title_elem.get("href", "")
                snippet = snippet_elem.get_text(strip=True)

                # Clean up URL (DuckDuckGo redirects)
                if url.startswith("//duckduckgo.com/l/?"):
                    # Extract actual URL from redirect
                    match = re.search(r"uddg=([^&]+)", url)
                    if match:
                        url = urllib.parse.unquote(match.group(1))

                results.append(
                    {
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                    }
                )

        # Fallback: try alternative selectors
        if not results:
            for result_div in soup.find_all("div", class_="result"):
                if len(results) >= max_results:
                    break

                title_elem = result_div.find("a", class_="result__snippet")
                url_elem = result_div.find("a", class_="result__url")

                if title_elem and url_elem:
                    title = title_elem.get_text(strip=True)
                    url = url_elem.get("href", "")
                    snippet = title_elem.get_text(strip=True)

                    if url.startswith("//duckduckgo.com/l/?"):
                        match = re.search(r"uddg=([^&]+)", url)
                        if match:
                            url = urllib.parse.unquote(match.group(1))

                    results.append(
                        {
                            "title": title,
                            "url": url,
                            "snippet": snippet,
                        }
                    )

        return results


# Function tool variant for simpler registration
@tool(
    name="web_search",
    description="Search the web using DuckDuckGo. Returns top results with titles, snippets, and URLs.",
    permission=Permission.GUEST,
    parameters=[
        ToolParameter(
            name="query", type=str, description="Search query string", required=True
        ),
        ToolParameter(
            name="max_results",
            type=int,
            description="Max results (default: 5)",
            required=False,
            default=5,
        ),
        ToolParameter(
            name="region",
            type=str,
            description="Region code (default: us-en)",
            required=False,
            default="us-en",
        ),
    ],
)
def web_search_func(
    query: str, max_results: int = 5, region: str = "us-en"
) -> list[dict]:
    """Function-based web search for decorator registration."""
    search_tool = WebSearchTool()
    result = search_tool.execute(query=query, max_results=max_results, region=region)
    if result.success:
        return result.result
    raise WebSearchError(result.error)


__all__ = ["WebSearchError", "WebSearchTool", "web_search_func"]
