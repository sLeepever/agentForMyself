import os
import httpx
from dotenv import load_dotenv

load_dotenv()


async def _web_search(query: str, max_results: int = 5) -> dict:
    """网络搜索"""
    engine = os.getenv("SEARCH_ENGINE", "tavily").lower()

    if engine == "bing":
        return await _bing_search(query, max_results)
    elif engine == "tavily":
        return await _tavily_search(query, max_results)
    else:
        return await _duckduckgo_search(query, max_results)


async def _duckduckgo_search(query: str, max_results: int) -> dict:
    """DuckDuckGo 搜索"""
    url = "https://api.duckduckgo.com/"

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            url,
            params={"q": query, "format": "json", "no_html": 1},
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()

    results = []
    for item in data.get("RelatedTopics", [])[:max_results]:
        if "Text" in item:
            results.append({
                "title": item.get("Text", "")[:100],
                "url": item.get("FirstURL", ""),
            })

    return {"query": query, "results": results}


async def _tavily_search(query: str, max_results: int) -> dict:
    """Tavily 搜索（AI Agent 专用）"""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("TAVILY_API_KEY 未设置")

    url = "https://api.tavily.com/search"

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url,
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "include_answer": True
            },
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()

    results = []
    for item in data.get("results", []):
        results.append({
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "content": item.get("content", "")
        })

    return {
        "query": query,
        "answer": data.get("answer", ""),
        "results": results
    }


async def _bing_search(query: str, max_results: int) -> dict:
    """Bing 搜索"""
    api_key = os.getenv("BING_SEARCH_API_KEY")
    if not api_key:
        raise ValueError("BING_SEARCH_API_KEY 未设置")

    url = "https://api.bing.microsoft.com/v7.0/search"

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            url,
            params={"q": query, "count": max_results},
            headers={"Ocp-Apim-Subscription-Key": api_key},
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()

    results = []
    for item in data.get("webPages", {}).get("value", []):
        results.append({
            "title": item.get("name", ""),
            "url": item.get("url", ""),
            "snippet": item.get("snippet", "")
        })

    return {"query": query, "results": results}


async def _baidu_search(query: str, max_results: int) -> dict:
    """百度搜索（需要爬虫或 API）"""
    # 百度没有免费公开 API，这里用简单的 HTML 解析
    url = "https://www.baidu.com/s"

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            url,
            params={"wd": query, "rn": max_results},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10
        )
        resp.raise_for_status()
        html = resp.text

    # 简单提取标题和链接（生产环境建议用 BeautifulSoup）
    results = []
    import re
    pattern = r'<h3[^>]*><a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>'
    matches = re.findall(pattern, html)[:max_results]

    return {"query": query, "results": results}


def register(mcp) -> None:
    """注册搜索工具"""
    import json

    @mcp.tool()
    async def web_search(query: str) -> str:
        """搜索互联网信息，返回相关结果。

        Args:
            query: 搜索关键词
        """
        result = await _web_search(query)
        return json.dumps(result, ensure_ascii=False)
