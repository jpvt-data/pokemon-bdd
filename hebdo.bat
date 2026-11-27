@echo off
rem pokemon-bdd : passage hebdomadaire (tache planifiee Windows)
rem 1. pipeline (cartes, images, logos, tournois, export)  2. mise a jour du moteur deckgym
rem Journaux : data\logs\pipeline_AAAA-MM-JJ.log et data\logs\moteur_AAAA-MM-JJ.log
cd /d "%~dp0"
call "%~dp0lancer_pipeline.bat"
set CODE_PIPELINE=%errorlevel%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0simu\maj_moteur.ps1"
set CODE_MOTEUR=%errorlevel%
if not "%CODE_PIPELINE%"=="0" exit /b %CODE_PIPELINE%
exit /b %CODE_MOTEUR%
