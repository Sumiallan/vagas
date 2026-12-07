#!/usr/bin/env python3
"""
Analisa as vagas de https://github.com/velrino/jobs/issues:
  - filtra apenas vagas remotas (label work:remote)
  - detecta a stack (label specialty:* + tecnologias citadas no titulo/corpo)
  - ordena por stack e senioridade
  - imprime no terminal e salva vagas_remotas.md e vagas_remotas.csv

Uso:
  python vagas.py                      # todas as vagas remotas abertas
  python vagas.py --stack python       # so vagas que citam python
  python vagas.py --nivel senior       # so um nivel
  python vagas.py --regiao brazil      # so uma regiao
Opcional: defina GITHUB_TOKEN para evitar o limite de 60 req/h da API.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from collections import Counter

REPO = "velrino/jobs"
API = f"https://api.github.com/repos/{REPO}/issues"

# Ordem de senioridade (menor -> maior)
NIVEIS = ["intern", "entry-level", "junior", "mid", "senior", "staff",
          "principal", "lead", "manager", "unspecified"]

# Ordem das especialidades
AREAS = ["backend", "frontend", "fullstack", "mobile", "platform", "ai-ml",
         "architecture", "security", "qa", "embedded", "game-development",
         "visual-design", "it-support", "unspecified"]

# Tecnologias detectadas no titulo/corpo -> nome exibido
TECHS = {
    r"\bjava\b(?!\s*script)": "Java", r"\bkotlin\b": "Kotlin", r"\bspring\b": "Spring",
    r"\bpython\b": "Python", r"\bdjango\b": "Django", r"\bfastapi\b": "FastAPI",
    r"\bnode(\.?js)?\b": "Node.js", r"\bnest\.?js\b": "NestJS",
    r"\btypescript\b": "TypeScript", r"\bjavascript\b": "JavaScript",
    r"\breact native\b": "React Native", r"\breact(\.?js)?\b(?! native)": "React",
    r"\bnext\.?js\b": "Next.js", r"\bangular\b": "Angular", r"\bvue(\.?js)?\b": "Vue",
    r"\bgo\b(?=lang|\s+developer|\s+engineer|\s*\(golang\))|\bgolang\b": "Go",
    r"\bruby\b|\brails\b": "Ruby/Rails", r"\bphp\b": "PHP", r"\blaravel\b": "Laravel",
    r"\.net\b|\bc#|\bdotnet\b": ".NET/C#", r"\bc\+\+": "C++", r"\brust\b": "Rust",
    r"\belixir\b": "Elixir", r"\bscala\b": "Scala", r"\bswift\b": "Swift",
    r"\bflutter\b": "Flutter", r"\bdart\b": "Dart", r"\bandroid\b": "Android",
    r"\bios\b": "iOS", r"\baws\b": "AWS", r"\bazure\b": "Azure", r"\bgcp\b": "GCP",
    r"\bkubernetes\b|\bk8s\b": "Kubernetes", r"\bterraform\b": "Terraform",
    r"\bdevops\b": "DevOps", r"\bsre\b": "SRE", r"\bspark\b": "Spark",
    r"\bdatabricks\b": "Databricks", r"\bsql\b": "SQL", r"\bsalesforce\b": "Salesforce",
    r"\bsap\b": "SAP", r"\bllm\b|\bgenai\b|\bgenerative ai\b": "LLM/GenAI",
    r"\bmachine learning\b|\bml engineer\b": "ML",
}
NIVEL_TITULO = [(re.compile(p, re.I), n) for p, n in [
    (r"\b(est[aá]gi|intern)", "intern"), (r"\b(j[uú]nior|jr)\b", "junior"),
    (r"\b(pleno|pl|mid)\b", "mid"), (r"\b(s[eê]nior|sr)\b", "senior"),
    (r"\bstaff\b", "staff"), (r"\bprincipal\b", "principal"),
    (r"\b(tech lead|lead|l[ií]der)\b", "lead"), (r"\b(manager|gerente|head)\b", "manager"),
]]
TECH_RE = [(re.compile(p, re.I), n) for p, n in TECHS.items()]


def fetch_remote_issues(labels="work:remote", state="open", since=None, repo=REPO):
    """Baixa issues do repositorio. since (ISO 8601) traz so as alteradas depois dessa data."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "vagas-script"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = (f"https://api.github.com/repos/{repo}/issues?state={state}&per_page=100"
           + (f"&labels={labels}" if labels else "")
           + (f"&since={since}&sort=updated&direction=asc" if since else ""))
    issues = []
    while url:
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                page = json.load(r)
                link = r.headers.get("Link", "")
        except urllib.error.HTTPError as e:
            sys.exit(f"Erro na API do GitHub ({e.code}): {e.read().decode()[:200]}\n"
                     "Dica: defina GITHUB_TOKEN se estourou o limite de requisicoes.")
        except urllib.error.URLError as e:
            sys.exit(f"Sem conexao com o GitHub: {e.reason}")
        issues += [i for i in page if "pull_request" not in i]
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = m.group(1) if m else None
        print(f"\r  baixadas {len(issues)} vagas...", end="", file=sys.stderr)
    print(file=sys.stderr)
    return issues


