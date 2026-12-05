#!/usr/bin/env python3
"""
Dados públicos do perfil para o cartão de aventureiro e o calendário da espada.

Uma consulta GraphQL: calendário de contribuições do último ano e bytes por linguagem
dos repositórios públicos (sem forks). Grava gh-data.json para os geradores.

Token: GITHUB_TOKEN (no Action: METRICS_TOKEN se existir, senão github.token). Só leitura.
Uso: python3 .github/scripts/gh_data.py [--out gh-data.json] [--login Bruno-Piter]
"""
import argparse
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timezone

QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    databaseId
    createdAt
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      nodes {
        languages(first: 12, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def graphql(token, login):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-cards",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def streaks(days, today):
    """Sequência atual (hoje sem commit ainda não quebra) e a maior do período."""
    longest = run = 0
    for _, count, _ in days:
        run = run + 1 if count > 0 else 0
        longest = max(longest, run)
    current = 0
    for i, (day, count, _) in enumerate(reversed(days)):
        if count > 0:
            current += 1
        elif i == 0 and day == today.isoformat():
            continue
        else:
            break
    return current, longest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="gh-data.json")
    parser.add_argument("--login", default=os.environ.get("GH_LOGIN", "Bruno-Piter"))
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        sys.exit("GITHUB_TOKEN ausente: a API GraphQL exige autenticação.")

    user = graphql(token, args.login)
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [
        (d["date"], d["contributionCount"], d["weekday"])
        for week in calendar["weeks"]
        for d in week["contributionDays"]
    ]
    today = datetime.now(timezone.utc).date()
    days = [d for d in days if d[0] <= today.isoformat()]

    languages, colors = {}, {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            languages[name] = languages.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"]

    current, longest = streaks(days, today)
    best = max(days, key=lambda d: d[1]) if days else ("", 0, 0)
    data = {
        "login": user["login"],
        "id": user["databaseId"],
        "since": user["createdAt"][:4],
        "generated": today.isoformat(),
        "total": calendar["totalContributions"],
        "days": days,
        "active_days": sum(1 for d in days if d[1] > 0),
        "streak": current,
        "longest": longest,
        "best": {"date": best[0], "count": best[1]},
        "languages": dict(sorted(languages.items(), key=lambda kv: -kv[1])),
        "language_colors": colors,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f)
    print(f"{data['login']}: {data['total']} contribuições, {data['active_days']} dias ativos, "
          f"sequência {current} (maior {longest}), {len(languages)} linguagens")


if __name__ == "__main__":
    main()
