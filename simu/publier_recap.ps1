# Publie le récap des simulations sur GitHub (simu/recap seulement), pour lecture PC éteint.
# Tâche planifiée « pokemon-bdd recap », toutes les heures. Aucun secret, aucune donnée perso.
$ErrorActionPreference = "Continue"
$racine = "D:\Github\pokemon-bdd"
$journal = Join-Path $racine ("data\logs\recap_" + (Get-Date -Format "yyyy-MM-dd") + ".log")
$env:PYTHONIOENCODING = "utf-8"
Set-Location $racine

function Ecrire($t) { Add-Content -Path $journal -Value ("{0}  {1}" -f (Get-Date -Format "HH:mm:ss"), $t) -Encoding UTF8 }

# 1. Récap à jour
Push-Location (Join-Path $racine "simu")
py -u recap.py 2>&1 | ForEach-Object { Ecrire $_ }
Pop-Location

# 2. Commit + push de simu/recap uniquement, si changement
git add -- simu/recap 2>&1 | Out-Null
git diff --cached --quiet -- simu/recap
if ($LASTEXITCODE -eq 0) { Ecrire "rien de neuf"; exit 0 }
git commit -m "simu: récap $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -- simu/recap 2>&1 | ForEach-Object { Ecrire $_ }
git push 2>&1 | ForEach-Object { Ecrire $_ }
if ($LASTEXITCODE -ne 0) { Ecrire "ÉCHEC du push" } else { Ecrire "récap publié" }
