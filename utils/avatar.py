import hashlib
import json
import os
from urllib.parse import parse_qs, urlsplit

AVATAR_DIR = "avatars"
INDEX_FILE = os.path.join(AVATAR_DIR, "index.json")


def _stable_avatar_hash(url: str) -> str:
    parts = urlsplit(url)
    qs = parse_qs(parts.query)
    stable_key = qs.get("ig_cache_key", [parts.path])[0]
    return hashlib.sha256(stable_key.encode()).hexdigest()[:16]


def load_index() -> dict:
    if not os.path.exists(INDEX_FILE):
        return {}
    with open(INDEX_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_index(index: dict) -> None:
    os.makedirs(AVATAR_DIR, exist_ok=True)
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)


async def track_avatar(user_id: str, profile_pic_url: str) -> tuple[list, bool]:
    """
    Tracks profile picture changes using stable ig_cache_key / asset path hashes.
    """
    index = load_index()
    user_id = str(user_id)
    history = index.get(user_id, [])

    if not profile_pic_url:
        return history, False

    current_hash = _stable_avatar_hash(profile_pic_url)

    if history and history[-1].get("hash") == current_hash:
        return history, False

    history.append({"hash": current_hash, "url": profile_pic_url})
    index[user_id] = history
    save_index(index)
    return history, True
