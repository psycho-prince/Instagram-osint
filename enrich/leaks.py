# enrich/leaks.py
import re
import httpx
from bs4 import BeautifulSoup

SEARCH_QUERIES = [
    'site:pastebin.com "{u}"',
    'site:ghostbin.com "{u}"',
    'site:github.com "{u}"',
    'site:reddit.com "{u}"',
    '"{u}" "password"',
    '"{u}" "leak"',
]

SENSITIVE_KEYWORDS = ["password", "email", "secret", "token", "api_key", "泄漏"]
PASTEBIN_ID_RE = re.compile(r"^https?://(?:www\.)?pastebin\.com/(?:raw/)?([A-Za-z0-9]{8})(?:$|[/?#])")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


async def _search_bing_results(query: str, debug: bool = False) -> list[dict]:
    """
    Returns organic Bing result items ({url, title, snippet}) from li.b_algo containers.
    """
    results = []
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15) as client:
        try:
            r = await client.get("https://www.bing.com/search", params={"q": query})
            if debug:
                print(f"[DEBUG] Bing search '{query}' HTTP {r.status_code}")
            if r.status_code != 200:
                return results

            soup = BeautifulSoup(r.text, "html.parser")
            for card in soup.select("li.b_algo"):
                link = card.select_one("h2 a[href]")
                if not link:
                    continue
                href = link["href"]
                if not href.startswith("http"):
                    continue
                title = link.get_text(" ", strip=True)
                snippet_el = card.select_one(".b_caption p") or card
                snippet = snippet_el.get_text(" ", strip=True)
                results.append({"url": href, "title": title, "snippet": snippet})
        except Exception as e:
            if debug:
                print(f"[DEBUG] Bing search error for '{query}': {e}")
    return results


async def _analyze_pastebin_content(url: str, username: str, debug: bool = False) -> dict | None:
    """
    Fetches raw paste body and requires the target username to actually appear in the paste text.
    """
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=10) as client:
        try:
            r = await client.get(url)
            if debug:
                print(f"[DEBUG] Fetching paste '{url}' HTTP {r.status_code}")
            if r.status_code != 200:
                return None

            content_type = r.headers.get("content-type", "").lower()
            content = ""
            if "/raw/" in url and "text/plain" in content_type:
                content = r.text
            else:
                soup = BeautifulSoup(r.text, "html.parser")
                body = (
                    soup.find("textarea", class_="textarea")
                    or soup.find("pre", class_="source")
                    or soup.find("div", class_="source")
                )
                if not body:
                    return None
                content = body.get_text("\n")

            lowered = content.lower()
            if username.lower() not in lowered:
                return None

            found_keywords = [kw for kw in SENSITIVE_KEYWORDS if kw in lowered]
            return {
                "url": url,
                "found_username": True,
                "found_keywords": found_keywords,
                "snippet": content[:500],
            }
        except Exception as e:
            if debug:
                print(f"[DEBUG] Error analyzing paste '{url}': {e}")
    return None


async def check_leak_signals(username: str, debug: bool = False) -> dict:
    leaks = {
        "bing_signals": [],
        "pastebin_leaks": [],
    }
    seen_pastes: set[str] = set()
    u_lower = username.lower()

    for template in SEARCH_QUERIES:
        query = template.format(u=username)
        items = await _search_bing_results(query, debug=debug)

        if "site:pastebin.com" in template or "site:ghostbin.com" in template:
            for item in items:
                url = item["url"]
                m = PASTEBIN_ID_RE.match(url)
                if m:
                    raw_url = f"https://pastebin.com/raw/{m.group(1)}"
                elif "ghostbin.com" in url:
                    raw_url = url
                else:
                    continue

                if raw_url in seen_pastes:
                    continue
                seen_pastes.add(raw_url)

                paste_data = await _analyze_pastebin_content(raw_url, username, debug=debug)
                if paste_data:
                    leaks["pastebin_leaks"].append(paste_data)
        else:
            matched_urls = [
                item["url"]
                for item in items
                if u_lower in f"{item['title']} {item['snippet']} {item['url']}".lower()
            ]
            if matched_urls:
                leaks["bing_signals"].append({
                    "query": query,
                    "engine": "bing",
                    "urls": matched_urls[:5],
                })

    if debug:
        print(f"[DEBUG] Total leak signals found (Bing): {len(leaks['bing_signals'])}")
        print(f"[DEBUG] Total Pastebin leaks found: {len(leaks['pastebin_leaks'])}")

    return leaks
