#!/usr/bin/env python3

import html
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


USERNAME = "hanumanbhalerao2077"
API_ROOT = "https://api.github.com"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
README_PATH = REPOSITORY_ROOT / "README.md"
CALENDAR_PATH = REPOSITORY_ROOT / "assets" / "contribution-calendar.svg"
STATS_START = "<!-- github-stats:start -->"
STATS_END = "<!-- github-stats:end -->"
ACTIVITY_START = "<!-- github-activity:start -->"
ACTIVITY_END = "<!-- github-activity:end -->"


def github_token():
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def api_get(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-profile-contribution-updater",
    }
    token = github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(f"{API_ROOT}{path}", headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def graphql_get(query, variables):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-profile-contribution-updater",
    }
    token = github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload = json.dumps(
        {"query": query, "variables": variables}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{API_ROOT}/graphql",
        data=payload,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)

    if result.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {result['errors']}")
    return result["data"]


def escape_text(value):
    return html.escape(str(value), quote=False)


def escape_attribute(value):
    return html.escape(str(value), quote=True)


def fetch_profile_statistics():
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=365)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        followers {
          totalCount
        }
        following {
          totalCount
        }
        repositories(
          first: 100
          ownerAffiliations: [OWNER]
          privacy: PUBLIC
          orderBy: {field: PUSHED_AT, direction: DESC}
        ) {
          totalCount
          nodes {
            languages(
              first: 10
              orderBy: {field: SIZE, direction: DESC}
            ) {
              edges {
                size
                node {
                  name
                }
              }
            }
          }
        }
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          totalIssueContributions
          totalPullRequestContributions
          totalPullRequestReviewContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    variables = {
        "login": USERNAME,
        "from": since.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "to": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    data = graphql_get(query, variables)
    if not data.get("user"):
        raise RuntimeError(f"GitHub user not found: {USERNAME}")
    return data["user"]


def contribution_days(profile):
    calendar = profile["contributionsCollection"]["contributionCalendar"]
    days = []
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            days.append(
                {
                    "date": datetime.fromisoformat(day["date"]).date(),
                    "count": day["contributionCount"],
                }
            )
    return sorted(days, key=lambda item: item["date"])


def calculate_streaks(days):
    day_counts = {day["date"]: day["count"] for day in days}
    today = datetime.now(timezone.utc).date()
    current = 0

    cursor = today
    if day_counts.get(cursor, 0) == 0:
        cursor -= timedelta(days=1)
    while day_counts.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)

    longest = 0
    running = 0
    for day in days:
        if day["count"] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    return current, longest


def language_totals(profile):
    totals = {}
    for repository in profile["repositories"]["nodes"]:
        for edge in repository["languages"]["edges"]:
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + edge["size"]
    return totals


def render_statistics(profile):
    collection = profile["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    current_streak, longest_streak = calculate_streaks(
        contribution_days(profile)
    )
    languages = language_totals(profile)
    language_total = sum(languages.values())
    top_languages = sorted(
        languages.items(), key=lambda item: item[1], reverse=True
    )[:8]

    rows = [
        ("Current streak", f"{current_streak} days"),
        ("Longest streak", f"{longest_streak} days"),
        (
            "Total contributions (365d)",
            f"{calendar['totalContributions']:,}",
        ),
        (
            "Commits (365d)",
            f"{collection['totalCommitContributions']:,}",
        ),
        (
            "Pull requests (365d)",
            f"{collection['totalPullRequestContributions']:,}",
        ),
        (
            "Issues (365d)",
            f"{collection['totalIssueContributions']:,}",
        ),
        (
            "Reviews (365d)",
            f"{collection['totalPullRequestReviewContributions']:,}",
        ),
        (
            "Public repositories",
            f"{profile['repositories']['totalCount']:,}",
        ),
        ("Followers", f"{profile['followers']['totalCount']:,}"),
        ("Following", f"{profile['following']['totalCount']:,}"),
    ]

    table_rows = []
    for index in range(0, len(rows), 2):
        left = rows[index]
        right = rows[index + 1] if index + 1 < len(rows) else ("", "")
        table_rows.append(
            "<tr>"
            f"<td>{escape_text(left[0])}</td>"
            f"<td><b>{escape_text(left[1])}</b></td>"
            f"<td>{escape_text(right[0])}</td>"
            f"<td><b>{escape_text(right[1])}</b></td>"
            "</tr>"
        )

    language_rows = []
    if language_total:
        for name, size in top_languages:
            percentage = size / language_total * 100
            language_rows.append(
                "<tr>"
                f"<td>{escape_text(name)}</td>"
                f"<td>{percentage:.1f}%</td>"
                "</tr>"
            )
    else:
        language_rows.append(
            "<tr><td colspan=\"2\">No public language data returned.</td></tr>"
        )

    return "\n".join(
        [
            "<table>",
            "<thead>",
            "<tr>",
            "<th>Contribution metric</th>",
            "<th>Value</th>",
            "<th>Profile metric</th>",
            "<th>Value</th>",
            "</tr>",
            "</thead>",
            "<tbody>",
            *table_rows,
            "</tbody>",
            "</table>",
            "",
            "<h4>Most-used programming languages</h4>",
            "<table>",
            "<thead>",
            "<tr><th>Language</th><th>Usage</th></tr>",
            "</thead>",
            "<tbody>",
            *language_rows,
            "</tbody>",
            "</table>",
        ]
    )


