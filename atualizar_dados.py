#!/usr/bin/env python3
"""
Mantem um cache local das vagas abertas de velrino/jobs, junta as vagas de
tecnologia de outros murais do GitHub (fontes_extras.py) e gera vagas_data.js (+ vagas_detalhes.js),
usado pela interface vagas.html.

- 1a execucao: baixa todas as vagas abertas (~22 requisicoes) e cria vagas_cache.json.
- Proximas: pede ao GitHub so as issues criadas/alteradas desde a ultima
  sincronizacao (normalmente 1 requisicao). Vagas novas ou editadas entram,
  vagas fechadas saem do cache.

Uso:
  python atualizar_dados.py              # atualizacao incremental
  python atualizar_dados.py --completo   # ignora o cache e baixa tudo de novo
Usa GITHUB_TOKEN do ambiente, se existir.
"""
import argparse
import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

from fontes_extras import coletar
from vagas import REPO, fetch_remote_issues, label, parse

BRASILIA = timezone(timedelta(hours=-3))  # horario de Brasilia (o runner do GitHub roda em UTC)

CACHE = "vagas_cache.json"
CACHE_VERSAO = 1

# Secoes do corpo da issue que interessam (o resto e metadado)
SECOES = {
    "Responsibilities": "responsabilidades",
    "Requirements": "requisitos",
    "Compensation": "salario",
    "Application and working conditions": "condicoes",
    "Original posting and application": "link_original",
    "Published on": "publicada",
}


def secoes(body):
    out = {}
    for m in re.finditer(r"^##\s+(.+?)\s*$\n(.*?)(?=^##\s|\Z)", body, re.M | re.S):
        chave = SECOES.get(m.group(1).strip())
        if chave:
            out[chave] = m.group(2).strip()
    return out


def enxuta(issue):
    """Guarda no cache so os campos da issue que o parse usa."""
    return {
        "number": issue["number"], "title": issue["title"], "body": issue.get("body") or "",
        "labels": [{"name": l["name"]} for l in issue["labels"]],
        "html_url": issue["html_url"], "created_at": issue["created_at"],
        "updated_at": issue["updated_at"],
    }


def carregar_cache():
    if not os.path.exists(CACHE):
        return None
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        return c if c.get("versao") == CACHE_VERSAO else None
    except (OSError, ValueError):
        return None


def sincronizar(completo=False):
    cache = None if completo else carregar_cache()
    # Marca o inicio da sincronizacao (com folga de 5 min contra diferenca de relogio)
    inicio = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if cache is None:
        print("Sem cache: baixando todas as vagas abertas...")
        issues = {str(i["number"]): enxuta(i) for i in fetch_remote_issues(labels=None)}
        novas, atualizadas, removidas = len(issues), 0, 0
    else:
        issues = cache["issues"]
        print(f"Cache com {len(issues)} vagas. Buscando mudancas desde {cache['sincronizado']}...")
        # state=all para saber tambem quais vagas foram fechadas
        mudancas = fetch_remote_issues(labels=None, state="all", since=cache["sincronizado"])
        novas = atualizadas = removidas = 0
        for i in mudancas:
            k = str(i["number"])
            if i["state"] == "closed":
                if issues.pop(k, None):
                    removidas += 1
            else:
                if k in issues:
                    atualizadas += issues[k]["updated_at"] != i["updated_at"]
                else:
                    novas += 1
                issues[k] = enxuta(i)

    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump({"versao": CACHE_VERSAO, "sincronizado": inicio, "issues": issues}, f, ensure_ascii=False)
    print(f"{novas} novas, {atualizadas} atualizadas, {removidas} fechadas. Total: {len(issues)} vagas abertas.")
    return list(issues.values())


def gerar_js(issues):
    vagas = []
    for i in issues:
        v = parse(i)
        labels = [l["name"] for l in i["labels"]]
        s = secoes(i["body"])
        vagas.append({
            "n": v["numero"], "fonte": REPO, "empresa": v["empresa"], "cargo": v["cargo"],
            "local": v["local"], "area": v["area"], "nivel": v["nivel"],
            "work": label(labels, "work"), "regiao": v["regiao"], "tipo": v["tipo"],
            "techs": v["techs"], "url": v["url"],
            "data": s.get("publicada") or v["criada"],
            "resp": s.get("responsabilidades", ""), "req": s.get("requisitos", ""),
            "salario": s.get("salario", ""), "cond": s.get("condicoes", ""),
            "link": s.get("link_original", ""),
        })
    vagas += coletar(vagas)  # outros murais de vagas de tecnologia, sem repetidas
    vagas.sort(key=lambda v: v["data"], reverse=True)
    # vagas_data.js: indice leve de TODAS as vagas (totais, filtros e contagens reais).
    # Textos longos (73% do tamanho) ficam de fora: detalhes/<i>.js tem a descricao da vaga i
    # (a pagina baixa so as da pagina exibida) e vagas_detalhes.js tem todas (so para a busca
    # no texto da descricao).
    agora = datetime.now(BRASILIA)
    detalhes, leves = {}, []
    for v in vagas:
        detalhes[v["url"]] = [v.get("resp", ""), v.get("req", ""), v.get("cond", "")]
        leve = {k: x for k, x in v.items() if k not in ("resp", "req", "cond")}
        if leve.get("link") == leve["url"]:
            leve["link"] = ""  # a pagina usa a url quando o link esta vazio
        leves.append(leve)
    versao = agora.strftime("%Y%m%d%H%M%S")
    for nome, var, payload in (
        ("vagas_data.js", "DADOS", {"atualizado": agora.strftime("%d/%m/%Y %H:%M"), "versao": versao, "vagas": leves}),
        ("vagas_detalhes.js", "DETALHES", {"versao": versao, "d": detalhes}),
    ):
        with open(nome, "w", encoding="utf-8") as f:
            f.write(f"window.{var} = ")
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";\n")
    shutil.rmtree("detalhes", ignore_errors=True)
    os.makedirs("detalhes")
    for i, v in enumerate(vagas):
        with open(os.path.join("detalhes", f"{i}.js"), "w", encoding="utf-8") as f:
            f.write(f"DET({i},{json.dumps(detalhes[v['url']], ensure_ascii=False, separators=(',', ':'))});\n")
    print("vagas_data.js, vagas_detalhes.js e detalhes/ gerados — abra vagas.html no navegador.")


def main():
    ap = argparse.ArgumentParser(description="Atualiza os dados da interface de vagas")
    ap.add_argument("--completo", action="store_true", help="ignora o cache e baixa tudo de novo")
    a = ap.parse_args()
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    gerar_js(sincronizar(a.completo))


if __name__ == "__main__":
    main()
