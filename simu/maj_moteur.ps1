# Mise à jour hebdomadaire du moteur deckgym-core, avec contrôles et retour arrière.
# Journal : data\logs\moteur_AAAA-MM-JJ.log (sortie détaillée de cargo : moteur_..._detail.log)
param([string]$Moteur = "D:\Github\deckgym-core")

$simu    = Split-Path -Parent $MyInvocation.MyCommand.Path
$logs    = Join-Path (Split-Path -Parent $simu) "data\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$jour    = Get-Date -Format "yyyy-MM-dd"
$journal = Join-Path $logs "moteur_$jour.log"
$detail  = Join-Path $logs "moteur_${jour}_detail.log"
$decks   = Join-Path $simu "decks"

function Ecrire($m) { $l = "$(Get-Date -Format HH:mm:ss)  $m"; Write-Output $l; Add-Content -Path $journal -Value $l -Encoding UTF8 }
# Lance une commande via cmd pour ranger toute la sortie (stdout + stderr) dans le journal détaillé
function Lancer($cmd) { cmd /c "$cmd >> `"$detail`" 2>&1"; return $LASTEXITCODE }

# Cargo introuvable (tâche planifiée) : on ajoute son dossier habituel
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path" }

Set-Location $Moteur
$avant = (git rev-parse HEAD).Trim()
Ecrire "Moteur actuel : $($avant.Substring(0,7))"

if ((Lancer "git fetch --quiet origin") -ne 0) { Ecrire "[ÉCHEC] git fetch : pas de réseau ? Moteur inchangé."; exit 1 }
$distant = (git rev-parse "@{u}").Trim()
if ($distant -eq $avant) { Ecrire "Déjà à jour, rien à faire."; exit 0 }

$nb = (git rev-list --count "$avant..$distant").Trim()
Ecrire "Nouvelle version disponible ($nb modification(s)) : $($distant.Substring(0,7))"

function RetourArriere($raison) {
    Ecrire "[ÉCHEC] $raison : retour à $($avant.Substring(0,7))"
    Lancer "git reset --hard $avant" | Out-Null
    Lancer "cargo build --release" | Out-Null
    exit 1
}

if ((Lancer "git pull --ff-only --quiet") -ne 0) { RetourArriere "git pull" }
if ((Lancer "cargo build --release") -ne 0)      { RetourArriere "compilation" }

# Contrôle 1 : cartes non programmées (liste gardée dans simu\cartes_incompletes.txt)
$incompletes = Join-Path $simu "cartes_incompletes.txt"
cmd /c "cargo run --release --quiet --bin card_status -- --incomplete-only > `"$incompletes`" 2>> `"$detail`""
if ($LASTEXITCODE -ne 0) { RetourArriere "card_status" }

# Contrôle 2 : un petit match d'essai sur deux decks connus
$essai = cmd /c "cargo run --release --quiet -- simulate `"$decks\choco_serena.txt`" `"$decks\dracaufeu_entei.txt`" --num 20 --players r,r 2>> `"$detail`""
if ($LASTEXITCODE -ne 0 -or -not ($essai -match "Player 0 won")) { RetourArriere "match d'essai" }

# Trace de la version, reprise dans chaque résultat de simulation
$version = "$((git rev-parse --short HEAD).Trim()) $(git log -1 --format=%cs)"
Set-Content -Path (Join-Path $simu "moteur_version.txt") -Value $version -Encoding UTF8
Ecrire "Mise à jour réussie : moteur $version, contrôles OK."
exit 0
