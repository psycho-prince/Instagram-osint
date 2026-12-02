#!/usr/bin/env python3
import argparse
import asyncio
import os
from typing import Any, Dict

from utils.avatar import track_avatar
from utils.banner import print_banner
from utils.cookies import load_cookies, check_cookie_health
from utils.scoring import score_confidence, grade_risk
from utils.username_history import track_username

from core.instagram import (
    resolve_user_id,
    fetch_profile_info,
    load_instaloader_json,
    infer_timeline_consistency,
    check_private_content_exposure,
)
from enrich.usernames import (
    generate_variants,
    check_username_presence,
    check_username_presence_advanced,
)
from enrich.twitter import twitter_deep_osint
from enrich.leaks import check_leak_signals
from enrich.dorks import generate_dorks
from reports.render import save_reports

VERSION = "1.3.0"


def build_report_base(username: str) -> Dict[str, Any]:
    return {
        "username": username,
        "user_id": "",
        "username_history": [username],
        "username_changed": False,
        "avatar_history": [],
        "avatar_changed": False,
        "full_name": "",
        "biography": "",
        "external_url": "",
        "followers": 0,
        "following": 0,
        "posts": 0,
        "verified": False,
        "business": False,
        "private": False,
        "public_email": "",
        "public_phone": "",
        "profile_pic": "",
        "username_variants": [],
        "platforms": {},
        "advanced_platforms": {},
        "twitter": {},
        "emails": [],
        "leak_signals": {
            "bing_signals": [],
            "pastebin_leaks": [],
        },
        "timeline_consistency": "unknown",
        "vulnerability_checks": {},
        "confidence": 0.0,
        "risk": "",
        "risk_explanation": "",
        "search_dorks": {},
        "match_level": "NONE",
        "match_reasons": [],
    }


async def investigate_username(
    username: str,
    cookies: Dict[str, str] | None = None,
    from_json: str | None = None,
    debug: bool = False,
) -> Dict[str, Any]:
    info: Dict[str, Any] = {}
    if from_json:
        info = load_instaloader_json(from_json, debug=debug)
        username = username or info.get("username", "")

    report = build_report_base(username)
    if debug:
        print(f"[+] Investigating: {username}")

    # 1. Resolve Instagram user ID & profile info
    uid = info.get("user_id") or await resolve_user_id(username, cookies, debug=debug)
    if not uid:
        raise RuntimeError(f"Failed to resolve Instagram user ID for '{username}'")

    report["user_id"] = uid
    if debug:
        print(f"[+] User ID resolved: {uid}")

    if not info:
        info = await fetch_profile_info(uid, cookies, debug=debug)

    report.update({
        "username": info.get("username") or username,
        "full_name": info.get("full_name", ""),
        "biography": info.get("biography", ""),
        "external_url": info.get("external_url", "") or "",
        "followers": info.get("followers", 0),
        "following": info.get("following", 0),
        "posts": info.get("posts", 0),
        "verified": info.get("verified", False),
        "business": info.get("business", False),
        "private": info.get("private", False),
        "public_email": info.get("public_email", ""),
        "public_phone": info.get("public_phone", ""),
        "profile_pic": info.get("profile_pic", ""),
    })

    # 2. Track persistent username & avatar history
    u_hist, u_changed = track_username(uid, report["username"])
    report["username_history"] = u_hist
    report["username_changed"] = u_changed

    a_hist, a_changed = await track_avatar(uid, report["profile_pic"])
    report["avatar_history"] = a_hist
    report["avatar_changed"] = a_changed

    # 3. Private content exposure check (only runs if account is actually private)
    vuln_results = await check_private_content_exposure(
        report["user_id"],
        report["username"],
        is_private=report["private"],
        debug=debug,
    )
    report["vulnerability_checks"]["private_content_exposure"] = vuln_results

    # 4. Cross-platform presence checks
    report["username_variants"] = generate_variants(report["username"])
    if debug:
        print("[+] Checking cross-platform username presence (basic)…")
    report["platforms"] = await check_username_presence(report["username"], debug=debug)

    if debug:
        print("[+] Checking cross-platform username presence (advanced)…")
    report["advanced_platforms"] = await check_username_presence_advanced(
        report["username"], report["full_name"], debug=debug
    )

    # 5. Twitter/X deep OSINT (only if confirmed present)
    if report["platforms"].get("twitter", {}).get("exists"):
        if debug:
            print("[+] Twitter/X deep OSINT…")
        report["twitter"] = await twitter_deep_osint(report["username"], debug=debug)
        report["emails"].extend(report["twitter"].get("emails", []))

    # 6. Leak signals (Bing organic results + strict Pastebin check)
    if debug:
        print("[+] Checking leak signals (Bing & Pastebin)…")
    report["leak_signals"] = await check_leak_signals(report["username"], debug=debug)

    # 7. Timeline, dorks, confidence & risk
    report["timeline_consistency"] = infer_timeline_consistency(report)
    report["search_dorks"] = generate_dorks(report)
    report["confidence"] = score_confidence(report)
    report["risk"], report["risk_explanation"] = grade_risk(report)

    return report


