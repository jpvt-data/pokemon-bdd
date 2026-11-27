@echo off
rem pokemon-bdd v3 : lancement manuel ou par la tâche planifiée Windows
rem Le journal du jour est dans data\logs\pipeline_AAAA-MM-JJ.log
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python pipeline.py %*
) else (
  py -3 pipeline.py %*
)
exit /b %errorlevel%
