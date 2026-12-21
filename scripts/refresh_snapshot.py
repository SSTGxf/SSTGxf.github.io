#!/usr/bin/env python3
"""Refresh the public-only GitHub snapshot and render crawlable, static HTML."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "github.json"
INDEX = ROOT / "index.html"
OWNER = "SSTGxf"
SITE = "SSTGxf.github.io"
API = "https://api.github.com"


def get(path: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "sstgxf-portfolio-snapshot",
    }
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(API + path, headers=headers), timeout=20) as response:
        return json.load(response)


def refresh() -> dict:
    repos = []
    page = 1
    while True:
        batch = get(f"/users/{OWNER}/repos?" + urlencode({
            "type": "owner", "per_page": 100, "page": page, "sort": "full_name",
        }))
        if not isinstance(batch, list):
            raise ValueError("Unexpected GitHub repository response")
        for repo in batch:
            if repo.get("private") is not False or repo.get("visibility") != "public" or repo.get("owner", {}).get("login", "").lower() != OWNER.lower():
                continue
            repos.append({k: repo.get(k) for k in (
                "name", "description", "html_url", "language", "stargazers_count",
                "forks_count", "updated_at", "pushed_at", "default_branch", "visibility"
            )})
        if len(batch) < 100:
            break
        page += 1
    if not repos or len({r["name"] for r in repos}) != len(repos):
        raise ValueError("Empty or duplicate repository snapshot")
    repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    activity = []
    # Query only public repositories and avoid portfolio auto-refresh commits.
    for repo in repos:
        if repo["name"].lower() == SITE.lower():
            continue
        try:
            commits = get(f"/repos/{OWNER}/{quote(repo['name'], safe='')}/commits?" + urlencode({
                "sha": repo["default_branch"], "per_page": 1,
            }))
        except HTTPError as exc:
            if exc.code == 409:  # Empty repository.
                continue
            raise
        if not commits:
            continue
        commit = commits[0]
        activity.append({
            "repo": repo["name"],
            "sha": commit["sha"][:7],
            "url": commit["html_url"],
            "date": commit["commit"]["committer"]["date"],
            "message": commit["commit"]["message"].splitlines()[0],
        })
    activity.sort(key=lambda c: c["date"], reverse=True)
    return {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "repos": repos,
        "activity": activity[:8],
    }


def esc(value):
    return html.escape(str(value or ""), quote=True)


def valid_url(url):
    if not isinstance(url, str) or not url.startswith(f"https://github.com/{OWNER}/"):
        raise ValueError("Unexpected repository link")
    return esc(url)


def replace_marker(source, name, value):
    start, end = f"<!-- snapshot:{name}:start -->", f"<!-- snapshot:{name}:end -->"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError(f"Missing/duplicate snapshot marker: {name}")
    a, b = source.split(start, 1)
    _, c = b.split(end, 1)
    return a + start + value + end + c


def render(source: str, data: dict) -> str:
    repos = data["repos"]
    if data["schema"] != 1 or not repos or any(r["visibility"] != "public" for r in repos):
        raise ValueError("Refusing to publish invalid or nonpublic snapshot")
    by_name = {r["name"].lower(): r for r in repos}
    date = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
    source = replace_marker(source, "count", str(len(repos)))
    source = replace_marker(source, "catalog-status", f"{len(repos)} public repositories · Updated {date}")
    source = replace_marker(source, "activity-status", f"Public default-branch commits · Updated {date}")
    cards = []
    for repo in repos:
        name, desc, language = repo["name"], repo.get("description") or "Open-source repository", repo.get("language") or "Repository"
        search = " ".join((name, desc, language)).lower()
        cards.append(
            f'<article class="card catalog-card" style="--accent:#6aa8ff" data-search="{esc(search)}">'
            f'<div class="eyebrow">{esc(language)}</div><h3>{esc(name)}</h3><p>{esc(desc)}</p>'
            f'<p class="status">★ {int(repo["stargazers_count"])} · Forks {int(repo["forks_count"])}</p>'
            f'<a class="cardfoot" href="{valid_url(repo["html_url"])}">View repository ↗</a></article>'
        )
    source = replace_marker(source, "catalog", "\n" + "\n".join(cards) + "\n")
    for name in re.findall(r"<!-- snapshot:stats:([^:]+):start -->", source):
        repo = by_name.get(name.lower())
        value = f'★ {int(repo["stargazers_count"])} · Forks {int(repo["forks_count"])}' if repo else "Not in the latest public snapshot"
        source = replace_marker(source, "stats:" + name, value)
    events = []
    for event in data["activity"]:
        if event["repo"].lower() not in by_name:
            raise ValueError("Activity included a nonpublic repository")
        date = datetime.fromisoformat(event["date"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
        events.append(
            f'<div class="event"><a href="{valid_url(event["url"])}">{esc(event["repo"])} · {esc(event["sha"])}</a>'
            f'<span class="commit-message">{esc(event["message"])}</span><time datetime="{esc(event["date"])}">{date}</time></div>'
        )
    source = replace_marker(source, "activity", "\n" + ("\n".join(events) or '<p class="small">No recent public default-branch commits in this snapshot.</p>') + "\n")
    return source


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--render-only", action="store_true", help="Rebuild HTML with the committed fallback, without network access")
    parser.add_argument("--check", action="store_true", help="Verify committed HTML matches its snapshot")
    args = parser.parse_args()
    previous = json.loads(DATA.read_text(encoding="utf-8"))
    source = INDEX.read_text(encoding="utf-8")
    data = previous if args.render_only or args.check else refresh()
    output = render(source, data)
    if args.check:
        if output != source:
            raise SystemExit("HTML snapshot is not up to date")
        print(f"Verified {len(data['repos'])} public repositories and {len(data['activity'])} recent commits.")
        return
    # Validate both outputs before changing files; a failed network refresh never overwrites good data.
    if not args.render_only:
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    INDEX.write_text(output, encoding="utf-8")
    print(f"Rendered {len(data['repos'])} public repositories and {len(data['activity'])} recent commits.")


if __name__ == "__main__":
    main()
