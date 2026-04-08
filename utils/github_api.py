import requests


class GitHubAPIError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _extract_api_message(payload, fallback):
    if isinstance(payload, dict):
        return payload.get("message") or fallback
    return fallback


def _normalize_items(items):
    results = []
    for item in items[:5]:
        if not isinstance(item, dict):
            continue

        title = item.get("title")
        body = item.get("body")
        results.append(
            {
                "title": title if isinstance(title, str) else str(title or ""),
                "body": body if isinstance(body, str) else str(body or ""),
            }
        )
    return results


def _get_json(url, headers, timeout=10):
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise GitHubAPIError(f"GitHub request failed: {exc}", status_code=502) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise GitHubAPIError("GitHub API returned invalid JSON.", status_code=502) from exc

    if response.status_code >= 400:
        message = _extract_api_message(payload, "Request failed.")
        raise GitHubAPIError(f"GitHub API error: {message}", status_code=response.status_code)

    return payload


def _auth_headers(token):
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-proj-local-app",
    }


def _validate_token(headers):
    payload = _get_json("https://api.github.com/user", headers)
    if not isinstance(payload, dict):
        raise GitHubAPIError("GitHub API error: Invalid user payload.", status_code=502)
    return payload


def list_repositories(token):
    if not token:
        raise GitHubAPIError("Missing GitHub access token.", status_code=401)

    headers = _auth_headers(token)
    _validate_token(headers)

    payload = _get_json("https://api.github.com/user/repos?sort=updated&per_page=50", headers)
    if not isinstance(payload, list):
        raise GitHubAPIError("GitHub API error: Unexpected repos format.", status_code=502)

    repos = []
    for repo in payload:
        if not isinstance(repo, dict):
            continue
        full_name = repo.get("full_name")
        owner = (repo.get("owner") or {}).get("login") if isinstance(repo.get("owner"), dict) else None
        name = repo.get("name")
        if isinstance(full_name, str) and isinstance(owner, str) and isinstance(name, str):
            repos.append({"full_name": full_name, "owner": owner, "name": name})
    return repos


def get_repo_issues_prs(token, owner, repo):
    if not token:
        raise GitHubAPIError("Missing GitHub access token.", status_code=401)
    if not owner or not repo:
        raise GitHubAPIError("Missing repository owner or name.", status_code=400)

    headers = _auth_headers(token)
    _validate_token(headers)

    url = f"https://api.github.com/repos/{owner}/{repo}/issues?state=open&per_page=50"
    payload = _get_json(url, headers)
    if not isinstance(payload, list):
        raise GitHubAPIError("GitHub API error: Unexpected issue list format.", status_code=502)

    items = []
    for raw in payload:
        if not isinstance(raw, dict):
            continue
        title = raw.get("title")
        body = raw.get("body")
        number = raw.get("number")
        html_url = raw.get("html_url")
        is_pr = isinstance(raw.get("pull_request"), dict)
        items.append(
            {
                "id": int(number) if isinstance(number, int) else number,
                "title": title if isinstance(title, str) else str(title or ""),
                "body": body if isinstance(body, str) else str(body or ""),
                "type": "pr" if is_pr else "issue",
                "html_url": html_url if isinstance(html_url, str) else "",
            }
        )

    items.sort(key=lambda x: (0 if x["type"] == "pr" else 1, str(x.get("id", ""))))
    return items


def get_issues_prs(token):
    # Backward-compatible helper: pull first repo and return up to 5 items.
    repos = list_repositories(token)
    if not repos:
        return []
    first = repos[0]
    data = get_repo_issues_prs(token, first["owner"], first["name"])
    return _normalize_items(data)
