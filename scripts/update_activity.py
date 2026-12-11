"""Render profile activity from GitHub's contribution data, without extra packages."""

import argparse
import json
import os
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions { totalCount }
      }
    }
  }
}
"""


def fetch_activity(login):
    token = os.environ["GH_TOKEN"]
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json", "User-Agent": "profile-activity"},
    )
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError("GitHub could not return contribution data; keeping the existing card.")
    collection = result["data"]["user"]["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    days = {day["date"]: day["contributionCount"]
            for week in calendar["weeks"] for day in week["contributionDays"]}
    public_commits = sum(item["contributions"]["totalCount"]
                         for item in collection["commitContributionsByRepository"]
                         if not item["repository"]["isPrivate"])
    return calendar["totalContributions"], public_commits, days


VOID, CARBON, PHOSPHOR, DUST, ANALOG, INK, LINE = (
    "#080808", "#141414", "#f5f3ed", "#cbc8be", "#85837d", "#55534f", "#2b2a27")
MONO = "'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "'Space Grotesk', 'IBM Plex Sans', 'Segoe UI', Ubuntu, Arial, sans-serif"


def render_card(login, total, commits, days):
    today = datetime.now(ZoneInfo("America/Recife")).date()
    dates = [today - timedelta(days=89-i) for i in range(90)]
    counts = [days.get(day.isoformat(), 0) for day in dates]
    active = sum(count > 0 for count in counts[-30:])
    peak = max(5, max(counts))
    svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="360" viewBox="0 0 900 360" role="img" aria-labelledby="title description">
<title id="title">Atividade de {escape(login)} no GitHub</title>
<desc id="description">{commits} commits públicos e {total} contribuições nos últimos 12 meses. {active} dias ativos nos últimos 30 dias. Gráfico diário dos últimos 90 dias; escala de 0 a {peak} contribuições.</desc>
<style>
text {{font-family:{MONO};letter-spacing:1.2px}}
.label {{fill:{ANALOG};font-size:11px}}
.value {{fill:{PHOSPHOR};font-family:{SANS};font-size:40px;font-weight:500;letter-spacing:-1px}}
.period {{fill:{ANALOG};font-size:10.5px}}
.bar {{animation:appear .65s ease both}}
.blink {{animation:blink 1.1s steps(1) infinite}}
@keyframes appear {{from {{opacity:0}} to {{opacity:1}}}}
@keyframes blink {{50% {{opacity:0}}}}
@media (prefers-reduced-motion:reduce) {{.bar,.blink {{animation:none}}}}
</style>
<rect width="900" height="360" fill="{VOID}"/>
<rect x=".5" y=".5" width="899" height="359" fill="none" stroke="{LINE}"/>
<text x="28" y="32" fill="{DUST}" font-size="10.5">FIG. 04 — GITHUB TELEMETRY</text>
<rect class="blink" x="{900-28-8}" y="24" width="8" height="8" fill="{PHOSPHOR}"/>
<text x="{900-28-18}" y="32" class="period" text-anchor="end">@{escape(login.upper())} · LIVE</text>
<path d="M0 48.5h900" stroke="{LINE}"/>''']
    for i, (x, label, value, period) in enumerate((
        (28, "COMMITS PÚBLICOS", commits, "ÚLTIMOS 12 MESES"),
        (320, "CONTRIBUIÇÕES", total, "ÚLTIMOS 12 MESES"),
        (612, "DIAS ATIVOS", active, "ÚLTIMOS 30 DIAS"),
    ), 1):
        if i > 1:
            svg.append(f'<path d="M{x-20}.5 68v80" stroke="{LINE}"/>')
        svg.append(f'<text class="label" x="{x}" y="80">0{i} / {label}</text>'
                   f'<text class="value" x="{x}" y="124">{value:,}</text>'
                   f'<text class="period" x="{x}" y="146">{period}</text>')
    svg.append(f'<path d="M0 172.5h900" stroke="{LINE}"/>'
               f'<text class="label" x="28" y="200">CONTRIBUIÇÕES DIÁRIAS :: ÚLTIMOS 90 DIAS</text>')
    left, width, baseline, chart_height = 52, 820, 288, 66
    for value in (0, peak):
        y = baseline - chart_height * value / peak
        svg.append(f'<path d="M{left} {y:.2f}h{width}" stroke="{LINE}" stroke-dasharray="{"0" if value == 0 else "2 4"}"/>'
                   f'<text x="28" y="{y+4:.2f}" class="period">{value}</text>')
    step = width / len(counts)
    for i, (day, count) in enumerate(zip(dates, counts)):
        height = max(2, chart_height * count / peak)
        x, y = left + i * step, baseline - height
        color = PHOSPHOR if count else INK
        svg.append(f'<rect class="bar" x="{x:.2f}" y="{y:.2f}" width="{step-2:.2f}" height="{height:.2f}" fill="{color}" style="animation-delay:{i*4}ms">'
                   f'<title>{day.strftime("%d/%m/%Y")}: {count} contribuições</title></rect>')
    for index, anchor in ((0, "start"), (44, "middle"), (89, "end")):
        x = left + index * step + (step - 2 if index == 89 else 0)
        svg.append(f'<text x="{x:.2f}" y="308" class="period" text-anchor="{anchor}">{dates[index].strftime("%d/%m")}</text>')
    svg.append(f'<path d="M0 324.5h900" stroke="{LINE}"/>'
               f'<text x="28" y="346" class="period">FONTE :: GITHUB GRAPHQL · ATUALIZADO EM {today.strftime("%d/%m/%Y")}</text></svg>')
    return "\n".join(svg) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--login", default="GabaDev2412")
    parser.add_argument("--output", type=Path, default=Path("assets/github-activity.svg"))
    args = parser.parse_args()
    total, commits, days = fetch_activity(args.login)
    if not days:
        raise RuntimeError("Empty contribution calendar; keeping the existing card.")
    svg = render_card(args.login, total, commits, days)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Updated activity card for {args.login}.")


if __name__ == "__main__":
    main()
