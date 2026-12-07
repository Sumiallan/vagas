#!/usr/bin/env python3
"""
Vagas de tecnologia de quadros de vagas remotas na web (APIs/feeds publicos):
Remotive, Remote OK, Himalayas, Jobicy, We Work Remotely, Gupy, ProgramaThor,
Get on Board, Remotar, Coodesh e paginas de vagas de empresas (Greenhouse, Lever, Ashby).

Mesmo padrao do velrino/jobs: so tecnologia, remotas, elegiveis para quem esta
no Brasil (Brasil, America Latina ou mundo todo) e publicadas a partir de 2026.
Cada vaga aponta para a pagina original e cita a fonte, como os termos das APIs pedem.

As APIs pedem poucas consultas por dia (Remotive: no maximo 4), entao o resultado
fica em fontes_web_cache.json e so e baixado de novo a cada HORAS_CACHE horas.
"""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from fontes_extras import AREA_TITULO, DESDE, NIVEL_LABEL, RX_FORA, RX_TECH, _primeiro
from vagas import TECH_RE

CACHE = "fontes_web_cache.json"
HORAS_CACHE = 6
UA = {"User-Agent": "Mozilla/5.0 (compatible; vagas-script)"}
HIMALAYAS_PAGINAS = 25  # 20 vagas por pagina

# Regiao elegivel -> regiao da interface (None = fora do padrao, ex.: "USA Only")
REGIOES = [
    (r"brazil|brasil", "brazil"),
    (r"latam|latin america|south america|americas", "latam"),
    (r"worldwide|anywhere|global|^$", "worldwide"),
]


def _get(url, as_json=True, tentativas=4):
    """GET com novas tentativas em 429/5xx, respeitando o Retry-After do site."""
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                dados = r.read()
            return json.loads(dados) if as_json else dados
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or n == tentativas - 1:
                raise
            espera = e.headers.get("Retry-After", "")
            time.sleep(min(int(espera), 120) if espera.isdigit() else 10 * 3 ** n)
        except (OSError, urllib.error.URLError):
            if n == tentativas - 1:
                raise
            time.sleep(5)


def _texto(h, limite=2500):
    """HTML -> texto simples com quebras de linha."""
    h = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", h or "")
    h = re.sub(r"(?i)<li[^>]*>", "- ", h)
    t = html.unescape(re.sub(r"<[^>]+>", "", h))
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    return t[:limite] + ("…" if len(t) > limite else "")


def _regiao(local):
    for rx, r in REGIOES:
        if re.search(rx, (local or "").strip(), re.I):
            return r
    return None


def _vaga(fonte, titulo, empresa, url, data, local, desc, tipo="", nivel_txt="", tags=(), salario="",
          work="remote", regiao=None):
    """regiao=None: deduz pelo local e descarta vagas fora do Brasil/LATAM/mundo (sites gringos)."""
    if data < DESDE or RX_FORA.search(titulo) or not RX_TECH.search(titulo):
        return None
    regiao = regiao or _regiao(local)
    if not regiao:
        return None
    tags_txt = " ".join(tags)
    nivel = _primeiro(NIVEL_LABEL, titulo)
    if nivel == "unspecified":
        nivel = _primeiro(NIVEL_LABEL, nivel_txt)
    techs_t = [n for rx, n in TECH_RE if rx.search(titulo)]
    corpo = desc + " " + tags_txt
    techs = techs_t + [n for rx, n in TECH_RE if rx.search(corpo) and n not in techs_t]
    tipo_l = (tipo or "").lower().replace("_", "-").replace(" ", "-")
    tipo = {"full-time": "full-time", "part-time": "part-time", "contract": "contract", "contractor": "contract",
            "freelance": "contract", "internship": "internship", "intern": "internship", "clt": "clt",
            "pj": "contract", "estágio": "internship", "apprenticeship": "apprenticeship"}.get(tipo_l, "unspecified")
    rotulo_work = {"remote": "remota", "hybrid": "híbrida", "on-site": "presencial"}.get(work, "")
    return {
        "n": 0, "fonte": fonte, "empresa": (empresa or "Não informada").strip(), "cargo": titulo.strip(),
        "local": (local or "Mundo todo").strip()[:60], "area": _primeiro(AREA_TITULO, titulo, "engineering"),
        "nivel": nivel, "work": work, "regiao": regiao, "tipo": tipo, "techs": techs,
        "url": url, "data": data, "resp": desc, "req": "", "salario": salario,
        "cond": f"Vaga {rotulo_work} publicada em {fonte}. Local: {local or 'mundo todo'}.".replace("Vaga  ", "Vaga "),
        "link": url,
    }


