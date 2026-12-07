#!/usr/bin/env python3
"""
Vagas de tecnologia de quadros de vagas remotas na web (APIs/feeds publicos):
Remotive, Remote OK, Himalayas, Jobicy e We Work Remotely.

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


def _get(url, as_json=True):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        dados = r.read()
    return json.loads(dados) if as_json else dados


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


def _vaga(fonte, titulo, empresa, url, data, local, desc, tipo="", nivel_txt="", tags=(), salario=""):
    if data < DESDE or RX_FORA.search(titulo) or not RX_TECH.search(titulo):
        return None
    regiao = _regiao(local)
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
            "freelance": "contract", "internship": "internship", "intern": "internship"}.get(tipo_l, "unspecified")
    return {
        "n": 0, "fonte": fonte, "empresa": (empresa or "Não informada").strip(), "cargo": titulo.strip(),
        "local": (local or "Mundo todo").strip()[:60], "area": _primeiro(AREA_TITULO, titulo, "engineering"),
        "nivel": nivel, "work": "remote", "regiao": regiao, "tipo": tipo, "techs": techs,
        "url": url, "data": data, "resp": desc, "req": "", "salario": salario,
        "cond": f"Vaga remota publicada em {fonte}. Local elegível: {local or 'mundo todo'}.", "link": url,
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


FONTES = {"Remotive": remotive, "Remote OK": remoteok, "Himalayas": himalayas,
          "Jobicy": jobicy, "We Work Remotely": weworkremotely}


def baixar():
    """Vagas das fontes web (usa o cache se tiver menos de HORAS_CACHE horas)."""
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        if time.time() - c["ts"] < HORAS_CACHE * 3600:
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
            vs = [v for v in (c or {}).get("vagas", []) if v["fonte"] == nome]
        contagem[nome] = len(vs)
        vagas += vs
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump({"ts": time.time(), "vagas": vagas}, f, ensure_ascii=False)
    print("Fontes web:", ", ".join(f"{k} {n}" for k, n in contagem.items()))
    return vagas
