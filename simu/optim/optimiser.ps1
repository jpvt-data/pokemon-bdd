# Optimiseur deckgym pour Choco Serena (test A : 1 place, test B : 3 places)
$ErrorActionPreference = "Continue"
$racine = "D:\Github\pokemon-bdd"
$moteur = "D:\Github\deckgym-core\target\release\deckgym.exe"
$opt = Join-Path $racine "simu\optim"
$adv = Join-Path $opt "adv"
New-Item -ItemType Directory -Force -Path $adv | Out-Null
# 8 decks les plus joués de la méta (63 % des parts)
foreach ($d in "dracaufeu_entei","suicune_glaivodo","hoopa_absol","noctali_trioxhydre","apireine_caratroc","lucario_lucario","altaria_amphinobi","altaria_mentali") {
  Copy-Item (Join-Path $racine "simu\decks\meta\$d.txt") $adv -Force
}
$coeurs = [Math]::Max(1, [int]([Environment]::ProcessorCount / 2))
$log = Join-Path $racine "data\logs\optim_choco.log"
"=== TEST A $(Get-Date)" | Out-File $log -Encoding utf8
& $moteur optimize (Join-Path $opt "choco_sans_grotte.txt") "B4 155,A4a 010,P-A 001,C1 120,A4b 320,A2 148" $adv --num 300 --players e,e -p -j $coeurs 2>&1 | Where-Object { $_ -match "win percentage|Best|Valid comb|Error|panic" } | Tee-Object -FilePath $log -Append
"=== TEST B $(Get-Date)" | Out-File $log -Append -Encoding utf8
& $moteur optimize (Join-Path $opt "choco_sans_grotte_fortifiants.txt") "B4 155,B4b 203,B4b 203,A4a 010,P-A 001,C1 120,C1 120,A4b 320,A2 148" $adv --num 200 --players e,e -p -j $coeurs 2>&1 | Where-Object { $_ -match "win percentage|Best|Valid comb|Error|panic" } | Tee-Object -FilePath $log -Append
"=== FIN $(Get-Date)" | Out-File $log -Append -Encoding utf8
