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
PROFILES = ROOT / "data" / "projects.json"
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
    # Latest public workflow and release summaries are independent of curated hardware evidence.
    for repo in repos:
        base = f"/repos/{OWNER}/{quote(repo['name'], safe='')}"
        repo["recent_runs"] = []
        repo["latest_release"] = None
        try:
            runs = get(base + "/actions/runs?per_page=3")
            if not isinstance(runs, dict) or not isinstance(runs.get("workflow_runs"), list):
                raise ValueError("Unexpected workflow response")
            for run in runs["workflow_runs"]:
                repo["recent_runs"].append({
                    "name": run.get("name") or "Workflow",
                    "branch": run.get("head_branch") or "",
                    "url": run["html_url"],
                    "conclusion": run.get("conclusion") or run.get("status") or "unknown",
                    "date": run["created_at"],
                    "sha": run.get("head_sha"),
                })
        except HTTPError as exc:
            if exc.code not in (404, 409):
                raise
        try:
            releases = get(base + "/releases?per_page=10")
            if not isinstance(releases, list):
                raise ValueError("Unexpected releases response")
            release = next((x for x in releases if not x.get("draft")), None)
            if release:
                repo["latest_release"] = {
                    "name": release.get("name") or release["tag_name"],
                    "tag": release["tag_name"], "url": release["html_url"],
                    "date": release.get("published_at"),
                    "prerelease": bool(release.get("prerelease")),
                }
        except HTTPError as exc:
            if exc.code not in (404, 409):
                raise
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


def profile_data():
    catalog = json.loads(PROFILES.read_text(encoding="utf-8"))
    if catalog.get("schema") != 1 or not isinstance(catalog.get("projects"), dict):
        raise ValueError("Invalid technical profile catalog")
    return catalog["projects"]


def evidence_class(stage):
    stage = stage.lower()
    if stage == "planned":
        return "planned"
    if stage.startswith(("upstream", "documentation", "ci / upstream")):
        return "external"
    if "physical" in stage or "boot" in stage:
        return "physical"
    return "software"


def source_url(url):
    # Curated source references are public GitHub links or the public portfolio itself.
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc not in ("github.com", "sstgxf.github.io"):
        raise ValueError("Invalid public evidence link")
    return esc(url)


FLAGSHIPS = ("BioCompute-RDNA", "Catalyst", "Skate-2-DX11-Backend-", "Zero", "Trinity-Network", "SplitFrame-", "GTX-570-Driver", "BioLLM")


def render_feature(value):
    label, sep, detail = value.partition(": ")
    if sep and len(label) <= 40:
        return f'<li><strong>{esc(label)}:</strong> {esc(detail)}</li>'
    return f'<li>{esc(value)}</li>'