def calendar_color(count):
    if count == 0:
        return "#1e293b"
    if count <= 2:
        return "#164e63"
    if count <= 5:
        return "#0891b2"
    if count <= 9:
        return "#22d3ee"
    return "#c084fc"


def render_calendar_svg(profile):
    days = contribution_days(profile)
    weeks = profile["contributionsCollection"]["contributionCalendar"]["weeks"]
    week_count = max(1, len(weeks))
    width = max(900, 90 + week_count * 15)
    height = 190
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg"',
        f' width="{width}" height="{height}" viewBox="0 0 {width} {height}"',
        ' role="img" aria-labelledby="title desc">',
        "<title id=\"title\">GitHub contribution calendar</title>",
        "<desc id=\"desc\">Actual GitHub contribution data rendered as a"
        " dark-theme weekly calendar.</desc>",
        "<defs>",
        '<linearGradient id="background" x1="0" y1="0" x2="1" y2="1">',
        '<stop offset="0" stop-color="#020617"/>',
        '<stop offset="1" stop-color="#0f172a"/>',
        "</linearGradient>",
        '<pattern id="grid" width="48" height="48"',
        ' patternUnits="userSpaceOnUse">',
        '<path d="M48 0H0V48" fill="none" stroke="#38bdf8"',
        ' stroke-opacity=".05"/>',
        "</pattern>",
        "</defs>",
        f'<rect width="{width}" height="{height}" rx="18"',
        ' fill="url(#background)"/>',
        f'<rect width="{width}" height="{height}" rx="18"',
        ' fill="url(#grid)"/>',
        '<text x="28" y="30" fill="#f8fafc"',
        ' font-family="Segoe UI,Arial,sans-serif" font-size="16"',
        ' font-weight="700">GITHUB CONTRIBUTION CALENDAR</text>',
    ]

    month_labels = []
    previous_month = None
    for week_index, week in enumerate(weeks):
        if not week["contributionDays"]:
            continue
        first_date = datetime.fromisoformat(
            week["contributionDays"][0]["date"]
        ).date()
        month_key = (first_date.year, first_date.month)
        if month_key != previous_month:
            month_labels.append(
                (week_index, first_date.strftime("%b"))
            )
            previous_month = month_key

    for week_index, label in month_labels:
        x = 56 + week_index * 15
        svg.append(
            f'<text x="{x}" y="51" fill="#94a3b8"'
            ' font-family="Segoe UI,Arial,sans-serif"'
            f' font-size="11">{escape_text(label)}</text>'
        )

    day_map = {day["date"]: day["count"] for day in days}
    for week_index, week in enumerate(weeks):
        for day_index, day in enumerate(week["contributionDays"]):
            date = datetime.fromisoformat(day["date"]).date()
            count = day_map.get(date, day["contributionCount"])
            x = 56 + week_index * 15
            y = 62 + day_index * 15
            svg.append(
                f'<rect x="{x}" y="{y}" width="11" height="11" rx="3"'
                f' fill="{calendar_color(count)}">'
                f"<title>{date.isoformat()}: {count} contributions</title>"
                "</rect>"
            )

    svg.extend(
        [
            '<text x="56" y="176" fill="#94a3b8"',
            ' font-family="Segoe UI,Arial,sans-serif" font-size="11">',
            "LESS",
            "</text>",
        ]
    )
    legend_colors = ["#1e293b", "#164e63", "#0891b2", "#22d3ee", "#c084fc"]
    for index, color in enumerate(legend_colors):
        x = 96 + index * 15
        svg.append(
            f'<rect x="{x}" y="166" width="11" height="11" rx="3"'
            f' fill="{color}"/>'
        )
    svg.extend(
        [
            '<text x="176" y="176" fill="#94a3b8"',
            ' font-family="Segoe UI,Arial,sans-serif" font-size="11">',
            "MORE",
            "</text>",
            "</svg>",
        ]
    )
    return "\n".join(svg) + "\n"