# ---------------- fontes ----------------

def remotive():
    out = []
    for cat in ("software-dev", "devops", "data", "qa"):
        for j in _get(f"https://remotive.com/api/remote-jobs?category={cat}")["jobs"]:
            out.append(_vaga("Remotive", j["title"], j["company_name"], j["url"], j["publication_date"][:10],
                             j["candidate_required_location"], _texto(j["description"]), j["job_type"],
                             tags=j.get("tags") or [], salario=j.get("salary") or ""))
    return out


def remoteok():
    out = []
    for j in _get("https://remoteok.com/api")[1:]:  # o 1o item e o aviso legal
        sal = ""
        if int(j.get("salary_min") or 0):
            sal = f"US$ {int(j['salary_min']):,} – {int(j['salary_max']):,} / ano".replace(",", ".")
        out.append(_vaga("Remote OK", j["position"], j["company"], j["url"], j["date"][:10], j.get("location", ""),
                         _texto(j.get("description", "")), tags=j.get("tags") or [], salario=sal))
    return out


def himalayas():
    out = []
    for p in range(1, HIMALAYAS_PAGINAS + 1):
        d = _get(f"https://himalayas.app/jobs/api/search?country=Brazil&page={p}")
        for j in d["jobs"]:
            cats = " ".join((j.get("parentCategories") or []) + (j.get("categories") or []))
            if not re.search(r"developer|engineer|data|devops|it|security|qa|software", cats, re.I):
                continue
            local = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
            data = datetime.fromtimestamp(int(j["pubDate"]), timezone.utc).strftime("%Y-%m-%d")
            sal = ""
            if j.get("minSalary"):
                sal = f"{j.get('currency') or ''} {j['minSalary']:,} – {j.get('maxSalary') or '?'} / {j.get('salaryPeriod')}"
            out.append(_vaga("Himalayas", j["title"], j["companyName"], j["guid"], data, local,
                             _texto(j.get("description", "")), j.get("employmentType", ""),
                             " ".join(j.get("seniority") or []), j.get("categories") or [], sal))
        if len(d["jobs"]) < 20:
            break
        time.sleep(1)
    return out


def jobicy():
    out = []
    for geo in ("brazil", "latam", "anywhere"):
        for ind in ("dev", "data-science", "engineering", "technical-support"):
            try:
                d = _get(f"https://jobicy.com/api/v2/remote-jobs?count=100&geo={geo}&industry={ind}")
            except urllib.error.HTTPError:
                continue
            for j in d.get("jobs", []):
                sal = ""
                if j.get("annualSalaryMin"):
                    sal = f"{j.get('salaryCurrency', '')} {j['annualSalaryMin']} – {j.get('annualSalaryMax', '?')} / ano"
                out.append(_vaga("Jobicy", html.unescape(j["jobTitle"]), html.unescape(j["companyName"]), j["url"],
                                 j["pubDate"][:10], j.get("jobGeo", ""), _texto(j.get("jobDescription", "")),
                                 (j.get("jobType") or [""])[0], j.get("jobLevel", ""), j.get("jobIndustry") or [], sal))
    return out


