"""GitHub tool — repos, issues, PRs via PyGithub (needs GITHUB_TOKEN)."""
from __future__ import annotations

from typing import Any, ClassVar

from mate.config import settings
from mate.tools.base import Tool


class GitHubTool(Tool):
    name = "github"
    description = "GitHub: list repos, issues, PRs. Actions: list_repos, list_issues, list_prs, get_repo."
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list_repos", "list_issues", "list_prs", "get_repo"]},
            "repo": {"type": "string"},
            "limit": {"type": "integer", "default": 10},
        },
        "required": ["action"],
    }

    async def run(self, **kwargs: Any) -> str:
        if not settings.github_token:
            return "ERROR: GITHUB_TOKEN not set in .env. Add a personal access token to enable GitHub."
        try:
            from github import Github

            gh = Github(settings.github_token)
            me = gh.get_user()
            action = kwargs["action"]
            limit = int(kwargs.get("limit", 10))

            if action == "list_repos":
                repos = [r.full_name for r in me.get_repos()[:limit]]
                return "\n".join(repos) or "(no repos)"
            if action == "get_repo":
                r = gh.get_repo(kwargs["repo"])
                return f"{r.full_name}\n{r.description}\nStars: {r.stargazers_count} | Forks: {r.forks_count}\n{r.html_url}"
            if action == "list_issues":
                repo = gh.get_repo(kwargs["repo"])
                return "\n".join(f"#{i.number} {i.title} [{i.state}]" for i in repo.get_issues(state="open")[:limit]) or "(no open issues)"
            if action == "list_prs":
                repo = gh.get_repo(kwargs["repo"])
                return "\n".join(f"#{p.number} {p.title} [{p.state}]" for p in repo.get_pulls(state="open")[:limit]) or "(no open PRs)"
            return f"Unknown action: {action}"
        except Exception as e:  # noqa: BLE001
            return f"GitHub error: {e}"
