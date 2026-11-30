# Optimiseur large pour la nuit : Wimessir Contrôle (Lippoutou) puis Choco Serena Casque brut
$simu = "D:\Github\pokemon-bdd\simu"
$log  = "D:\Github\pokemon-bdd\data\logs\optim_nuit.log"
$env:PYTHONIOENCODING = "utf-8"
Set-Location $simu
"=== DÉBUT $(Get-Date)" | Out-File $log -Encoding utf8
foreach ($l in "wimessir__controle_lippoutou", "chochodile__choco_serena_casque") {
    py -u optimiser_large.py $l --max-heures 4 2>&1 | Tee-Object -FilePath $log -Append
}
"=== FIN $(Get-Date)" | Out-File $log -Append -Encoding utf8
