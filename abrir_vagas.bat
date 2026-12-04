@echo off
rem Atualiza as vagas e abre a interface no Google Chrome.
cd /d "%~dp0"
echo Atualizando vagas do GitHub...
python atualizar_dados.py
if errorlevel 1 echo Nao foi possivel atualizar; abrindo com os dados anteriores.
rem "start chrome" usa o registro do Windows; se o Chrome nao estiver instalado, abre no navegador padrao.
start "" chrome "%~dp0vagas.html" || start "" "%~dp0vagas.html"
