#!/usr/bin/env python3
"""Refresh profile SVG metrics from public GitHub repositories."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


LOGIN = "eatncodee"
API_URL = "https://api.github.com/graphql"
REST_URL = "https://api.github.com"
TOKEN = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
CACHE_PATH = Path("stats_cache.json")
SVG_PATHS = (Path("dark_mode.svg"), Path("light_mode.svg"))
SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def graphql(query: str, variables: dict) -> dict:
    if not TOKEN:
        raise RuntimeError(
            "An API token is required. Pass GH_STATS_TOKEN or GITHUB_TOKEN "
            "to the stats updater."
        )
    payload = json.dumps({"query": query, "variables": variables}).encode()
    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "eatncodee-profile-stats",
        },
        method="POST",
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read())
            if result.get("errors"):
                raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
            return result["data"]
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", "replace")
            if error.code in (429, 500, 502, 503, 504) and attempt < 4:
                retry_after = error.headers.get("Retry-After")
                delay = int(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
                time.sleep(min(delay, 60))
                continue
            raise RuntimeError(f"GitHub API returned {error.code}: {body}") from error
        except urllib.error.URLError as error:
            if attempt == 4:
                raise RuntimeError(f"Could not reach GitHub API: {error}") from error
            time.sleep(2 ** attempt)
    raise RuntimeError("GitHub API retry limit reached")


def public_rest(path: str) -> dict | list:
    """Read public account/repository metadata without the Actions token."""
    request = urllib.request.Request(
        f"{REST_URL}{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "eatncodee-profile-stats",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def public_account_stats() -> tuple[int, int, int]:
    """Return public follower count, owned public repo count, and total stars."""
    account = public_rest(f"/users/{LOGIN}")
    repos: list[dict] = []
    page = 1
    while True:
        batch = public_rest(f"/users/{LOGIN}/repos?type=owner&per_page=100&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return (
        account["followers"],
        len(repos),
        sum(repo["stargazers_count"] for repo in repos),
    )


REPOSITORIES_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $cursor,
      ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER],
      privacy: PUBLIC, orderBy: {field: UPDATED_AT, direction: DESC}) {
      edges {
        node {
          nameWithOwner
          defaultBranchRef {
            name
            target { ... on Commit { history { totalCount } } }
          }
        }
      }
      pageInfo { endCursor hasNextPage }
    }
  }
}
"""

HISTORY_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef {
      target {
        ... on Commit {
          history(first: 100, after: $cursor) {
            edges {
              node {
                additions
                deletions
                author { user { login } }
              }
            }
            pageInfo { endCursor hasNextPage }
          }
        }
      }
    }
  }
}
"""


def list_public_repositories() -> list[dict]:
    cursor = None
    repos: list[dict] = []
    while True:
        user = graphql(REPOSITORIES_QUERY, {"login": LOGIN, "cursor": cursor})["user"]
        connection = user["repositories"]
        repos.extend(edge["node"] for edge in connection["edges"])
        page = connection["pageInfo"]
        if not page["hasNextPage"]:
            return repos
        cursor = page["endCursor"]


def authored_history(repo: dict) -> dict[str, int]:
    branch = repo.get("defaultBranchRef")
    if not branch or not branch.get("target"):
        return {"commits": 0, "additions": 0, "deletions": 0}
    owner, name = repo["nameWithOwner"].split("/", 1)
    cursor = None
    commits = additions = deletions = 0
    while True:
        result = graphql(HISTORY_QUERY, {"owner": owner, "name": name, "cursor": cursor})
        repository = result.get("repository")
        default_branch = repository and repository.get("defaultBranchRef")
        target = default_branch and default_branch.get("target")
        if not target:
            break
        history = target["history"]
        for edge in history["edges"]:
            node = edge["node"]
            author = node.get("author") or {}
            user = author.get("user") or {}
            if user.get("login", "").lower() == LOGIN.lower():
                commits += 1
                additions += node["additions"]
                deletions += node["deletions"]
        page = history["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]
    return {"commits": commits, "additions": additions, "deletions": deletions}


def collect_stats() -> dict[str, int]:
    repos = list_public_repositories()
    followers, owned_repos, owned_stars = public_account_stats()
    cache = json.loads(CACHE_PATH.read_text()) if CACHE_PATH.exists() else {}
    next_cache = {}
    contributed_repos = 0
    total_commits = additions = deletions = 0

    for repo in repos:
        name = repo["nameWithOwner"]
        branch = repo.get("defaultBranchRef")
        target = branch and branch.get("target")
        branch_name = branch and branch.get("name")
        branch_commits = target["history"]["totalCount"] if target else 0
        previous = cache.get(name)
        if (
            previous
            and previous.get("branch_name") == branch_name
            and previous.get("branch_commits") == branch_commits
        ):
            counts = previous["counts"]
        else:
            counts = authored_history(repo)
        next_cache[name] = {
            "branch_name": branch_name,
            "branch_commits": branch_commits,
            "counts": counts,
        }

        total_commits += counts["commits"]
        additions += counts["additions"]
        deletions += counts["deletions"]
        if counts["commits"]:
            contributed_repos += 1

    CACHE_PATH.write_text(json.dumps(next_cache, indent=2, sort_keys=True) + "\n")
    return {
        "repo_data": owned_repos,
        "contrib_data": contributed_repos,
        "star_data": owned_stars,
        "commit_data": total_commits,
        "follower_data": followers,
        "loc_add": additions,
        "loc_del": deletions,
        "loc_data": additions - deletions,
    }


def update_svg(path: Path, stats: dict[str, int]) -> None:
    tree = ET.parse(path)
    root = tree.getroot()
    for element_id, value in stats.items():
        element = root.find(f".//*[@id='{element_id}']")
        if element is None:
            raise RuntimeError(f"SVG element id not found: {element_id} in {path}")
        element.text = f"{value:,}"
    tree.write(path, encoding="utf-8", xml_declaration=True)


def main() -> None:
    stats = collect_stats()
    for path in SVG_PATHS:
        update_svg(path, stats)
    print("Updated public GitHub stats:", json.dumps(stats, sort_keys=True))


if __name__ == "__main__":
    main()