def _resolve_output_path(target: str | None, username: str, ext: str, batch: bool) -> str | None:
    if not target:
        return None
    if batch or target.endswith(os.sep) or os.path.isdir(target):
        os.makedirs(target, exist_ok=True)
        return os.path.join(target, f"result_{username}.{ext}")
    return target


def _print_summary(report: Dict[str, Any]) -> None:
    vuln = report["vulnerability_checks"]["private_content_exposure"]
    if vuln.get("skipped"):
        vuln_summary = "SKIPPED (PUBLIC_PROFILE)"
    elif vuln.get("legacy_json_vulnerable") or vuln.get("graphql_vulnerable"):
        vuln_summary = "VULNERABLE"
    else:
        vuln_summary = "NOT_VULNERABLE"

    print("\n[+] OSINT RESULT SUMMARY")
    for k in [
        "username", "user_id", "full_name", "biography", "external_url",
        "followers", "following", "posts", "verified", "business", "private",
        "username_changed", "avatar_changed",
    ]:
        print(f"{k:<22}: {report.get(k)}")
    print(f"{'vulnerability_status':<22}: {vuln_summary}")

    print("\n[+] ADVANCED PLATFORM CHECK")
    for platform, result in report.get("advanced_platforms", {}).items():
        if result.get("exists"):
            print(f"  - {platform.upper()} FOUND: {result.get('url')} (conf={result.get('confidence', 0.0)})")
        else:
            print(f"  - {platform.upper()} NOT FOUND (Status: {result.get('status', 'N/A')})")

    pastebin_leaks = report["leak_signals"].get("pastebin_leaks", [])
    bing_signals = report["leak_signals"].get("bing_signals", [])
    print(f"\n[+] LEAKS: Bing={len(bing_signals)} | Pastebin={len(pastebin_leaks)}")

    print("\n[+] ANALYSIS")
    for k in ["timeline_consistency", "confidence", "risk", "risk_explanation"]:
        print(f"{k:<22}: {report.get(k)}")


async def main() -> None:
    parser = argparse.ArgumentParser(
        prog=f"yesitsme v{VERSION}",
        description="Instagram OSINT with Instaloader resolution & hardened enrichment",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("-u", "--username", help="Single target Instagram username")
    group.add_argument("-U", "--usernames-file", help="Path to newline-separated usernames file")
    group.add_argument("--from-json", help="Analyze an existing Instaloader profile JSON offline")

    parser.add_argument("--cookie", help="Raw cookie string (optional)")
    parser.add_argument("--cookies-file", help="Path to cookies.json (optional)")
    parser.add_argument("--json", dest="json_out", help="Write JSON report to file or directory")
    parser.add_argument("--md", dest="md_out", help="Write Markdown report to file or directory")
    parser.add_argument("--debug", action="store_true", help="Debug output")
    parser.add_argument("--quiet", action="store_true", help="Suppress banner")
    args = parser.parse_args()

    if not args.quiet:
        print_banner(VERSION)

    cookies = load_cookies(args.cookie, args.cookies_file) if (args.cookie or args.cookies_file) else None
    if cookies:
        if args.debug:
            print("[+] Checking cookie health…")
        ok = await check_cookie_health(cookies, debug=args.debug)
        if not ok:
            print("[!] Warning: cookie health check failed; continuing with anonymous Instaloader mode.")
            cookies = None

    if args.from_json:
        report = await investigate_username("", cookies=cookies, from_json=args.from_json, debug=args.debug)
        _print_summary(report)
        save_reports(
            report,
            report["username"],
            _resolve_output_path(args.json_out, report["username"], "json", batch=False),
            _resolve_output_path(args.md_out, report["username"], "md", batch=False),
        )
        return

    batch = bool(args.usernames_file)
    if batch:
        with open(args.usernames_file, "r", encoding="utf-8") as f:
            targets = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    else:
        targets = [args.username]

    for target in targets:
        try:
            report = await investigate_username(target, cookies=cookies, debug=args.debug)
            _print_summary(report)
            save_reports(
                report,
                report["username"],
                _resolve_output_path(args.json_out, report["username"], "json", batch=batch),
                _resolve_output_path(args.md_out, report["username"], "md", batch=batch),
            )
        except Exception as e:
            print(f"[!] Failed investigating {target}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
