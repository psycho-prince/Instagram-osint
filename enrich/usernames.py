# enrich/usernames.py
import json
import httpx
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

REDDIT_HEADERS = {
    "User-Agent": "python:instagram-osint:v1.3 (OSINT research)",
    "Accept": "application/json",
}

SOFT_404_MARKERS = {
    "github": ["not found", "this is not the web page you are looking for"],
    "medium": ["out of nothing, something", "page not found", "404"],
    "devto": ["this page doesn't exist"],
    "twitter": ["this account doesn’t exist", "this account doesn't exist", "log in to x"],
}


def generate_variants(username: str) -> list[str]:
    base = username.strip("_").replace(".", "")
    variants = {
        username,
        base,
        f"_{base}_",
        f"__{base}__",
        f"{base}_",
        f"_{base}",
        username.replace(".", ""),
        username.replace("_", ""),
    }
    return sorted(v for v in variants if v)


def _safe_title(soup: BeautifulSoup) -> str:
    return soup.title.get_text(" ", strip=True) if soup.title else ""


def _check_tiktok_html(username: str, html: str) -> tuple[bool, str]:
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="__UNIVERSAL_DATA_FOR_REHYDRATION__")
    if not script or not script.string:
        return False, "unverifiable_shell"

    try:
        blob = json.loads(script.string)
        detail = blob.get("__DEFAULT_SCOPE__", {}).get("webapp.user-detail", {})
        status_code = detail.get("statusCode")
        user = (detail.get("userInfo") or {}).get("user") or {}
        if status_code == 0 and user.get("id") and user.get("uniqueId", "").lower() == username.lower():
            return True, "200"
        return False, f"tiktok_code_{status_code}"
    except Exception:
        return False, "parse_error"


async def _check_reddit_json(client: httpx.AsyncClient, username: str) -> tuple[bool, str, dict]:
    url = f"https://www.reddit.com/user/{username}/about.json"
    r = await client.get(url, headers=REDDIT_HEADERS)
    if r.status_code == 404:
        return False, "404", {}
    if r.status_code != 200:
        return False, str(r.status_code), {}

    try:
        data = r.json().get("data") or {}
    except Exception:
        return False, "invalid_json", {}

    if data.get("is_suspended"):
        return True, "suspended", data
    if data.get("name", "").lower() == username.lower() and data.get("id"):
        return True, "200", data
    return False, "not_found", {}


def _is_confirmed_profile(name: str, username: str, response: httpx.Response) -> tuple[bool, str]:
    if response.status_code != 200:
        return False, str(response.status_code)

    final_url = str(response.url).lower()
    if "login" in final_url or "signin" in final_url:
        return False, "login_wall"

    if name == "tiktok":
        return _check_tiktok_html(username, response.text)

    body_lower = response.text.lower()
    for marker in SOFT_404_MARKERS.get(name, []):
        if marker in body_lower:
            return False, "soft_404"

    if name == "twitter":
        soup = BeautifulSoup(response.text, "html.parser")
        og_title = soup.find("meta", attrs={"property": "og:title"})
        og_text = (og_title.get("content", "") if og_title else "") + " " + _safe_title(soup)
        if username.lower() not in og_text.lower():
            return False, "unverifiable_js_shell"

    return True, "200"


async def check_username_presence(username: str, debug: bool = False) -> dict:
    platforms = {
        "github": f"https://github.com/{username}",
        "twitter": f"https://x.com/{username}",
        "tiktok": f"https://www.tiktok.com/@{username}",
        "medium": f"https://medium.com/@{username}",
        "devto": f"https://dev.to/{username}",
    }

    results = {}
    async with httpx.AsyncClient(headers=HEADERS, timeout=10, follow_redirects=True) as c:
        # Reddit via structured JSON API
        try:
            r_exists, r_status, _ = await _check_reddit_json(c, username)
            results["reddit"] = {
                "exists": r_exists,
                "status": r_status,
                "url": f"https://www.reddit.com/user/{username}",
            }
        except Exception as e:
            results["reddit"] = {
                "exists": False,
                "status": "error",
                "error": str(e),
                "url": f"https://www.reddit.com/user/{username}",
            }

        for name, url in platforms.items():
            try:
                r = await c.get(url)
                exists, status = _is_confirmed_profile(name, username, r)
                results[name] = {"exists": exists, "status": status, "url": url}
            except Exception as e:
                results[name] = {"exists": False, "status": "error", "error": str(e), "url": url}

    if debug:
        print("[DEBUG] Username presence checked")
    return results


