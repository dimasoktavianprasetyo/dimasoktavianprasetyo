"""Generate a cyber-noir GitHub Contribution Activity Graph SVG.

Fetches the last 31 days of contributions via GitHub GraphQL API using GITHUB_TOKEN
and renders an SVG matching github-readme-activity-graph's visual layout and palette.
Uses Python standard library only (no external dependencies).
"""
import datetime
import html
import json
import os
import sys
import urllib.request

GRAPHQL_URL = "https://api.github.com/graphql"


def fetch_contributions(username: str, token: str):
    query = """
    query($login: String!) {
      user(login: $login) {
        name
        contributionsCollection {
          contributionCalendar {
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
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "github-activity-graph-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")

    user = data["data"]["user"]
    display_name = (user.get("name") or "").strip() or username
    days = []
    for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], int(day["contributionCount"])))

    days.sort(key=lambda item: item[0])
    return display_name, days[-31:]


def monotone_cubic_path(points):
    """Build a smooth SVG cubic Bezier path that never overshoots flat baselines."""
    n_pts = len(points)
    if n_pts == 0:
        return ""
    if n_pts == 1:
        return f"M {points[0][0]:.2f} {points[0][1]:.2f}"

    dx = [points[i + 1][0] - points[i][0] for i in range(n_pts - 1)]
    dy = [points[i + 1][1] - points[i][1] for i in range(n_pts - 1)]
    slopes = [dy[i] / dx[i] if dx[i] != 0 else 0.0 for i in range(n_pts - 1)]

    tangents = [0.0] * n_pts
    tangents[0] = slopes[0]
    tangents[-1] = slopes[-1]
    for i in range(1, n_pts - 1):
        if slopes[i - 1] * slopes[i] <= 0:
            tangents[i] = 0.0
        else:
            tangents[i] = (slopes[i - 1] + slopes[i]) / 2.0

    for i in range(n_pts - 1):
        if slopes[i] == 0:
            tangents[i] = 0.0
            tangents[i + 1] = 0.0
        else:
            a = tangents[i] / slopes[i]
            b = tangents[i + 1] / slopes[i]
            sq = a * a + b * b
            if sq > 9.0:
                t = 3.0 / (sq ** 0.5)
                tangents[i] = t * a * slopes[i]
                tangents[i + 1] = t * b * slopes[i]

    cmds = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(n_pts - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        h = (x1 - x0) / 3.0
        cx1, cy1 = x0 + h, y0 + tangents[i] * h
        cx2, cy2 = x1 - h, y1 - tangents[i + 1] * h
        cmds.append(f"C {cx1:.2f} {cy1:.2f}, {cx2:.2f} {cy2:.2f}, {x1:.2f} {y1:.2f}")
    return " ".join(cmds)


def render_svg(display_name: str, days):
    w, h = 1200, 420
    pad_l, pad_r, pad_t, pad_b = 92, 42, 74, 68
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    y_base = pad_t + plot_h

    counts = [c for _, c in days]
    raw_max = max(counts) if counts else 0
    if raw_max <= 10:
        y_max = 10
        y_step = 1
    else:
        y_step = max(1, (raw_max + 9) // 10)
        y_max = ((raw_max + y_step - 1) // y_step) * y_step

    n_pts = max(1, len(days))
    x_step = plot_w / max(1, n_pts - 1)

    pts = []
    for idx, (date_str, cnt) in enumerate(days):
        px = pad_l + idx * x_step
        py = y_base - (cnt / y_max) * plot_h
        pts.append((px, py))

    line_path = monotone_cubic_path(pts)
    area_path = f"{line_path} L {pts[-1][0]:.2f} {y_base:.2f} L {pts[0][0]:.2f} {y_base:.2f} Z"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">',
        '  <defs>',
        '    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#00FF41" stop-opacity="0.28"/>',
        '      <stop offset="100%" stop-color="#00FF41" stop-opacity="0.03"/>',
        '    </linearGradient>',
        f'    <clipPath id="plotClip"><rect x="{pad_l - 8}" y="{pad_t - 8}" width="{plot_w + 16}" height="{plot_h + 16}"/></clipPath>',
        '  </defs>',
        f'  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="4.5" fill="#060911" stroke="#162235" stroke-width="1"/>',
        f'  <text x="{w / 2:.0f}" y="38" text-anchor="middle" fill="#00FF41" font-family="\'Segoe UI\', Ubuntu, Sans-Serif" font-size="20" font-weight="600">{html.escape(display_name)}\'s Contribution Graph</text>',
        f'  <text x="26" y="{pad_t + plot_h / 2:.0f}" text-anchor="middle" transform="rotate(-90 26 {pad_t + plot_h / 2:.0f})" fill="#00FF41" font-family="\'Segoe UI\', Ubuntu, Sans-Serif" font-size="13" font-weight="500">Contributions</text>',
        f'  <text x="{pad_l + plot_w / 2:.0f}" y="{h - 18}" text-anchor="middle" fill="#00FF41" font-family="\'Segoe UI\', Ubuntu, Sans-Serif" font-size="13" font-weight="500">Days</text>',
    ]

    # Horizontal gridlines & Y ticks
    y_val = 0
    while y_val <= y_max:
        gy = y_base - (y_val / y_max) * plot_h
        parts.append(
            f'  <line x1="{pad_l}" y1="{gy:.2f}" x2="{pad_l + plot_w}" y2="{gy:.2f}" stroke="#00FF41" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="3 3"/>'
        )
        parts.append(
            f'  <text x="{pad_l - 12}" y="{gy + 4:.2f}" text-anchor="end" fill="#00FF41" font-family="\'Segoe UI\', Ubuntu, Sans-Serif" font-size="12">{y_val}</text>'
        )
        y_val += y_step

    # Vertical gridlines & X day ticks
    for idx, (date_str, _) in enumerate(days):
        gx = pad_l + idx * x_step
        day_num = str(int(date_str.split("-")[2]))
        parts.append(
            f'  <line x1="{gx:.2f}" y1="{pad_t}" x2="{gx:.2f}" y2="{y_base}" stroke="#00FF41" stroke-opacity="0.12" stroke-width="1" stroke-dasharray="3 3"/>'
        )
        parts.append(
            f'  <text x="{gx:.2f}" y="{y_base + 22}" text-anchor="middle" fill="#00FF41" font-family="\'Segoe UI\', Ubuntu, Sans-Serif" font-size="12">{day_num}</text>'
        )

    # Area fill + smooth line + points
    parts.append(f'  <g clip-path="url(#plotClip)">')
    parts.append(f'    <path d="{area_path}" fill="url(#areaGrad)"/>')
    parts.append(f'    <path d="{line_path}" fill="none" stroke="#00F3FF" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>')
    for px, py in pts:
        parts.append(f'    <circle cx="{px:.2f}" cy="{py:.2f}" r="4.2" fill="#FF0055"/>')
    parts.append('  </g>')
    parts.append('</svg>')
    return "\n".join(parts)


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else "dist/github-activity-graph.svg"
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    username = os.environ.get("GITHUB_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "dimasoktavianprasetyo"
    token = os.environ.get("GITHUB_TOKEN", "").strip()

    if token:
        display_name, days = fetch_contributions(username, token)
    else:
        today = datetime.date.today()
        days = [((today - datetime.timedelta(days=30 - i)).isoformat(), (i * 3) % 7) for i in range(31)]
        display_name = "Don Dimas Oktavian Prasetyo"

    svg = render_svg(display_name, days)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    print(f"wrote {out_path} ({len(days)} days, user={display_name})")


if __name__ == "__main__":
    main()

