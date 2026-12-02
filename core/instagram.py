# core/instagram.py
import asyncio
import hashlib
import json
import os
from urllib.parse import urlsplit
import httpx

try:
    import instaloader
except ImportError:
    instaloader = None

# In-memory cache so resolve_user_id + fetch_profile_info only query once
_PROFILE_CACHE: dict[str, dict] = {}


def _stable_pic_hash(url: str | None) -> str:
    if not url:
        return ""
    path = urlsplit(url).path
    return hashlib.sha256(path.encode()).hexdigest()[:16]


def _normalize_instaloader_node(node: dict, fallback_username: str = "") -> dict:
    pic = node.get("profile_pic_url_hd") or node.get("profile_pic_url") or ""
    followers = (
        node.get("follower_count")
        if node.get("follower_count") is not None
        else (node.get("edge_followed_by") or {}).get("count", 0)
    )
    following = (
        node.get("following_count")
        if node.get("following_count") is not None
        else (node.get("edge_follow") or {}).get("count", 0)
    )
    posts = (
        (node.get("edge_owner_to_timeline_media") or {}).get("count")
        if isinstance(node.get("edge_owner_to_timeline_media"), dict)
        else node.get("all_media_count")
    )
    if posts is None:
        posts = node.get("media_count", 0) or 0

    return {
        "user_id": str(node.get("id") or node.get("pk") or ""),
        "username": node.get("username") or fallback_username,
        "full_name": node.get("full_name") or "",
        "biography": node.get("biography") or "",
        "external_url": node.get("external_url") or "",
        "followers": int(followers or 0),
        "following": int(following or 0),
        "posts": int(posts or 0),
        "verified": bool(node.get("is_verified", False)),
        "business": bool(node.get("is_business_account") or node.get("is_business", False)),
        "private": bool(node.get("is_private", False)),
        "public_email": node.get("public_email") or node.get("business_email") or "",
        "public_phone": node.get("public_phone_number") or node.get("business_phone_number") or "",
        "profile_pic": pic,
        "profile_pic_hash": _stable_pic_hash(pic),
    }


