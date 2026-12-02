import json
import os


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def save_reports(data: dict, username: str, json_path: str | None = None, md_path: str | None = None) -> None:
    if json_path:
        _ensure_parent(json_path)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"[+] JSON report saved to {json_path}")

    if md_path:
        _ensure_parent(md_path)
        vuln = data.get("vulnerability_checks", {}).get("private_content_exposure", {})
        platforms = data.get("platforms", {})
        leaks = data.get("leak_signals", {})

        lines = [
            f"# OSINT Report: `{username}`",
            "",
            "## Profile Metadata",
            f"- **User ID:** `{data.get('user_id', '')}`",
            f"- **Full Name:** {data.get('full_name') or '(empty)'}",
            f"- **Biography:** {data.get('biography') or '(empty)'}",
            f"- **External URL:** {data.get('external_url') or '(none)'}",
            f"- **Followers / Following / Posts:** {data.get('followers', 0)} / {data.get('following', 0)} / {data.get('posts', 0)}",
            f"- **Private / Verified / Business:** {data.get('private')} / {data.get('verified')} / {data.get('business')}",
            f"- **Username Changed:** {data.get('username_changed')} (`{', '.join(data.get('username_history', []))}`)",
            f"- **Avatar Changed:** {data.get('avatar_changed')} (history entries: {len(data.get('avatar_history', []))})",
            "",
            "## Private Content Exposure Check",
            f"- **Skipped:** {vuln.get('skipped', False)} ({vuln.get('reason', 'N/A')})",
            f"- **Legacy JSON Vulnerable:** {vuln.get('legacy_json_vulnerable', False)}",
            f"- **GraphQL Vulnerable:** {vuln.get('graphql_vulnerable', False)}",
            "",
            "## Cross-Platform Presence",
        ]
        for site, info in platforms.items():
            lines.append(f"- **{site}:** exists={info.get('exists')} (status: `{info.get('status')}`)")

        lines.extend([
            "",
            "## Leak Signals",
            f"- **Bing Signals:** {len(leaks.get('bing_signals', []))}",
            f"- **Pastebin Leaks:** {len(leaks.get('pastebin_leaks', []))}",
            "",
            "## Analysis",
            f"- **Timeline Consistency:** `{data.get('timeline_consistency')}`",
            f"- **Confidence:** `{data.get('confidence')}`",
            f"- **Risk:** `{data.get('risk')}` — {data.get('risk_explanation')}",
        ])

        with open(md_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"[+] Markdown report saved to {md_path}")