def fetch_recent_repositories():
    events = api_get(f"/users/{USERNAME}/events/public?per_page=100")
    owned_repositories = api_get(
        f"/users/{USERNAME}/repos?sort=pushed&per_page=10&type=owner"
    )

    repository_names = []
    for event in events:
        repository = event.get("repo", {}).get("name")
        if repository and repository not in repository_names:
            repository_names.append(repository)

    for repository in owned_repositories:
        repository_name = repository.get("full_name")
        if repository_name and repository_name not in repository_names:
            repository_names.append(repository_name)

    return repository_names[:12]


def fetch_recent_commits(repository_names, since):
    repository_activity = []
    since_value = urllib.parse.quote(since, safe="")

    for repository_name in repository_names:
        encoded_repository = urllib.parse.quote(repository_name, safe="/")
        commits = api_get(
            f"/repos/{encoded_repository}/commits"
            f"?author={USERNAME}&since={since_value}&per_page=100"
        )

        valid_commits = []
        for commit in commits:
            commit_data = commit.get("commit", {})
            author = commit_data.get("author") or {}
            commit_date = author.get("date")
            if commit_date:
                valid_commits.append(
                    {
                        "date": commit_date,
                        "message": (
                            commit_data.get("message") or "Commit"
                        ).splitlines()[0],
                        "url": commit.get("html_url", ""),
                    }
                )

        if valid_commits:
            valid_commits.sort(key=lambda item: item["date"], reverse=True)
            repository_activity.append(
                {
                    "name": repository_name,
                    "url": f"https://github.com/{repository_name}",
                    "count": len(valid_commits),
                    "latest": valid_commits[0],
                }
            )

    repository_activity.sort(
        key=lambda item: item["latest"]["date"], reverse=True
    )
    return repository_activity


def render_activity(repository_activity):
    if not repository_activity:
        return (
            "<p><i>No recent authored commits were returned by GitHub's public "
            "API during this 30-day window.</i></p>"
        )

    rows = []
    for activity in repository_activity[:10]:
        repository = escape_text(activity["name"])
        repository_url = escape_attribute(activity["url"])
        commit = activity["latest"]
        commit_message = escape_text(commit["message"])
        commit_url = escape_attribute(commit["url"])
        commit_date = datetime.fromisoformat(
            commit["date"].replace("Z", "+00:00")
        ).strftime("%Y-%m-%d")

        rows.append(
            "<tr>"
            f"<td><a href=\"{repository_url}\">{repository}</a></td>"
            f"<td>{activity['count']}</td>"
            f"<td><a href=\"{commit_url}\">{commit_message}</a></td>"
            f"<td>{commit_date}</td>"
            "</tr>"
        )

    return "\n".join(
        [
            "<table>",
            "<thead>",
            "<tr>",
            "<th>Repository</th>",
            "<th>Commits (30d)</th>",
            "<th>Latest commit</th>",
            "<th>Date (UTC)</th>",
            "</tr>",
            "</thead>",
            "<tbody>",
            *rows,
            "</tbody>",
            "</table>",
        ]
    )


def replace_marker_block(readme, start_marker, end_marker, content):
    if start_marker not in readme or end_marker not in readme:
        raise RuntimeError(f"README markers not found: {start_marker}")

    start = readme.index(start_marker)
    end = readme.index(end_marker, start) + len(end_marker)
    generated = f"{start_marker}\n{content}\n{end_marker}"
    return readme[:start] + generated + readme[end:]


def update_readme(statistics, activity):
    readme = README_PATH.read_text(encoding="utf-8")
    updated = replace_marker_block(
        readme, STATS_START, STATS_END, statistics
    )
    updated = replace_marker_block(
        updated, ACTIVITY_START, ACTIVITY_END, activity
    )
    if updated != readme:
        README_PATH.write_text(updated, encoding="utf-8")


def update_calendar(svg):
    current = ""
    if CALENDAR_PATH.exists():
        current = CALENDAR_PATH.read_text(encoding="utf-8")
    if svg != current:
        CALENDAR_PATH.parent.mkdir(parents=True, exist_ok=True)
        CALENDAR_PATH.write_text(svg, encoding="utf-8")


def main():
    profile = fetch_profile_statistics()
    statistics = render_statistics(profile)
    calendar = render_calendar_svg(profile)

    since = (
        datetime.now(timezone.utc) - timedelta(days=30)
    ).isoformat(timespec="seconds").replace("+00:00", "Z")
    repository_names = fetch_recent_repositories()
    repository_activity = fetch_recent_commits(repository_names, since)
    activity = render_activity(repository_activity)

    update_readme(statistics, activity)
    update_calendar(calendar)
    print(
        "Updated profile statistics, contribution calendar, "
        f"and activity for {len(repository_activity)} repositories"
    )


if __name__ == "__main__":
    main()