def weworkremotely():
    out = []
    for cat in ("remote-programming-jobs", "remote-full-stack-programming-jobs", "remote-back-end-programming-jobs",
                "remote-front-end-programming-jobs", "remote-devops-sysadmin-jobs"):
        raiz = ET.fromstring(_get(f"https://weworkremotely.com/categories/{cat}.rss", as_json=False))
        for it in raiz.findall(".//item"):
            empresa, _, titulo = (it.findtext("title") or "").partition(": ")
            data = parsedate_to_datetime(it.findtext("pubDate")).strftime("%Y-%m-%d")
            regiao = (it.findtext("region") or "").replace("Anywhere in the World", "Worldwide")
            out.append(_vaga("We Work Remotely", titulo or empresa, empresa if titulo else "", it.findtext("guid"),
                             data, regiao, _texto(it.findtext("description") or "")))
    return out


# Gupy: API publica usada pelo portal.gupy.io (busca por termo, 100 por pagina)
GUPY_TERMOS = [
    "desenvolvedor", "developer", "programador", "engenheiro de software", "software engineer",
    "engenheiro de dados", "data engineer", "analista de dados", "cientista de dados", "data scientist",
    "devops", "sre", "cloud", "front-end", "back-end", "full stack", "mobile", "android", "ios",
    "qa", "analista de testes", "tech lead", "arquiteto de software", "arquiteto de solu",
    "segurança da informação", "cyber", "machine learning", "inteligência artificial",
    "analista de sistemas", "suporte de ti", "infraestrutura de ti", "dba", "power bi", "sap", "salesforce",
]
GUPY_TIPO = {"vacancy_type_effective": "clt", "vacancy_legal_entity": "pj", "vacancy_type_internship": "estágio",
             "vacancy_type_apprentice": "apprenticeship"}
RX_SLOGAN = re.compile(r"#|venha|vem |fa[cç]a parte|trabalhe|carreira|vagas|oportunidade|junte|time |somos|"
                       r"[\U0001F000-\U0001FAFF☀-➿]", re.I)


def _gupy_empresa(j):
    nome = (j.get("careerPageName") or "").strip()
    if nome.lower().startswith("confi"):
        return "Confidencial"
    if nome and len(nome) <= 40 and not RX_SLOGAN.search(nome):
        return nome
    sub = re.match(r"https?://([^.]+)\.gupy\.io", j.get("jobUrl") or "")
    return sub.group(1).replace("-", " ").title() if sub else "Não informada"


def gupy():
    out, vistos = [], set()
    hoje = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for termo in GUPY_TERMOS:
        for offset in range(0, 1000, 100):
            q = urllib.parse.urlencode({"jobName": termo, "limit": 100, "offset": offset})
            d = _get(f"https://portal.gupy.io/api/job-search/jobs?{q}")["data"]
            for j in d:
                if j["id"] in vistos or j.get("type") == "vacancy_type_talent_pool":
                    continue
                vistos.add(j["id"])
                if (j.get("applicationDeadline") or "9999")[:10] < hoje:
                    continue
                work = {"remote": "remote", "hybrid": "hybrid", "on-site": "on-site"}.get(j.get("workplaceType"),
                                                                                        "unspecified")
                local = ", ".join(x for x in (j.get("city"), j.get("state")) if x) or "Brasil"
                if work == "remote":
                    local = "Brasil (remoto)" if local == "Brasil" else local
                url = re.sub(r"\?.*$", "", j["jobUrl"])
                out.append(_vaga("Gupy", j["name"], _gupy_empresa(j), url, j["publishedDate"][:10], local,
                                 _texto(j.get("description", "")), GUPY_TIPO.get(j.get("type"), ""),
                                 work=work, regiao="brazil"))
            if len(d) < 100:
                break
            time.sleep(1)
    return out