def render_profile(repo, p, review_date):
    name = repo["name"]
    lang = repo.get("language") or "Repository"
    summary = p["summary"]
    category = p["category"]
    stage = p["stage"]
    tier = "flagship" if name in FLAGSHIPS else "archive"
    visibility = "" if tier == "flagship" else " hidden"
    planned = str(stage == "Planned").lower()
    search = " ".join([name, lang, json.dumps(p, ensure_ascii=False)]).lower()
    stats = "".join(f'<div class="stat-tile"><strong>{esc(v)}</strong><span>{esc(label)}</span></div>' for v,label,_ in p["metrics"][:2])
    metrics = "".join(f'<tr><td>{esc(v)}</td><td><strong>{esc(label)}</strong><br>{esc(scope)}</td></tr>' for v,label,scope in p["metrics"])
    architecture = "".join(f'<div class="node">{esc(x)}</div>' for x in p["architecture"])
    features = "".join(render_feature(x) for x in p["features"])
    validation = "".join(f'<li>{esc(x)}</li>' for x in p["validation"])
    links = "".join(f'<a href="{source_url(x["url"])}">{esc(x["label"])} ↗</a>' for x in p["sources"])
    release = repo.get("latest_release")
    release_html = (f'<p class="small"><strong>Published release:</strong> <a href="{valid_url(release["url"])}">{esc(release["name"])} ↗</a> · {esc((release.get("date") or "")[:10])}{" · prerelease" if release.get("prerelease") else ""}</p>'
                    if release else '<p class="small">No public GitHub Release in snapshot.</p>')
    runs = []
    for run in repo.get("recent_runs", []):
        outcome = run["conclusion"]
        state = outcome if outcome in ("success","failure","cancelled") else "other"
        runs.append(f'<li><span><a href="{valid_url(run["url"])}">{esc(run["name"])} ↗</a><br><span class="status">{esc(run["branch"])} · {esc(run["date"][:10])} UTC</span></span><span class="run-outcome {state}">{esc(outcome.upper())}</span></li>')
    runs_html = '<ul class="run-list">' + "".join(runs) + '</ul>' if runs else '<p class="small">No public workflow runs in the snapshot.</p>'
    return (
        f'<article class="card catalog-card" id="project-{esc(name.lower())}" style="--accent:#6aa8ff" data-category="{esc(category)}" data-tier="{tier}" data-planned="{planned}" data-search="{esc(search)}"{visibility}>'
        f'<div class="dossier-top"><div><div class="eyebrow">{esc(category)} · {esc(lang)}</div><h3>{esc(p["title"])}</h3></div><span class="evidence-chip {evidence_class(stage)}">{esc(stage)}</span></div>'
        f'<div class="dossier-version">{esc(p["version"])}</div><p class="summary">{esc(summary)}</p><div class="dossier-stats">{stats}</div>'
        f'<details><summary>Technical architecture, tests &amp; evidence</summary>'
        f'<div class="architecture"><h4>System architecture</h4><div class="pipeline">{architecture}</div></div>'
        f'<h4>Technical implementation</h4><ul>{features}</ul>'
        f'<h4>Performance &amp; engineering metrics</h4><div class="table-wrap"><table><thead><tr><th scope="col">Result</th><th scope="col">Workload &amp; scope</th></tr></thead><tbody>{metrics}</tbody></table></div>'
        f'<h4>Validation record</h4><ul>{validation}</ul>'
        f'<h4>Latest repository workflows &amp; release</h4><div class="test-meta">{release_html}{runs_html}</div>'
        f'<h4>Known limitations</h4><div class="limits">{esc(p["limitations"])}</div>'
        f'<h4>Next milestone</h4><p class="next">{esc(p["next"])}</p>'
        f'<h4>Supporting evidence</h4><p class="status">Technical review: {esc(review_date)}. GitHub workflow data refreshed independently.</p><div class="source-links">{links}</div></details>'
        f'<div class="cardfoot"><span class="status">★ {int(repo["stargazers_count"])} · Forks {int(repo["forks_count"])}</span><a href="{valid_url(repo["html_url"])}">Source repository ↗</a></div></article>'
    )


def fallback_profile(repo):
    name = repo["name"]
    return {"title": name, "category": "Lab infrastructure", "version": "Review pending", "stage": "Planned",
            "summary": repo.get("description") or "Public repository discovered by the automatic inventory.",
            "architecture": ["Source available", "Technical review pending"],
            "features": ["A technical profile has not yet been reviewed."],
            "metrics": [["—","Published test evidence","No curated result available."]],
            "validation": ["Check current public workflow metadata below."],
            "limitations": "No performance or implementation claims until reviewed.",
            "next": "Review repository source and add evidence.",
            "sources": [{"label": "Public source", "url": repo["html_url"]}]}


def render(source: str, data: dict) -> str:
    repos = data["repos"]
    if data["schema"] != 1 or not repos or any(r["visibility"] != "public" for r in repos):
        raise ValueError("Refusing to publish invalid or nonpublic snapshot")
    by_name = {r["name"].lower(): r for r in repos}
    date = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
    source = replace_marker(source, "count", str(len(repos)))
    source = replace_marker(source, "catalog-status", f"{len(repos)} public repositories · Updated {date}")
    source = replace_marker(source, "activity-status", f"Public default-branch commits · Updated {date}")
    profiles = profile_data()
    review_date = json.loads(PROFILES.read_text(encoding="utf-8"))["review_date"]
    cards = []
    for repo in sorted(repos, key=lambda r: FLAGSHIPS.index(r["name"]) if r["name"] in FLAGSHIPS else len(FLAGSHIPS)):
        p = profiles.get(repo["name"]) or fallback_profile(repo)
        cards.append(render_profile(repo, p, review_date))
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
