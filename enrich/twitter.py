# enrich/twitter.py
import re
from urllib.parse import urlsplit
import httpx
from bs4 import BeautifulSoup

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
URL_REGEX = re.compile(r"https?://[^\s\"'<>]+")
IGNORED_DOMAINS = {
    "x.com", "twitter.com", "t.co", "twimg.com", "abs.twimg.com",
    "pbs.twimg.com", "w3.org", "www.w3.org", "schema.org", "ogp.me",
}


async def twitter_deep_osint(username: str, debug: bool = False) -> dict:
    """
    Passive Twitter/X metadata parser using only profile meta tags (no JS bundle noise).
    """
    base_url = f"https://x.com/{username}"
    result = {
        "exists": False,
        "bio": "",
        "urls": [],
        "pinned_text": "",
        "emails": [],
        "email_patterns": [],
    }
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html",
    }

    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=15) as client:
        try:
            r = await client.get(base_url)
        except Exception as e:
            if debug:
                print(f"[DEBUG] Twitter request failed: {e}")
            return result

    if r.status_code != 200 or "login" in str(r.url).lower():
        if debug:
            print(f"[DEBUG] Twitter HTTP {r.status_code} ({r.url})")
        return result

    soup = BeautifulSoup(r.text, "html.parser")
    og_title = soup.find("meta", attrs={"property": "og:title"})
    og_desc = soup.find("meta", attrs={"property": "og:description"}) or soup.find("meta", attrs={"name": "description"})

    title_text = og_title.get("content", "") if og_title else ""
    bio_text = og_desc.get("content", "").strip() if og_desc else ""
    if username.lower() not in title_text.lower():
        return result

    result["exists"] = True
    result["bio"] = bio_text
    result["emails"] = sorted(set(EMAIL_REGEX.findall(bio_text)))

    urls = []
    domains = set()
    for match in URL_REGEX.findall(bio_text):
        host = urlsplit(match).netloc.lower().split(":")[0]
        if host and not any(host == d or host.endswith("." + d) for d in IGNORED_DOMAINS):
            urls.append(match)
            domains.add(host)

    result["urls"] = sorted(set(urls))
    for d in sorted(domains):
        result["email_patterns"].extend([f"first@{d}", f"first.last@{d}", f"{username}@{d}"])

    if debug:
        print("[DEBUG] Twitter deep OSINT complete")
    return result