def label(labels, prefix, default="unspecified"):
    for l in labels:
        if l.startswith(prefix + ":"):
            return l.split(":", 1)[1]
    return default


def parse(issue):
    labels = [l["name"] for l in issue["labels"]]
    title = issue["title"]
    body = issue.get("body") or ""
    m = re.match(r"\[(.+?)\]\s*(.+?)\s+—\s+(.+)$", title)
    empresa, cargo, local = (m.groups() if m else ("?", title, "?"))
    # Tecnologias no titulo contam mais; corpo completa a lista
    techs_titulo = [n for rx, n in TECH_RE if rx.search(cargo)]
    techs_corpo = [n for rx, n in TECH_RE if rx.search(body) and n not in techs_titulo]
    techs = techs_titulo + techs_corpo
    area = label(labels, "specialty")
    role = label(labels, "role")
    if area == "unspecified" and role not in ("engineering", "unspecified"):
        area = role  # ex.: data, design, product
    nivel = label(labels, "level")
    if nivel == "unspecified":  # tenta inferir pelo titulo
        for rx, n in NIVEL_TITULO:
            if rx.search(cargo):
                nivel = n
                break
    return {
        "numero": issue["number"],
        "empresa": empresa,
        "cargo": cargo,
        "local": local,
        "area": area,
        "nivel": nivel,
        "regiao": label(labels, "region"),
        "tipo": label(labels, "type"),
        "stack_principal": techs_titulo[0] if techs_titulo else (techs[0] if techs else "-"),
        "techs": techs,
        "url": issue["html_url"],
        "criada": issue["created_at"][:10],
    }


def sort_key(v):
    area_i = AREAS.index(v["area"]) if v["area"] in AREAS else len(AREAS) - 1.5
    nivel_i = NIVEIS.index(v["nivel"]) if v["nivel"] in NIVEIS else len(NIVEIS)
    return (area_i, v["area"], v["stack_principal"] == "-", v["stack_principal"].lower(),
            nivel_i, v["empresa"].lower())


def main():
    ap = argparse.ArgumentParser(description="Vagas remotas de velrino/jobs")
    ap.add_argument("--stack", help="filtra por tecnologia (ex.: python, react, java)")
    ap.add_argument("--nivel", help="filtra por nivel (ex.: junior, mid, senior)")
    ap.add_argument("--regiao", help="filtra por regiao (ex.: brazil, latam, worldwide)")
    ap.add_argument("--saida", default="vagas_remotas", help="prefixo dos arquivos gerados")
    a = ap.parse_args()

    vagas = [parse(i) for i in fetch_remote_issues()]
    if a.stack:
        s = a.stack.lower()
        vagas = [v for v in vagas if any(s in t.lower() for t in v["techs"]) or s in v["cargo"].lower()]
    if a.nivel:
        vagas = [v for v in vagas if v["nivel"] == a.nivel.lower()]
    if a.regiao:
        vagas = [v for v in vagas if v["regiao"] == a.regiao.lower()]
    vagas.sort(key=sort_key)

    # --- terminal ---
    area_atual = None
    for v in vagas:
        if v["area"] != area_atual:
            area_atual = v["area"]
            print(f"\n=== {area_atual.upper()} ===")
        print(f"  [{v['nivel']:<11}] {v['stack_principal']:<13} {v['empresa'][:22]:<22} "
              f"{v['cargo'][:55]:<55} {v['url']}")

    print(f"\nTotal de vagas remotas: {len(vagas)}")
    print("Por nivel:", dict(Counter(v["nivel"] for v in vagas).most_common()))
    print("Top stacks:", Counter(t for v in vagas for t in v["techs"]).most_common(15))

    # --- markdown ---
    with open(f"{a.saida}.md", "w", encoding="utf-8") as f:
        f.write(f"# Vagas remotas — {REPO}\n\nTotal: **{len(vagas)}**\n")
        area_atual = None
        for v in vagas:
            if v["area"] != area_atual:
                area_atual = v["area"]
                f.write(f"\n## {area_atual}\n\n| Nível | Stack | Empresa | Vaga | Região | Techs |\n"
                        "|---|---|---|---|---|---|\n")
            f.write(f"| {v['nivel']} | {v['stack_principal']} | {v['empresa']} | "
                    f"[{v['cargo'].replace('|', '/')}]({v['url']}) | {v['regiao']} | "
                    f"{', '.join(v['techs'][:6])} |\n")

    # --- csv ---
    with open(f"{a.saida}.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(vagas[0].keys()) if vagas else ["numero"])
        w.writeheader()
        for v in vagas:
            w.writerow({**v, "techs": ", ".join(v["techs"])})

    print(f"\nArquivos gerados: {a.saida}.md e {a.saida}.csv")


if __name__ == "__main__":
    main()