async def check_username_presence_advanced(username: str, full_name: str, debug: bool = False) -> dict:
    results = {}
    async with httpx.AsyncClient(headers=HEADERS, timeout=10, follow_redirects=True) as c:
        # Reddit via JSON API
        try:
            r_exists, r_status, data = await _check_reddit_json(c, username)
            if r_exists:
                bio = ((data.get("subreddit") or {}).get("public_description") or "").strip()
                conf = 0.3
                matches = ["Exact Reddit API match"]
                if full_name and bio and full_name.lower() in bio.lower():
                    conf += 0.3
                    matches.append("Full name in bio")
                results["reddit"] = {
                    "exists": True,
                    "url": f"https://www.reddit.com/user/{username}",
                    "extracted_bio": bio,
                    "confidence": round(conf, 2),
                    "matches": matches,
                }
            else:
                results["reddit"] = {"exists": False, "status": r_status}
        except Exception as e:
            results["reddit"] = {"exists": False, "status": "error", "error": str(e)}

        for name, url, parser in [
            ("github", f"https://github.com/{username}", _parse_github_profile),
            ("medium", f"https://medium.com/@{username}", _parse_medium_profile),
        ]:
            try:
                r = await c.get(url)
                exists, status = _is_confirmed_profile(name, username, r)
                if exists:
                    results[name] = await parser(r.text, username, full_name)
                else:
                    results[name] = {"exists": False, "status": status}
            except Exception as e:
                results[name] = {"exists": False, "status": "error", "error": str(e)}

    if debug:
        print("[DEBUG] Advanced username presence checked")
    return results


async def _parse_github_profile(html: str, username: str, full_name: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    result = {"exists": True, "url": f"https://github.com/{username}", "confidence": 0.0, "matches": []}

    if username.lower() in _safe_title(soup).lower():
        result["confidence"] += 0.3
        result["matches"].append("Username in title")

    name_el = soup.find("span", {"itemprop": "name"})
    if name_el:
        page_full_name = name_el.get_text(strip=True)
        if page_full_name:
            result["extracted_full_name"] = page_full_name
            if full_name and (full_name.lower() in page_full_name.lower() or page_full_name.lower() in full_name.lower()):
                result["confidence"] += 0.4
                result["matches"].append("Full name match")

    bio_el = soup.find("div", class_="user-profile-bio")
    if bio_el and bio_el.get_text(strip=True):
        result["extracted_bio"] = bio_el.get_text(" ", strip=True)
        result["confidence"] += 0.1

    result["confidence"] = round(result["confidence"], 2)
    return result


async def _parse_medium_profile(html: str, username: str, full_name: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    result = {"exists": True, "url": f"https://medium.com/@{username}", "confidence": 0.0, "matches": []}

    if username.lower() in _safe_title(soup).lower():
        result["confidence"] += 0.3
        result["matches"].append("Username in title")

    h1 = soup.find("h1")
    if h1:
        page_full_name = h1.get_text(strip=True)
        if page_full_name:
            result["extracted_full_name"] = page_full_name
            if full_name and (full_name.lower() in page_full_name.lower() or page_full_name.lower() in full_name.lower()):
                result["confidence"] += 0.4
                result["matches"].append("Full name match")

    result["confidence"] = round(result["confidence"], 2)
    return result
