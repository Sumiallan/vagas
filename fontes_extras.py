#!/usr/bin/env python3
"""
Vagas de tecnologia de outros murais no GitHub (repositorios de comunidades
que publicam vagas como issues, no mesmo estilo de velrino/jobs).

Cada issue aberta e convertida para o mesmo formato usado em vagas_data.js.
So entram vagas de tecnologia, publicadas a partir de DESDE (2026), e sem
repeticao (nem entre os murais, nem com as vagas do velrino/jobs).
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from vagas import TECH_RE, fetch_remote_issues

# repositorio -> (area padrao, regiao padrao, local padrao)
FONTES = {
    "backend-br/vagas": ("backend", "brazil", "Brasil"),
    "frontendbr/vagas": ("frontend", "brazil", "Brasil"),
    "DevOps-Brasil/Vagas": ("platform", "brazil", "Brasil"),
    "dotnetdevbr/vagas": ("backend", "brazil", "Brasil"),
    "soujava/vagas-java": ("backend", "brazil", "Brasil"),
    "rustdevbr/vagas": ("backend", "brazil", "Brasil"),
    "phpdevbr/vagas": ("backend", "brazil", "Brasil"),
    "Gommunity/vagas": ("backend", "brazil", "Brasil"),
    "react-brasil/vagas": ("frontend", "brazil", "Brasil"),
    "vuejs-br/vagas": ("frontend", "brazil", "Brasil"),
    "CocoaHeadsBrasil/vagas": ("mobile", "brazil", "Brasil"),
    "androiddevbr/vagas": ("mobile", "brazil", "Brasil"),
    "flutterbr/vagas": ("mobile", "brazil", "Brasil"),
    "qa-brasil/vagas": ("qa", "brazil", "Brasil"),
    "datascience-br/vagas": ("data", "brazil", "Brasil"),
    "backend-pt/vagas": ("backend", "europe", "Portugal"),
    "Sylision/vagas": ("unspecified", "brazil", "Brasil"),
    "huntit-br/vagas": ("unspecified", "brazil", "Brasil"),
}
DESDE = "2026-01-01"  # so vagas publicadas a partir desta data

# Cargo precisa ser de tecnologia...
RX_TECH = re.compile(
    r"desenvolv|desarroll|developer|\bdatos\b|\bdev\b|programador|engenheir[oa]\s*(\(a\)\s*)?(de\s+)?(software|dados|ia|machine|ml|"
    r"plataforma|devops|cloud|qa|testes|seguran|confiabilidade|front|back|full|mobile|sistemas|computa)|"
    r"engineer|engineering|software|front[\s-]?end|back[\s-]?end|full[\s-]?(stack|cycle)|devops|devsecops|\bsre\b|"
    r"cloud|infra|platform|plataforma|mobile|\bios\b|android|flutter|react|angular|vue|node|java|python|golang|"
    r"\.net|\bphp\b|ruby|rust|kotlin|swift|\bqa\b|quality|teste|tester|automa[cç]|dados|\bdata\b|\bbi\b|"
    r"power\s*bi|cientista|scientist|analytics|machine learning|\bml\b|\bia\b|\bai\b|\bllm|arquitet|architect|"
    r"tech\s*lead|l[ií]der t[eé]cnic|\bcto\b|head de tecnologia|head of engineering|seguran[cç]a da informa|"
    r"cyber|ciberseguran|security|suporte t[eé]cnico|\bti\b|sistemas|\bsap\b|salesforce|dba|\bsoc\b|\bnoc\b|redes|"
    r"banco de dados|database|\bux\b|\bui\b|product (designer|manager|owner)|scrum|agile",
    re.I)
# ...e nao pode ser de vendas/comercial/RH etc.
RX_FORA = re.compile(
    r"vendedor|vendas|\bsales\b|comercial|inside sales|account (executive|manager)|\bsdr\b|\bbdr\b|marketing|"
    r"recrutador|recruiter|\brh\b|recursos humanos|financeiro|contador|cont[aá]bil|jur[ií]dico|advogad|"
    r"atendente|recepcionista|telemarketing|ai trainers?\b|desenvolv\w*(\(a\))? de (mercado|neg)|professor|docente|instrutor|"
    r"programador(\(a\))? de (manuten|produ)|annotat|transcri|customer success|sourcer|talent|neg[oó]cios|business|executiv|"
    r"\bpmo\b|escrit[oó]rio de projetos|delivery lead|program manager",
    re.I)

NIVEL_LABEL = [
    (r"est[aá]gi|\bintern(ship)?\b|trainee", "intern"), (r"j[uú]nior|\bjr\b", "junior"), (r"pleno|\bmid\b|semi[\s-]?s[eê]nior|\bssr\b", "mid"),
    (r"s[eê]nior|\bsr\b", "senior"), (r"especialista|staff", "staff"), (r"principal", "principal"),
    (r"tech\s*lead|lead|l[ií]der|\bcto\b|head", "lead"), (r"gerente|manager|coordenador", "manager"),
]
WORK_LABEL = [(r"remot|remote|home\s*office|anywhere", "remote"), (r"h[ií]brid|hybrid", "hybrid"),
              (r"presencial|on[\s-]?site|alocado", "on-site")]
TIPO_LABEL = [(r"\bclt\b", "clt"), (r"\bpj\b|contrato|contract|freela", "contract"),
              (r"est[aá]gio|internship", "internship"), (r"part[\s-]?time|meio per[ií]odo", "part-time"),
              (r"full[\s-]?time|tempo integral", "full-time")]
AREA_TITULO = [
    (r"full[\s-]?(stack|cycle)", "fullstack"), (r"front[\s-]?end|react(?! native)|angular|vue|\bui\b", "frontend"),
    (r"mobile|\bios\b|android|flutter|react native|swift|kotlin multiplatform", "mobile"),
    (r"\bqa\b|quality|teste|tester|automa[cç][aã]o de testes", "qa"),
    (r"machine learning|\bml\b|\bia\b|\bai\b|\bllm|intelig[eê]ncia artificial", "ai-ml"),
    (r"dados|\bdata\b|\bbi\b|power\s*bi|cientista|scientist|analytics|dba|banco de dados|database", "data"),
    (r"devops|devsecops|\bsre\b|cloud|infra|platform|plataforma|observabilidade|confiabilidade", "platform"),
    (r"seguran[cç]a|security|cyber|ciberseg|\bsoc\b", "security"), (r"arquitet|architect", "architecture"),
    (r"back[\s-]?end|java|python|golang|\bgo\b|\.net|\bphp\b|ruby|rust|node|elixir", "backend"),
    (r"\bux\b|designer", "design"), (r"product (manager|owner)|\bpm\b|\bpo\b|gerente de projetos", "product"),
    (r"suporte|\bti\b|helpdesk|service desk|\bnoc\b|redes", "it-support"),
]

# Secoes do corpo -> campo da interface (por palavra-chave no titulo da secao)
SECAO_CAMPO = [
    (r"requisito|requirement|qualifica|diferencia|tecnologias|stack|skills", "req"),
    (r"sal[aá]ri|remunera|faixa|compensa|moeda", "salario"),
    (r"benef[ií]cio|contrata|regime|como se candidatar|candidat|local|modalidade|modelo de trabalho|"
     r"processo seletivo|etapas|feedback", "cond"),
    (r"descri|responsabilidad|atividades|sobre a vaga|oportunidade|o que voc[eê]|desafio", "resp"),
]
SECAO_EMPRESA = re.compile(r"^(nossa\s+)?empresa$|^company$", re.I)


def _norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _primeiro(regras, texto, padrao="unspecified"):
    for rx, valor in regras:
        if re.search(rx, texto, re.I):
            return valor
    return padrao


def _secoes(body):
    """Divide o corpo em secoes '## Titulo' / '### Titulo' (emojis ignorados)."""
    out = []
    for m in re.finditer(r"^#{2,4}\s+(.+?)\s*$\n(.*?)(?=^#{2,4}\s|\Z)", body, re.M | re.S):
        titulo = re.sub(r"[^\w\s/()-]", "", m.group(1)).strip()
        texto = m.group(2).strip()
        if texto and texto != "_No response_" and texto.lower() != "none":
            out.append((titulo, texto))
    return out


def _limpar(txt):
    txt = re.sub(r"<!--.*?-->", "", txt, flags=re.S)
    txt = re.sub(r"```\w*", "", txt)
    txt = re.sub(r"\*\*(.+?)\*\*", r"\1", txt)
    txt = re.sub(r"^\s*-\s*\n\s*", "- ", txt, flags=re.M)  # "- \n**item**" (mural da HUNT IT)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


RX_LOCAL = re.compile(r"remot|presencial|h[ií]brid|\bclt\b|\bpj\b|\d+%|^\d+$|^brasil|full time|equity|^[A-Z]{2}$|/[A-Z]{2}\b|, [A-Z]{2}$", re.I)
RX_PAPEL = re.compile(r"desenvolv|developer|engineer|engenheir|analista|programador|\bdev\b|arquitet|architect|"
                      r"cientista|scientist|tech lead|devops|\bsre\b|\bqa\b|especialista|consultor|gerente|"
                      r"coordenador|est[aá]gi|full[ -]?stack|back[ -]?end|front[ -]?end", re.I)
RX_EMOJI = re.compile(r"[🀀-🫿☀-➿️]")


def _titulo_limpo(titulo):
    t = RX_EMOJI.sub("", titulo)
    t = re.sub(r"\s*[—–-]\s*HUNT IT\s*$", "", t)
    t = re.sub(r"\s*[-–—|]\s*(100%\s*)?(remot[oa]|presencial|h[ií]brido)\b.*$", "", t, flags=re.I)
    t = re.sub(r"^\s*(100%\s*)?(remot[oa]|presencial|h[ií]brido)\s*[-–—:|]\s*", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" |-–—")


def _empresa_cargo(titulo, secoes, repo):
    t = _titulo_limpo(titulo)
    m = re.match(r"^\[([^\]]+)\]\s*(.*)$", t)
    if m and RX_TECH.search(m.group(1)) and not RX_LOCAL.search(m.group(1)):
        # padrao DevOps-Brasil: "[Cargo] Empresa - Local"
        return m.group(2).split(" - ")[0].strip() or "Não informada", m.group(1).strip()
    if m:
        t = m.group(2)  # "[Remoto] ..." / "[Sao Paulo] ..."
    t = re.sub(r"\s*\[(remot|presencial|h[ií]brid)[^\]]*\]", "", t, flags=re.I).strip()

    def ok(nome):
        nome = nome.strip(" -–—|.")
        if nome.lower().startswith("confidencial"):
            return "Confidencial"
        return (nome if 1 < len(nome) <= 40 and nome[:1].isupper() and not RX_LOCAL.search(nome)
                and "(" not in nome and ")" not in nome and not RX_PAPEL.search(nome) else None)

    regras = [
        r"^(?P<c>.+?)\s*\|\s*(?P<e>[^|]+)$",              # "Cargo | Empresa"
        r"^(?P<c>.+?)\s*@\s*(?P<e>.+)$",                   # "Cargo @ Empresa"
        r"^(?P<c>.+?)\s+\[(?P<e>[^\]]+)\]$",                # "Cargo [Empresa]"
        r"^(?P<c>.+?)\s+(?:na|no)\s+(?P<e>[A-Z0-9].{0,38})$",  # "Cargo na Empresa"
        r"^(?P<c>.+?)\s[-–—]\s+(?P<e>[^-–—]+)$",           # "Cargo - Empresa"
    ]
    for rx in regras:
        mm = re.match(rx, t)
        if mm and ok(mm.group("e")) and not re.fullmatch(r".*\b(s[eê]nior|pleno|j[uú]nior)\b.*", mm.group("e"), re.I):
            if not (rx.endswith("[^-–—]+)$") and RX_PAPEL.search(mm.group("e"))):
                return ok(mm.group("e")), mm.group("c").strip(" -–—|")
    mm = re.match(r"^(?P<e>[^-–—]+?)\s[-–—]\s+(?P<c>.+)$", t)  # "Empresa - Cargo"
    if mm and not RX_PAPEL.search(mm.group("e")) and RX_TECH.search(mm.group("c")) and ok(mm.group("e")):
        return ok(mm.group("e")), mm.group("c")
    for tit, texto in secoes:
        if SECAO_EMPRESA.search(tit):
            nome = texto.splitlines()[0].strip()
            if nome.lower().startswith("confidencial"):
                return "Confidencial", t
            if len(nome) <= 40 and not re.search(r"overview|sobre|somos", nome, re.I):
                return nome, t
    if "huntit" in repo.lower():
        return "HUNT IT", t
    return "Não informada", t


def _link(body):
    for u in re.findall(r"https?://[^\s)>\]\"']+", body):
        if "github.com" not in u and "githubusercontent" not in u:
            return u.rstrip(".,;")
    return ""


def converter(issue, repo):
    area_pad, regiao, local_pad = FONTES[repo]
    titulo, body = issue["title"], _limpar(issue.get("body") or "")
    labels = [l["name"] for l in issue["labels"]]
    lab = " | ".join(labels)
    secoes = _secoes(body)
    sec = {t: x for t, x in secoes}

    empresa, cargo = _empresa_cargo(titulo, secoes, repo)

    campos = {"resp": [], "req": [], "salario": [], "cond": []}
    for t, texto in secoes:
        if SECAO_EMPRESA.search(t):
            continue
        campo = _primeiro(SECAO_CAMPO, t, None)
        if campo:
            campos[campo].append(texto if campo == "resp" else f"{t}: {texto}" if campo == "cond" else texto)
    if not secoes:  # corpo livre: tudo vira descricao
        campos["resp"].append(body)

    meta = " | ".join([titulo, lab] + [x for t, x in secoes if re.search(r"n[ií]vel|senior|modalidade|modelo|"
                                                                          r"contrata|regime|local", t, re.I)])
    nivel = _primeiro(NIVEL_LABEL, cargo)
    if nivel == "unspecified":
        nivel = _primeiro(NIVEL_LABEL, lab)
    if nivel == "unspecified":
        nivel = _primeiro(NIVEL_LABEL, meta)
    work = _primeiro(WORK_LABEL, lab + " | " + titulo)
    if work == "unspecified":
        work = _primeiro(WORK_LABEL, meta)
    tipo = _primeiro(TIPO_LABEL, meta)

    area = _primeiro(AREA_TITULO, cargo, area_pad)
    if "Sylision" in repo and area == "unspecified":
        area = _primeiro(AREA_TITULO, body[:600])

    local = local_pad
    for t, x in secoes:
        if re.search(r"^local|localiza", t, re.I) and len(x) <= 80:
            local = x.splitlines()[0]
            break
    else:
        m = re.match(r"^\s*\[([^\]]+)\]", titulo)
        if m and not re.search(r"engineer|desenvolv|developer|devops|analista|engenheir", m.group(1), re.I):
            local = m.group(1).strip()
    if re.fullmatch(r"remot[oa]|remote", local.strip(), re.I):
        local = local_pad
    if re.search(r"portugal|lisboa|porto\b", local, re.I):
        regiao = "europe"

    texto_tech = cargo + "\n" + body + "\n" + lab
    techs_t = [n for rx, n in TECH_RE if rx.search(cargo)]
    techs = techs_t + [n for rx, n in TECH_RE if rx.search(texto_tech) and n not in techs_t]

    return {
        "n": issue["number"], "fonte": repo, "empresa": empresa, "cargo": cargo, "local": local,
        "area": area, "nivel": nivel, "work": work, "regiao": regiao, "tipo": tipo, "techs": techs,
        "url": issue["html_url"], "data": issue["created_at"][:10],
        "resp": "\n\n".join(campos["resp"]), "req": "\n\n".join(campos["req"]),
        "salario": "\n\n".join(campos["salario"]), "cond": "\n\n".join(campos["cond"]),
        "link": _link(body),
    }


def e_tecnologia(issue):
    t = _titulo_limpo(issue["title"])
    if RX_FORA.search(t):
        return False
    return bool(RX_TECH.search(t))


def chaves(v):
    """Chaves para detectar a mesma vaga publicada em mais de um lugar."""
    ks = {"c:" + _norm(v["empresa"]) + "|" + _norm(v["cargo"])}
    if v["empresa"] in ("Não informada", "?"):
        ks = {"c:" + _norm(v["cargo"]) + "|" + _norm(v.get("local", ""))}
    link = v.get("link") or ""
    if link.startswith("http"):
        ks.add("l:" + re.sub(r"[?#].*$", "", link).rstrip("/").lower())
    return ks


def coletar(vagas_existentes):
    """Baixa os murais extras e devolve so as vagas de tecnologia novas (sem repeticao)."""
    vistas = set()
    for v in vagas_existentes:
        vistas |= chaves(v)
    novas, por_fonte = [], {}
    for repo in FONTES:
        try:
            issues = fetch_remote_issues(labels=None, repo=repo)
        except SystemExit as e:  # um mural fora do ar nao derruba a atualizacao
            print(f"  {repo}: ignorado ({e})")
            continue
        n = 0
        # mais antigas primeiro: a publicacao original fica, as repostagens saem
        for i in sorted(issues, key=lambda i: i["created_at"]):
            if i["created_at"][:10] < DESDE or not e_tecnologia(i):
                continue
            v = converter(i, repo)
            ks = chaves(v)
            if ks & vistas:
                continue
            vistas |= ks
            novas.append(v)
            n += 1
        por_fonte[repo] = n
    print("Murais extras:", ", ".join(f"{r} {n}" for r, n in por_fonte.items() if n) or "nenhuma vaga")

    # Quadros de vagas da web (fontes_web.py), tambem sem repetidas
    from fontes_web import baixar
    web = 0
    for v in sorted(baixar(), key=lambda v: v["data"]):
        if RX_FORA.search(v["cargo"]):
            continue
        ks = chaves(v)
        if ks & vistas:
            continue
        vistas |= ks
        novas.append(v)
        web += 1
    print(f"Fontes web: {web} vagas novas apos remover repetidas.")
    return novas