def programathor():
    """ProgramaThor nao tem API: le a listagem e o JSON-LD (JobPosting) de cada vaga."""
    base, out = "https://programathor.com.br", []
    for pagina in range(1, 30):
        h = _get(f"{base}/jobs" + (f"/page/{pagina}" if pagina > 1 else ""), as_json=False).decode("utf-8")
        cards = re.findall(r'<a href="(/jobs/\d+[^"]*)">(.*?)</a>\s*</div>', h, re.S)
        if not cards:
            break
        for href, bloco in cards:
            if "Vencida" in bloco or "Expirada" in bloco:
                continue
            spans = dict(re.findall(r"<i class='[^']*fa-([\w-]+)'></i>([^<]*)</span>", bloco))
            tags = [html.unescape(t) for t in re.findall(r"class='tag-list[^']*'>([^<]+)<", bloco)]
            try:
                dh = _get(base + href, as_json=False).decode("utf-8")
            except (OSError, urllib.error.URLError):
                continue  # pula so essa vaga
            jp = None
            for m in re.finditer(r'application/ld\+json">(.*?)</script>', dh, re.S):
                try:
                    obj = json.loads(m.group(1))
                except ValueError:
                    continue
                if obj.get("@type") == "JobPosting":
                    jp = obj
            if not jp:
                continue
            local = html.unescape(spans.get("map-marker-alt", "")).strip() or "Brasil"
            work = ("remote" if jp.get("jobLocationType") == "TELECOMMUTE" or re.search(r"remot", local, re.I)
                    else "hybrid" if re.search(r"h[ií]brid", bloco, re.I) else "on-site")
            sal = re.search(r"Sal[aá]rio:\s*([^<]+)<", dh)
            sal = html.unescape(sal.group(1)).strip() if sal else ""
            out.append(_vaga("ProgramaThor", html.unescape(jp["title"]), jp.get("hiringOrganization", {}).get("name"),
                             base + href, jp.get("datePosted", "")[:10], local, _texto(jp.get("description", "")),
                             html.unescape(spans.get("file-alt", "")).strip(), html.unescape(spans.get("chart-bar", "")),
                             tags, "" if "especificado" in sal.lower() else sal, work=work, regiao="brazil"))
            time.sleep(2)  # site pequeno: devagar para nao levar 429
    return out