def load_instaloader_json(json_path: str, debug: bool = False) -> dict:
    if not os.path.exists(json_path):
        raise FileNotFoundError(f"Instaloader JSON not found: {json_path}")

    with open(json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    node = raw.get("node", raw)
    profile = _normalize_instaloader_node(node)
    if profile["username"]:
        _PROFILE_CACHE[profile["username"].lower()] = profile
    if profile["user_id"]:
        _PROFILE_CACHE[profile["user_id"]] = profile
    if debug:
        print(f"[DEBUG] Loaded offline Instaloader JSON for {profile['username']} ({profile['user_id']})")
    return profile


def _fetch_via_instaloader_sync(
    username: str,
    cookies: dict | None = None,
    user_id: str | None = None,
    debug: bool = False,
) -> dict:
    if instaloader is None:
        raise RuntimeError("instaloader is not installed. Run: pip install 'instaloader>=4.16.1'")

    def _run(use_cookies: bool) -> dict:
        loader = instaloader.Instaloader(
            download_pictures=False,
            download_videos=False,
            download_comments=False,
            download_geotags=False,
            save_metadata=False,
            compress_json=False,
            max_connection_attempts=1,
            request_timeout=20,
            quiet=True,
        )
        if use_cookies and cookies:
            for k, v in cookies.items():
                loader.context._session.cookies.set(k, v, domain=".instagram.com")

        if user_id and str(user_id).isdigit():
            prof = instaloader.Profile.from_id(loader.context, int(user_id))
        else:
            prof = instaloader.Profile.from_username(loader.context, username)

        node = getattr(prof, "_node", None) or {}
        if node:
            return _normalize_instaloader_node(node, fallback_username=username)

        pic = getattr(prof, "profile_pic_url", "") or ""
        return {
            "user_id": str(prof.userid),
            "username": prof.username,
            "full_name": prof.full_name or "",
            "biography": prof.biography or "",
            "external_url": prof.external_url or "",
            "followers": int(prof.followers or 0),
            "following": int(prof.followees or 0),
            "posts": int(prof.mediacount or 0),
            "verified": bool(prof.is_verified),
            "business": bool(prof.is_business_account),
            "private": bool(prof.is_private),
            "public_email": "",
            "public_phone": "",
            "profile_pic": pic,
            "profile_pic_hash": _stable_pic_hash(pic),
        }

    # Try logged-out first (avoids burning cookies on 429); fall back to cookies if needed
    try:
        data = _run(use_cookies=False)
        if debug:
            print(f"[DEBUG] Instaloader anonymous fetch OK for {username}")
        return data
    except Exception as anon_err:
        if debug:
            print(f"[DEBUG] Instaloader anonymous fetch failed: {anon_err}")
        if cookies:
            try:
                data = _run(use_cookies=True)
                if debug:
                    print(f"[DEBUG] Instaloader cookie fetch OK for {username}")
                return data
            except Exception as auth_err:
                if debug:
                    print(f"[DEBUG] Instaloader cookie fetch failed: {auth_err}")
        return {}


async def resolve_user_id(
    username: str,
    cookies: dict | None = None,
    debug: bool = False,
) -> str | None:
    key = username.lower()
    if key in _PROFILE_CACHE:
        return _PROFILE_CACHE[key].get("user_id") or None

    data = await asyncio.to_thread(_fetch_via_instaloader_sync, username, cookies, None, debug)
    uid = data.get("user_id")
    if uid:
        _PROFILE_CACHE[key] = data
        _PROFILE_CACHE[uid] = data
        return uid
    return None


async def fetch_profile_info(
    user_id: str,
    cookies: dict | None = None,
    debug: bool = False,
) -> dict:
    if user_id in _PROFILE_CACHE:
        return _PROFILE_CACHE[user_id]

    data = await asyncio.to_thread(_fetch_via_instaloader_sync, "", cookies, user_id, debug)
    if data.get("user_id"):
        _PROFILE_CACHE[user_id] = data
        if data.get("username"):
            _PROFILE_CACHE[data["username"].lower()] = data
    return data


def infer_timeline_consistency(report: dict) -> str:
    platforms = report.get("platforms", {})
    advanced = report.get("advanced_platforms", {})
    confirmed = sum(1 for v in platforms.values() if v.get("exists"))
    high_conf = sum(1 for v in advanced.values() if v.get("exists") and v.get("confidence", 0) >= 0.4)
    if high_conf >= 1 or confirmed >= 2:
        return "consistent"
    if confirmed == 1:
        return "partial"
    return "unknown"


async def check_private_content_exposure(
    user_id: str,
    username: str,
    is_private: bool = False,
    debug: bool = False,
) -> dict:
    """
    Checks for unauthenticated media exposure strictly on private accounts.
    """
    results = {
        "skipped": False,
        "reason": "",
        "legacy_json_vulnerable": False,
        "legacy_json_evidence": "",
        "graphql_vulnerable": False,
        "graphql_evidence": "",
    }

    if not is_private:
        results["skipped"] = True
        results["reason"] = "Account is public; private exposure check not applicable."
        if debug:
            print("[DEBUG] Skipping private content exposure check (profile is public)")
        return results

    # Test 1: Legacy JSON endpoint (must parse as real JSON with media nodes)
    legacy_url = f"https://www.instagram.com/{username}/?__a=1&__d=dis"
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
    try:
        async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=False) as c:
            r = await c.get(legacy_url)
            if debug:
                print(f"[DEBUG] check_private_content_exposure (legacy) HTTP {r.status_code}")
            if r.status_code == 200 and "application/json" in r.headers.get("content-type", ""):
                payload = r.json()
                edges = (
                    payload.get("graphql", {})
                    .get("user", {})
                    .get("edge_owner_to_timeline_media", {})
                    .get("edges", [])
                )
                if edges:
                    results["legacy_json_vulnerable"] = True
                    results["legacy_json_evidence"] = f"Returned {len(edges)} media nodes unauthenticated."
    except Exception as e:
        if debug:
            print(f"[DEBUG] check_private_content_exposure (legacy) error: {e}")

    # Test 2: GraphQL endpoint (must return actual non-empty media edges)
    graphql_url = "https://www.instagram.com/graphql/query/"
    params = {
        "query_hash": "58b6785bea111c67129decbe6a448951",
        "variables": json.dumps({"id": str(user_id), "first": 12}),
    }
    try:
        async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=False) as c:
            r = await c.get(graphql_url, params=params)
            if debug:
                print(f"[DEBUG] check_private_content_exposure (graphql) HTTP {r.status_code}")
            if r.status_code == 200 and "application/json" in r.headers.get("content-type", ""):
                data = r.json()
                edges = (
                    (data.get("data") or {})
                    .get("user", {})
                    or {}
                ).get("edge_owner_to_timeline_media", {}).get("edges", [])
                if edges:
                    results["graphql_vulnerable"] = True
                    results["graphql_evidence"] = f"GraphQL returned {len(edges)} private media edges."
    except Exception as e:
        if debug:
            print(f"[DEBUG] check_private_content_exposure (graphql) error: {e}")

    return results
