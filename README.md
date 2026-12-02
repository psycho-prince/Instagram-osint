<div align="center">

```text
 ╦╔╗╔╔═╗╔╦╗╔═╗╔═╗╦═╗╔═╗╔╦╗   ╔═╗╔═╗╦╔╗╔╔╦╗
 ║║║║╚═╗ ║ ╠═╣║ ╦╠╦╝╠═╣║║║───║ ║╚═╗║║║║ ║ 
 ╩╝╚╝╚═╝ ╩ ╩ ╩╚═╝╩╚═╩ ╩╩ ╩   ╚═╝╚═╝╩╝╚╝ ╩ 
         [ v1.3.0 :: by @rhyugen ]
```

**Modular Async Instagram & Cross-Platform OSINT Framework**

*Profile resolution · Persistent change tracking · Cross-platform correlation · Automated reporting*

![Release](https://img.shields.io/github/v/release/psycho-prince/Instagram-osint?style=flat-square&color=111111)
![Python](https://img.shields.io/badge/python-3.10%2B-111111?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Termux-111111?style=flat-square)

</div>

---

## Overview

**Instagram-OSINT** (`yesitsme` pipeline) is a read-only, non-intrusive reconnaissance and identity-correlation tool built for security researchers, investigators, and OSINT analysts.

Rather than relying on brittle, heavily rate-limited legacy REST endpoints (`web_profile_info`), **v1.3.0** integrates **Instaloader** for anonymous and cookie-assisted profile resolution, supports **100% offline ingestion** of archived Instaloader dumps, tracks handle and avatar mutations across runs, and eliminates soft-404 false positives across social and paste checks.

---

## What's New in `v1.3.0`

* **Anonymous Instaloader Resolution:** Fetches immutable numeric User IDs and public profile metadata without requiring a logged-in session cookie (optional cookie fallback still supported).
* **Offline Analysis Mode (`--from-json`):** Run the entire enrichment, dork-generation, and reporting pipeline against existing Instaloader profile `.json` files with zero Instagram API calls.
* **Native Batch Processing (`-U`):** Scan multiple targets sequentially from a newline-separated wordlist and export structured per-target reports into a directory.
* **Stable Avatar & Handle Tracking:** Persists `username_history.json` and hashes stable CDN asset keys (`ig_cache_key`/path) in `avatars/index.json` so signed URL rotation (`oh=`/`oe=`) never triggers false alerts.
* **Hardened Enrichment & Leak Detection:** Eliminates Bing HTML echo false positives, validates Pastebin IDs and paste bodies, checks Reddit via `/about.json` and TikTok via hydration payloads, and gates private-content checks strictly to private accounts.
* **Formatted Markdown & JSON Reports:** Exports clean, investigator-ready `.md` summaries alongside full machine-readable `.json` artifacts.

---

## Capabilities

| Module | Function | Notes |
| --- | --- | --- |
| **Profile Resolution** | Immutable numeric User ID (`pk`), bio, counts, flags, public contact fields | Powered by `instaloader>=4.16.1`; works logged-out on public profiles |
| **Offline Ingestion** | Load archived Instaloader `.json` snapshots directly | Zero Instagram network requests (`--from-json`) |
| **Change Tracking** | Persistent username history & CDN-rotation-safe avatar tracking | Stored locally in `username_history.json` and `avatars/index.json` |
| **Private Exposure Check** | Tests legacy JSON and GraphQL media leakage | Automatically skipped on public profiles; verifies real media nodes |
| **Cross-Platform Recon** | GitHub, X/Twitter, Reddit, TikTok, Medium, Dev.to | Soft-404 filtering + bio/title name correlation |
| **Leak Signals** | Bing organic result parsing (`li.b_algo`) + Pastebin/Ghostbin verification | Requires exact username match inside paste content |
| **Dork Generation** | Automated Google & Bing dorks for handle variants, User ID, bio, and avatar tokens | Included in exported JSON report |
| **Risk & Confidence Scoring** | Aggregates cross-platform and metadata correlation into `0.0–1.0` score | Outputs `LOW`, `MEDIUM`, or `HIGH` grade with explanation |

---

## Installation

Requires **Python 3.10+** (tested on Kali Linux, Ubuntu, and Termux/Android).

```bash
git clone https://github.com/psycho-prince/Instagram-osint.git
cd Instagram-osint

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## CLI Reference

| Flag | Required | Description |
| --- | --- | --- |
| `-u`, `--username` | One of `-u` / `-U` / `--from-json` | Single target Instagram username |
| `-U`, `--usernames-file` | One of `-u` / `-U` / `--from-json` | Path to a file containing newline-separated usernames (`#` comments ignored) |
| `--from-json` | One of `-u` / `-U` / `--from-json` | Path to an existing Instaloader profile `.json` file for offline analysis |
| `--cookies-file` | Optional | Path to `cookies.json` (Chrome cookie array or `{"sessionid": "..."}` dict) |
| `--cookie` | Optional | Raw cookie string (e.g., `"sessionid=...; csrftoken=..."`) |
| `--json` | Optional | Output path for JSON report (file path for single target, or directory for batch) |
| `--md` | Optional | Output path for Markdown report (file path for single target, or directory for batch) |
| `--debug` | Optional | Print verbose HTTP status codes and pipeline trace logs |
| `--quiet` | Optional | Suppress ASCII banner output |

---

## Usage Examples

### 1. Single Target (Anonymous Mode — No Cookies Required)

```bash
python main.py \
  -u "target_username" \
  --debug \
  --json reports/target_username.json \
  --md reports/target_username.md
```

### 2. Offline Analysis from an Existing Instaloader JSON

Ideal when you already archived profiles with Instaloader and want zero additional Instagram traffic:

```bash
python main.py \
  --from-json /path/to/target_username_123456789.json \
  --json reports/target_username.json \
  --md reports/target_username.md
```

### 3. Batch Mode (Multiple Targets)

Create `targets.txt`:

```text
# Target list
account_one
account_two
account_three
```

Run batch investigation and save all JSON and Markdown reports into `reports/`:

```bash
python main.py \
  -U targets.txt \
  --json reports/ \
  --md reports/
```

### 4. Optional Cookie-Assisted Fallback

For private profiles your test account follows—or when an IP encounters anonymous throttling—pass a **dedicated sockpuppet** session cookie file:

```json
[
  {
    "name": "sessionid",
    "value": "SOCKPUPPET_SESSION_ID",
    "domain": ".instagram.com"
  },
  {
    "name": "csrftoken",
    "value": "SOCKPUPPET_CSRF_TOKEN",
    "domain": ".instagram.com"
  }
]
```

```bash
chmod 600 cookies.json
python main.py -u "target_username" --cookies-file cookies.json --json reports/out.json --md reports/out.md
```

> **OPSEC Warning:** Never supply personal Instagram cookies, and never commit `cookies.json`, `username_history.json`, `avatars/index.json`, or case reports to a public repository. All of these are excluded by `.gitignore`.

---

## Project Architecture

```text
Instagram-osint/
├── main.py                  # Async CLI entry point, pipeline orchestrator, batch runner
├── core/
│   ├── instagram.py         # Instaloader resolver, offline JSON loader, private exposure checks
│   ├── http.py              # Async HTTP helper
│   └── dumpor.py            # Legacy lookup helper
├── enrich/
│   ├── usernames.py         # Variant generator, soft-404-hardened cross-platform checks
│   ├── twitter.py           # Passive X/Twitter meta-tag & bio parser
│   ├── leaks.py             # Bing organic search & Pastebin/Ghostbin verification
│   ├── dorks.py             # Automated Google & Bing dork generator
│   └── links.py             # External link email extractor
├── reports/
│   └── render.py            # JSON & formatted Markdown report exporter
├── utils/
│   ├── avatar.py            # Stable ig_cache_key / asset-path avatar tracker
│   ├── username_history.py  # Persistent user_id -> handle mutation log
│   ├── cookies.py           # Cookie loader & lightweight health check
│   ├── confidence.py        # Confidence scoring engine (0.0–1.0)
│   ├── risk.py              # Risk grading (LOW / MEDIUM / HIGH)
│   ├── scoring.py           # Scoring public wrapper
│   └── banner.py            # CLI ASCII banner
└── requirements.txt
```

---

## Scoring & Grading

| Risk Grade | Confidence Score | Meaning |
| --- | --- | --- |
| **LOW** | `< 0.45` | Minimal public cross-platform correlation found |
| **MEDIUM** | `0.45 – 0.74` | Partial correlation across platforms or stable profile signals |
| **HIGH** | `>= 0.75` | Strong multi-source identity convergence |

---

## Limitations & Realism

* **No private data bypass:** This tool does not brute-force accounts, bypass authentication, or recover private phone numbers, private emails, DMs, or login IP addresses.
* **WAF / Geo restrictions:** Platforms like Reddit, Medium, or TikTok may return `403` or connection errors depending on regional ISP blocks or WAF rules; these fail closed (`exists=False`) with explicit status codes rather than false positives.
* **Probabilistic inference:** Domain-based email patterns generated from linked sites are investigative leads, not verified account credentials.

---

## Legal & Ethical Disclaimer

This project is intended strictly for **authorized investigations, defensive security research, and educational OSINT workflows**.

You are solely responsible for complying with applicable local laws, data-protection regulations, and platform Terms of Service. Do not use this tool for stalking, harassment, doxxing, or unauthorized surveillance.
