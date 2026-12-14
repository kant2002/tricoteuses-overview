#!/usr/bin/env python3
"""Generate static HTML pages listing the organizations and projects of git.tricoteuses.fr.

Collects the data from the Forgejo API into data/organizations.json and renders
the pages into output/. Ukrainian descriptions are read from cache/translations.json,
which translate.py fills in.
"""

import html
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from translate import DATA_PATH, load_cache

FORGEJO_URL = "https://git.tricoteuses.fr"
API_URL = f"{FORGEJO_URL}/api/v1"
PAGE_SIZE = 50
USER_AGENT = "tricoteuses-overview-generator/1.0"

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"

PAGE_STYLE = """
body { font-family: system-ui, sans-serif; line-height: 1.5; color: #222; max-width: 72rem; margin: 2rem auto; padding: 0 1rem; }
table { width: 100%; border-collapse: collapse; margin-bottom: 2rem; }
th, td { text-align: left; vertical-align: top; padding: 0.5rem; border-bottom: 1px solid #ddd; }
thead th { background: #f4f4f4; }
.empty { color: #888; }
"""


class GenerationError(Exception):
    """A failure that stops the run before any HTML is written."""


def http_request(request: urllib.request.Request) -> tuple[str, str]:
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content_type = response.headers.get("Content-Type", "")
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise GenerationError(f"HTTP {error.code} from {request.full_url}: {detail}") from error
    except urllib.error.URLError as error:
        raise GenerationError(f"Network error for {request.full_url}: {error.reason}") from error
    return content_type, body


def get_forgejo_json(path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    url = f"{API_URL}/{path}?{urllib.parse.urlencode(params)}"
    content_type, body = http_request(
        urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    )
    if "application/json" not in content_type:
        raise GenerationError(
            f"Expected JSON from {url} but got {content_type or 'no content type'}. "
            "The server is probably serving a bot-check page; nothing was written."
        )
    return json.loads(body)


def fetch_all(path: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_ids: set[Any] = set()
    page = 1
    while True:
        batch = get_forgejo_json(path, {"limit": PAGE_SIZE, "page": page})
        new_items = [item for item in batch if item["id"] not in seen_ids]
        if not new_items:
            return items
        seen_ids.update(item["id"] for item in new_items)
        items.extend(new_items)
        page += 1


def is_listed_repo(repo: dict[str, Any]) -> bool:
    return not (repo.get("private") or repo.get("fork") or repo.get("mirror") or repo.get("archived"))


def collect_organizations() -> list[dict[str, Any]]:
    organizations = []
    for org in fetch_all("orgs"):
        if org.get("visibility") != "public":
            continue
        username = org["username"]
        projects = [
            {
                "name": repo["name"],
                "url": repo["html_url"],
                "description": repo.get("description") or "",
            }
            for repo in fetch_all(f"orgs/{username}/repos")
            if is_listed_repo(repo)
        ]
        projects.sort(key=lambda project: project["name"].casefold())
        organizations.append(
            {
                "username": username,
                "name": org.get("full_name") or username,
                "url": f"{FORGEJO_URL}/{username}",
                "description": org.get("description") or "",
                "projects": projects,
            }
        )
    organizations.sort(key=lambda org: org["name"].casefold())
    return organizations


def write_data(organizations: list[dict[str, Any]]) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(organizations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def translation_for(text: str, cache: dict[str, str]) -> str | None:
    """Return the Ukrainian text, "" for an empty source, or None if not translated yet."""
    if not text:
        return ""
    return cache.get(text)


def attach_translations(organizations: list[dict[str, Any]], cache: dict[str, str]) -> None:
    for org in organizations:
        org["description_uk"] = translation_for(org["description"], cache)
        for project in org["projects"]:
            project["description_uk"] = translation_for(project["description"], cache)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def description_cell(text: str | None, lang: str) -> str:
    if text is None:
        return '<span class="empty">not translated yet</span>'
    if not text:
        return '<span class="empty">—</span>'
    return f'<span lang="{lang}">{esc(text)}</span>'


def render_page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{PAGE_STYLE}</style>
</head>
<body>
{body}
</body>
</html>
"""


def render_index(organizations: list[dict[str, Any]]) -> str:
    rows = "\n".join(
        f"""<tr>
<td><a href="{esc(org['url'])}">{esc(org['name'])}</a></td>
<td><a href="orgs/{esc(org['username'])}.html">{len(org['projects'])}</a></td>
<td>{description_cell(org['description'], 'fr')}</td>
<td>{description_cell(org['description_uk'], 'uk')}</td>
</tr>"""
        for org in organizations
    )
    body = f"""<h1>Organizations on git.tricoteuses.fr</h1>
<p>Descriptions are shown in the original French and in Ukrainian (translated with Google Cloud Translation).</p>
<table>
<thead><tr><th>Organization</th><th>Projects</th><th>Description (original)</th><th>Description (Ukrainian)</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>"""
    return render_page("Organizations — Tricoteuses", body)


def render_org_page(org: dict[str, Any]) -> str:
    if org["projects"]:
        rows = "\n".join(
            f"""<tr>
<td><a href="{esc(project['url'])}">{esc(project['name'])}</a></td>
<td>{description_cell(project['description'], 'fr')}</td>
<td>{description_cell(project['description_uk'], 'uk')}</td>
</tr>"""
            for project in org["projects"]
        )
        projects_html = f"""<table>
<thead><tr><th>Project</th><th>Description (original)</th><th>Description (Ukrainian)</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>"""
    else:
        projects_html = '<p class="empty">No public projects.</p>'
    body = f"""<p><a href="../index.html">&larr; All organizations</a></p>
<h1>{esc(org['name'])}</h1>
<p>Forgejo: <a href="{esc(org['url'])}">{esc(org['url'])}</a></p>
<h2>Description</h2>
<table>
<tbody>
<tr><th>Original (French)</th><td>{description_cell(org['description'], 'fr')}</td></tr>
<tr><th>Ukrainian</th><td>{description_cell(org['description_uk'], 'uk')}</td></tr>
</tbody>
</table>
<h2>Projects</h2>
{projects_html}"""
    return render_page(f"{org['name']} — Tricoteuses", body)


def write_site(organizations: list[dict[str, Any]]) -> None:
    (OUTPUT_DIR / "orgs").mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "index.html").write_text(render_index(organizations), encoding="utf-8")
    for org in organizations:
        (OUTPUT_DIR / "orgs" / f"{org['username']}.html").write_text(render_org_page(org), encoding="utf-8")


def main() -> int:
    try:
        organizations = collect_organizations()
        write_data(organizations)
        attach_translations(organizations, load_cache())
        write_site(organizations)
    except GenerationError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    items = [item for org in organizations for item in [org, *org["projects"]]]
    untranslated = sum(1 for item in items if item["description_uk"] is None)
    project_count = sum(len(org["projects"]) for org in organizations)
    print(f"Wrote {len(organizations)} organizations and {project_count} projects to {OUTPUT_DIR}")
    if untranslated:
        print(f"Warning: {untranslated} descriptions have no Ukrainian translation yet; run translate.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
