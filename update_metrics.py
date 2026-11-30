"""Render public GitHub metrics. Python standard library only."""

import json
import os
import urllib.request
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
USER = "thiaguinbn"
COLORS = {"Python": "#2F66D0", "TypeScript": "#2F6656", "JavaScript": "#A67B23", "HTML": "#D96A43", "CSS": "#AA5870"}


def request(path, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "thiaguinbn-profile"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if payload is None else json.dumps(payload).encode()
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("https://api.github.com/" + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def collect():
    profile = request(f"users/{USER}")
    repos = []
    page = 1
    while True:
        batch = request(f"users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    own = [repo for repo in repos if not repo["fork"] and not repo["archived"] and not repo["private"]]
    languages = Counter()
    for repo in own:
        languages.update(request(f"repos/{USER}/{repo['name']}/languages"))
    query = """query($login:String!) { user(login:$login) {
      contributionsCollection { contributionCalendar {
        totalContributions weeks { contributionDays { date contributionCount contributionLevel } }
      } }
    } }"""
    response = request("graphql", {"query": query, "variables": {"login": USER}})
    if response.get("errors"):
        raise RuntimeError("GitHub contribution query failed; previous metrics preserved")
    calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return {"repos": len(own), "stars": sum(repo["stargazers_count"] for repo in own),
            "followers": profile["followers"], "languages": dict(languages),
            "calendar": calendar, "updated": datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M · Brasília")}


def render(data):
    e = lambda value: escape(str(value), quote=True)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="365" viewBox="0 0 1000 365" role="img" aria-labelledby="title desc">',
           '<title id="title">Atividade pública no GitHub</title>',
           '<desc id="desc">Métricas públicas e calendário de contribuições. Linguagens medidas em bytes de código, não em habilidade.</desc>',
           '<rect x="1" y="1" width="998" height="363" rx="18" fill="#F5F1E7" stroke="#D9D3C5"/>',
           '<g font-family="Arial,sans-serif">',
           '<text x="30" y="39" fill="#182D3E" font-size="20" font-weight="bold">Registro de bordo</text>',
           f'<text x="30" y="61" fill="#647580" font-size="11">Atualizado em {e(data["updated"])}</text>']
    values = [(data["repos"], "repositórios próprios"), (data["stars"], "estrelas recebidas"),
              (data["followers"], "seguidores"), (data["calendar"]["totalContributions"], "contribuições · 12 meses")]
    for i, (value, label) in enumerate(values):
        x = 30 + i * 240
        svg.extend([f'<text x="{x}" y="111" fill="#2F66D0" font-size="32" font-weight="bold">{e(value)}</text>',
                    f'<text x="{x}" y="133" fill="#647580" font-size="12">{e(label)}</text>'])
    svg.append('<text x="30" y="170" fill="#182D3E" font-size="12">Calendário de contribuições</text>')
    levels = {"NONE": "#E2DDD3", "FIRST_QUARTILE": "#B4C4AC", "SECOND_QUARTILE": "#719B83", "THIRD_QUARTILE": "#4B8970", "FOURTH_QUARTILE": "#2F6656"}
    for wi, week in enumerate(data["calendar"]["weeks"][-53:]):
        for day in week["contributionDays"]:
            from datetime import date
            weekday = (date.fromisoformat(day["date"]).weekday() + 1) % 7
            x, y = 30 + wi * 17, 184 + weekday * 13
            color = levels.get(day.get("contributionLevel"), "#E2DDD3")
            svg.append(f'<rect x="{x}" y="{y}" width="13" height="9" rx="2" fill="{color}"><title>{e(day["date"])}: {int(day["contributionCount"])} contribuições</title></rect>')
    svg.append('<text x="30" y="298" fill="#182D3E" font-size="12">Linguagens em repositórios públicos · bytes de código</text>')
    ordered = sorted(data["languages"].items(), key=lambda pair: (-pair[1], pair[0]))
    top = ordered[:4]
    rest = sum(value for _, value in ordered[4:])
    if rest:
        top.append(("Outras", rest))
    total = sum(data["languages"].values())
    cursor = 30
    for i, (language, value) in enumerate(top):
        width = 900 * value / total if total else 0
        color = COLORS.get(language, "#647580")
        svg.append(f'<rect x="{cursor:.2f}" y="310" width="{width:.2f}" height="7" fill="{color}"/>')
        svg.append(f'<text x="{30+i*185}" y="340" fill="{color}" font-size="11">{e(language)} {value/total:.1%}</text>')
        cursor += width
    svg.extend(['<circle cx="955" cy="35" r="4" fill="#4B8970"><animate attributeName="opacity" values="1;.25;1" dur="3s" repeatCount="indefinite"/></circle>', '</g></svg>'])
    return "\n".join(svg)


def main():
    data = collect()
    svg = render(data)
    # Write only after every API request and rendering step succeeds.
    output = ROOT / "metrics.svg"
    temporary = output.with_suffix(".tmp")
    temporary.write_text(svg, encoding="utf-8")
    temporary.replace(output)
    print("Public profile metrics updated")


if __name__ == "__main__":
    main()
