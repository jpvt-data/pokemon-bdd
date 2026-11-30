# Complément : les 2 Dresseurs de Wimessir non testés cette nuit (budget atteint).
# Attend la fin de optim_nuit.ps1, puis lance le tri sur Choix de Serena et le Stade.
$simu = "D:\Github\pokemon-bdd\simu"
$log  = "D:\Github\pokemon-bdd\data\logs\optim_nuit.log"
$env:PYTHONIOENCODING = "utf-8"
Set-Location $simu
while (Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*optim_nuit.ps1*' }) { Start-Sleep -Seconds 300 }
py -u optimiser_large.py wimessir__controle_lippoutou --retire "Serena's Choice,Starting Plains" --suffixe _complement --max-heures 3 2>&1 |
    Tee-Object -FilePath "D:\Github\pokemon-bdd\data\logs\optim_complement.log"
