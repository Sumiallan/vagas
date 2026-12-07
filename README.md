# Vagas

Interface para filtrar as vagas publicadas em [velrino/jobs](https://github.com/velrino/jobs/issues)
por stack (busca no título e na descrição), senioridade e modalidade (remota, híbrida, presencial).

Além do velrino/jobs, o site junta vagas de tecnologia publicadas a partir de 2026 em outras fontes,
sem repetir a mesma vaga:

- **Murais de vagas no GitHub** (`fontes_extras.py`): backend-br, frontendbr, DevOps-Brasil, dotnetdevbr,
  soujava, rustdevbr, phpdevbr, react-brasil, CocoaHeadsBrasil, datascience-br, backend-pt, Sylision,
  HUNT IT e outros murais de comunidade.
- **Quadros de vagas remotas na web** (`fontes_web.py`): Remotive, Remote OK, Himalayas, Jobicy e
  We Work Remotely, além do Get on Board (tecnologia na América Latina, só vagas 100% remotas sem
  restrição de país) — só vagas remotas abertas a quem está no Brasil, na América Latina ou no mundo todo.
  Cada vaga leva para a página original e cita a fonte. Essas APIs são consultadas no máximo a cada 6 horas.
- **Sites brasileiros** (`fontes_web.py`): Gupy (API pública do portal.gupy.io, buscando por cargos de
  tecnologia), ProgramaThor e Coodesh (dados estruturados de cada vaga) e Remotar (só vagas remotas).
  Entram vagas remotas, híbridas e presenciais no Brasil, como no velrino/jobs.
- **Páginas de vagas de empresas** (`fontes_web.py`, lista `EMPRESAS_ATS`): Nubank, QuintoAndar, Stone,
  C6 Bank, Inter, XP, BTG Pactual, VTEX, EBANX, CI&T, Wellhub e outras, pelas APIs públicas de vagas
  do Greenhouse, Lever e Ashby. Entram as vagas no Brasil e as remotas abertas à América Latina.

**Site:** https://sumiallan.github.io/vagas/

Os dados são atualizados de hora em hora pelo GitHub Actions (`.github/workflows/pages.yml`),
que baixa só as vagas novas ou alteradas desde a última execução.

## Rodar localmente

```bash
python atualizar_dados.py   # gera vagas_data.js (use --completo para ignorar o cache)
python vagas.py             # lista as vagas remotas no terminal / gera .md e .csv
```

Depois abra `vagas.html` no navegador.