def _data_ts(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d")


# Get on Board: API publica (robots.txt libera "search"). So vagas 100% remotas sem restricao de pais
# ("fully_remote"); "remote_local" e remoto so dentro do pais da vaga (quase sempre Chile).
GOB_CATEGORIAS = ("programming", "sysadmin-devops-qa", "data-science-analytics", "mobile-developer", "cybersecurity")
GOB_NIVEL = {"1": "júnior", "2": "júnior", "3": "pleno", "4": "sênior", "5": "especialista"}
GOB_TIPO = {"1": "full-time", "2": "part-time", "3": "freelance", "4": "internship"}


def getonbrd():
    out = []
    for cat in GOB_CATEGORIAS:
        for p in range(1, 50):
            d = _get(f"https://www.getonbrd.com/api/v0/categories/{cat}/jobs?per_page=100&page={p}"
                     "&expand=%5B%22company%22%5D")
            for j in d["data"]:
                a = j["attributes"]
                if a.get("remote_modality") != "fully_remote":
                    continue
                desc = _texto("".join(a.get(k) or "" for k in ("functions", "description", "desirable")))
                sal = f"US$ {a['min_salary']} – {a['max_salary']} / mês" if a.get("min_salary") else ""
                empresa = ((a.get("company") or {}).get("data") or {}).get("attributes", {}).get("name")
                out.append(_vaga("Get on Board", a["title"], empresa, j["links"]["public_url"],
                                 _data_ts(a["published_at"]), a.get("remote_zone") or "América Latina (remoto)", desc,
                                 GOB_TIPO.get(str(a["modality"]["data"]["id"]), ""),
                                 GOB_NIVEL.get(str((a.get("seniority") or {}).get("data", {}).get("id")), ""),
                                 regiao="latam"))
            if p >= d["meta"]["total_pages"]:
                break
            time.sleep(1)
    return out


# Paginas de vagas de empresas brasileiras de tecnologia nos sistemas de recrutamento Greenhouse,
# Lever e Ashby (APIs publicas de "job board"). Entram vagas no Brasil (remotas, hibridas ou
# presenciais, como na Gupy) e vagas remotas abertas para America Latina ou mundo todo.
EMPRESAS_ATS = [
    ("greenhouse", "quintoandar", "QuintoAndar"), ("greenhouse", "stone", "Stone"),
    ("greenhouse", "wildlifestudios", "Wildlife Studios"), ("greenhouse", "ebanx", "EBANX"),
    ("greenhouse", "vtex", "VTEX"), ("greenhouse", "c6bank", "C6 Bank"), ("greenhouse", "inter", "Inter"),
    ("greenhouse", "rdstation", "RD Station"), ("greenhouse", "gympass", "Wellhub (Gympass)"),
    ("greenhouse", "jusbrasil", "Jusbrasil"), ("greenhouse", "xpinc", "XP Inc."),
    ("greenhouse", "btgpactual", "BTG Pactual"), ("greenhouse", "clara", "Clara"),
    ("lever", "neon", "Neon"), ("lever", "flashapp", "Flash"), ("lever", "swile", "Swile"),
    ("lever", "ciandt", "CI&T"), ("ashby", "nubank", "Nubank"),
]
RX_BR = re.compile(r"brazil|brasil|\bbr\b|s[aã]o paulo|rio de janeiro|belo horizonte|curitiba|florian[oó]polis|"
                   r"porto alegre|recife|campinas|salvador|bras[ií]lia|fortaleza|goi[aâ]nia|nova lima|joinville|"
                   r"\bremot[oa]\b|[,/-]\s*(sp|rj|mg|pr|sc|rs|pe|ba|df|ce|go|es)\b", re.I)
RX_LATAM = re.compile(r"latam|latin america|am[eé]rica latina|south america|americas", re.I)
RX_MUNDO = re.compile(r"anywhere|worldwide|global|mundo", re.I)
WORK_ATS = {"remote": "remote", "hybrid": "hybrid", "onsite": "on-site", "on-site": "on-site"}


def _ats_vaga(fonte, empresa, titulo, url, data, local, desc, tipo="", work_api="", pais=""):
    # tira o nome da empresa do comeco do cargo ("Grupo QuintoAndar | Analista ...")
    titulo = re.sub(rf"^\s*(grupo\s+)?{re.escape(empresa)}\s*[|:-]\s*", "", titulo, flags=re.I)
    texto = f"{local} {titulo}"
    work = WORK_ATS.get((work_api or "").lower().replace("_", "")) or _primeiro(
        [(r"remot|remote|home\s*office|anywhere", "remote"), (r"h[ií]brid|hybrid", "hybrid"),
         (r"presencial|on[\s-]?site", "on-site")], texto)
    if RX_BR.search(local) or pais.lower() in ("br", "brazil", "brasil"):
        regiao = "brazil"
    elif work == "remote" and RX_LATAM.search(local):
        regiao = "latam"
    elif work == "remote" and RX_MUNDO.search(local):
        regiao = "worldwide"
    else:
        return None  # vaga presencial/hibrida fora do Brasil ou remota so para outro pais
    return _vaga(fonte, titulo, empresa, url, data, local, desc, tipo, work=work, regiao=regiao)


def greenhouse(slug, empresa):
    out = []
    for j in _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")["jobs"]:
        data = (j.get("first_published") or j.get("updated_at") or "")[:10]
        out.append(_ats_vaga("Greenhouse", empresa, j["title"], j["absolute_url"], data,
                             (j.get("location") or {}).get("name", ""), _texto(html.unescape(j.get("content") or ""))))
    return out


def lever(slug, empresa):
    out = []
    for j in _get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        cat = j.get("categories") or {}
        out.append(_ats_vaga("Lever", empresa, j["text"], j["hostedUrl"], _data_ts(j["createdAt"] / 1000),
                             cat.get("location") or "", _texto(j.get("description") or "") or
                             (j.get("descriptionPlain") or "")[:2500], cat.get("commitment") or "",
                             j.get("workplaceType") or "", j.get("country") or ""))
    return out


def ashby(slug, empresa):
    out = []
    for j in _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")["jobs"]:
        if not j.get("isListed", True):
            continue
        pais = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
        tipo = {"FullTime": "full-time", "PartTime": "part-time", "Intern": "internship",
                "Contract": "contract"}.get(j.get("employmentType"), "")
        out.append(_ats_vaga("Ashby", empresa, j["title"], j["jobUrl"], j["publishedAt"][:10], j.get("location") or "",
                             _texto(j.get("descriptionHtml") or ""), tipo, j.get("workplaceType") or "", pais))
    return out


def empresas_ats():
    out = []
    for ats, slug, empresa in EMPRESAS_ATS:
        try:
            out += {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}[ats](slug, empresa)
        except Exception as e:  # uma empresa fora do ar nao derruba as outras
            print(f"  {ats}/{slug}: falhou ({e})", file=sys.stderr)
        time.sleep(1)
    return out


# Remotar: so vagas 100% remotas, para quem esta no Brasil. API publica usada pelo proprio site.
RX_REMOTAR_CAT = re.compile(r"program|data|devops|qa|seguran|infra|suporte t|mobile|tecnologia|dados", re.I)


def remotar():
    out, vistos = [], set()
    for p in range(1, 200):
        d = _get(f"https://api.remotar.com.br/jobs?page={p}")
        antigas = 0
        for j in d["data"]:
            data = (j.get("createdAt") or "")[:10]
            if data < DESDE:
                antigas += 1
                continue
            if j["id"] in vistos or j.get("expired") or j.get("active") is False:
                continue
            cats = " ".join((c.get("category") or {}).get("name", "") for c in j.get("jobCategories") or [])
            if not RX_REMOTAR_CAT.search(cats):
                continue
            vistos.add(j["id"])
            tags = [(t.get("tag") or {}).get("name", "") for t in j.get("jobTags") or []]
            internacional = any("internacional" in t.lower() for t in tags)
            s = j.get("jobSalary") or {}
            sal = ""
            if s.get("from"):
                faixa = f"{s['from'] / 100:,.0f}" + (f" – {s['to'] / 100:,.0f}" if s.get("to") not in (None, s["from"]) else "")
                sal = f"{s.get('currency') or 'BRL'} {faixa.replace(',', '.')} / {'mês' if s.get('type') == 'monthly' else s.get('type') or ''}"
            empresa = j.get("companyDisplayName") or (j.get("company") or {}).get("name")
            out.append(_vaga("Remotar", j["title"], empresa, f"https://remotar.com.br/job/{j['id']}", data,
                             "Remoto (vaga internacional)" if internacional else "Brasil (remoto)",
                             _texto(j.get("description") or ""), tags=tags, salario=sal,
                             regiao="latam" if internacional else "brazil"))
        if antigas == len(d["data"]) or p >= d["meta"]["last_page"]:
            break
        time.sleep(1)
    return out


# Coodesh: sem API; le o sitemap de vagas (liberado no robots.txt) e o JSON-LD (JobPosting) de cada vaga.
def coodesh():
    out = []
    mapa = _get("https://coodesh.com/sitemaps/jobs.xml", as_json=False).decode("utf-8")
    for url in re.findall(r"<loc>(https://coodesh\.com/jobs/[^<]+)</loc>", mapa):
        try:
            h = _get(url, as_json=False).decode("utf-8")
        except (OSError, urllib.error.URLError):
            continue
        jp = None
        for m in re.finditer(r'application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
            try:
                obj = json.loads(m.group(1))
            except ValueError:
                continue
            for g in obj.get("@graph", [obj]):
                if g.get("@type") == "JobPosting":
                    jp = g
        time.sleep(2)
        if not jp or (jp.get("validThrough") or "9999")[:10] < datetime.now(timezone.utc).strftime("%Y-%m-%d"):
            continue
        end = (jp.get("jobLocation") or {}).get("address") or {}
        if end.get("addressCountry") not in (None, "", "BR") and jp.get("jobLocationType") != "TELECOMMUTE":
            continue  # presencial fora do Brasil
        local = ", ".join(x for x in (end.get("addressLocality"), end.get("addressRegion")) if x) or "Brasil"
        desc = jp.get("description") or ""
        work = ("remote" if jp.get("jobLocationType") == "TELECOMMUTE" or re.search(r"\bremot", jp["title"], re.I)
                else "hybrid" if re.search(r"h[ií]brid", jp["title"] + desc, re.I) else "on-site")
        v = ((jp.get("baseSalary") or {}).get("value") or {})
        sal = ""
        if v.get("minValue"):
            faixa = f"{v['minValue']:,.0f}" + (f" – {v['maxValue']:,.0f}" if v.get("maxValue") else "")
            sal = f"{jp['baseSalary'].get('currency', 'BRL')} {faixa.replace(',', '.')}"
            sal += " / mês" if v.get("unitText") == "MONTH" else ""
        out.append(_vaga("Coodesh", html.unescape(jp["title"]), (jp.get("hiringOrganization") or {}).get("name"), url,
                         (jp.get("datePosted") or "")[:10], local if work != "remote" else "Brasil (remoto)",
                         _texto(desc), (jp.get("employmentType") or "").replace("_", "-"), salario=sal,
                         work=work, regiao="brazil"))
    return out


FONTES = {"Remotive": remotive, "Remote OK": remoteok, "Himalayas": himalayas,
          "Jobicy": jobicy, "We Work Remotely": weworkremotely, "Gupy": gupy, "ProgramaThor": programathor,
          "Get on Board": getonbrd, "Empresas (Greenhouse/Lever/Ashby)": empresas_ats, "Remotar": remotar,
          "Coodesh": coodesh}

# nome da fonte em FONTES -> valores de "fonte" que ela grava nas vagas
ROTULOS = {"Empresas (Greenhouse/Lever/Ashby)": {"Greenhouse", "Lever", "Ashby"}}


def baixar():
    """Vagas das fontes web (usa o cache se tiver menos de HORAS_CACHE horas)."""
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        # cache novo e com as mesmas fontes (fonte nova na lista -> baixa tudo de novo)
        if time.time() - c["ts"] < HORAS_CACHE * 3600 and c.get("fontes") == list(FONTES):
            print(f"Fontes web: usando cache ({len(c['vagas'])} vagas).")
            return c["vagas"]
    except (OSError, ValueError, KeyError):
        c = None
    vagas, contagem = [], {}
    for nome, fn in FONTES.items():
        try:
            vs = [v for v in fn() if v]
        except Exception as e:  # uma fonte fora do ar nao derruba as outras
            print(f"  {nome}: falhou ({e}); usando o que havia no cache", file=sys.stderr)
            rotulos = ROTULOS.get(nome, {nome})
            vs = [v for v in (c or {}).get("vagas", []) if v["fonte"] in rotulos]
        contagem[nome] = len(vs)
        vagas += vs
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump({"ts": time.time(), "fontes": list(FONTES), "vagas": vagas}, f, ensure_ascii=False)
    print("Fontes web:", ", ".join(f"{k} {n}" for k, n in contagem.items()))
    return vagas
