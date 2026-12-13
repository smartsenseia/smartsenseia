"""Generate assets/stats.svg and assets/languages.svg from the GitHub API.

Runs in GitHub Actions (see .github/workflows/stats.yml) with the built-in
GITHUB_TOKEN, so it only sees public data. Standard library only.
"""
import json
import os
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "smartsenseia")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
EXCLUDE_REPOS = {USER}  # the profile repo itself
FONT = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
# Languages that only show up because of vendored dependencies (e.g. a committed venv)
EXCLUDE_LANGS = {"C", "C++", "Cython", "Fortran", "Batchfile", "PowerShell", "Meson"}
PALETTE = ["#E8C468", "#8DB3D9", "#5FA8A0", "#C98B6B", "#A78BCB", "#7F8FA6"]


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if "errors" in out:
        raise RuntimeError(out["errors"])
    return out["data"]


QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions }
      totalCommitContributions
      restrictedContributionsCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def card(width, height, title, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
  <rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" rx="10" fill="#0F2A4A" stroke="#2A5687"/>
  <g font-family="{FONT}">
    <text x="24" y="36" fill="#FFFFFF" font-size="17" font-weight="700">{escape(title)}</text>
    <rect x="24" y="46" width="40" height="3" rx="1.5" fill="#E8C468"/>
    {body}
  </g>
</svg>
'''


def stats_svg(d):
    cc = d["contributionsCollection"]
    repos = [n for n in d["repositories"]["nodes"] if n["name"] not in EXCLUDE_REPOS]
    rows = [
        ("Contributions (last 12 months)", cc["contributionCalendar"]["totalContributions"]),
        ("Commits (last 12 months)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
        ("Public repositories", len(repos)),
        ("Stars earned", sum(n["stargazerCount"] for n in repos)),
    ]
    body = ""
    for i, (label, value) in enumerate(rows):
        y = 84 + i * 30
        body += (f'<text x="24" y="{y}" fill="#C9DAEC" font-size="14">{label}</text>'
                 f'<text x="396" y="{y}" fill="#FFFFFF" font-size="15" font-weight="700" text-anchor="end">{value:,}</text>')
    return card(420, 200, "GitHub activity", body)


def languages_svg(d):
    # Each repository counts equally: average of per-repository language shares.
    # This keeps one huge repository from dominating the chart.
    totals = {}
    for n in d["repositories"]["nodes"]:
        if n["name"] in EXCLUDE_REPOS:
            continue
        edges = [e for e in n["languages"]["edges"] if e["node"]["name"] not in EXCLUDE_LANGS]
        size = sum(e["size"] for e in edges)
        if not size:
            continue
        for e in edges:
            totals[e["node"]["name"]] = totals.get(e["node"]["name"], 0) + e["size"] / size
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:6]
    total = sum(v for _, v in top) or 1
    # stacked bar
    x, bar = 24.0, ""
    for i, (name, v) in enumerate(top):
        w = 372 * v / total
        bar += f'<rect x="{x:.1f}" y="66" width="{max(w, 0.5):.1f}" height="10" fill="{PALETTE[i]}"/>'
        x += w
    bar = f'<clipPath id="c"><rect x="24" y="66" width="372" height="10" rx="5"/></clipPath><g clip-path="url(#c)">{bar}</g>'
    legend = ""
    for i, (name, v) in enumerate(top):
        col, row = i % 2, i // 2
        lx, ly = 24 + col * 190, 104 + row * 28
        legend += (f'<circle cx="{lx+5}" cy="{ly-4}" r="5" fill="{PALETTE[i]}"/>'
                   f'<text x="{lx+16}" y="{ly}" fill="#C9DAEC" font-size="13.5">{escape(name)}</text>'
                   f'<text x="{lx+170}" y="{ly}" fill="#FFFFFF" font-size="13.5" text-anchor="end">{100*v/total:.1f}%</text>')
    return card(420, 200, "Most used languages", bar + legend)


def main():
    d = gql(QUERY, {"login": USER})["user"]
    os.makedirs("assets", exist_ok=True)
    with open("assets/stats.svg", "w", encoding="utf-8") as f:
        f.write(stats_svg(d))
    with open("assets/languages.svg", "w", encoding="utf-8") as f:
        f.write(languages_svg(d))
    print("stats updated")


if __name__ == "__main__":
    main()
