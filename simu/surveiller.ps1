# Tâche Windows « pokemon-bdd simulations », toutes les 15 min.
# Lance les matchups pas encore simulés (simuler.py saute ce qui est fait), en priorité basse
# pour ne pas gêner le PC. Un verrou empêche deux passages en même temps.
# Journal : data\logs\simu_AAAA-MM-JJ.log
$simu   = Split-Path -Parent $MyInvocation.MyCommand.Path
$racine = Split-Path -Parent $simu
$logs   = Join-Path $racine "data\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$journal = Join-Path $logs "simu_$(Get-Date -Format yyyy-MM-dd).log"
$verrou  = Join-Path $simu "resultats\en_cours.lock"
New-Item -ItemType Directory -Force (Split-Path $verrou) | Out-Null

# Verrou : il contient le numéro du processus qui simule. Si ce processus tourne encore, on ne fait rien ;
# sinon (PC éteint ou redémarré en plein passage), le verrou est abandonné et on reprend.
if (Test-Path $verrou) {
    # Verrou valable seulement si son processus tourne encore ET si les résultats ont bougé depuis moins d'1 h
    # (sinon : PC mis en veille, processus mort ou numéro réattribué -> verrou abandonné, on reprend)
    $contenu  = (Get-Content $verrou -ErrorAction SilentlyContinue | Select-Object -First 1)
    $resultat = Join-Path $simu "resultats\simulations.json"
    $dernier  = (Get-Item $verrou).LastWriteTime
    if (Test-Path $resultat) { $t = (Get-Item $resultat).LastWriteTime; if ($t -gt $dernier) { $dernier = $t } }
    $vivant = ($contenu -match '^\d+$') -and [bool](Get-Process -Id ([int]$contenu) -ErrorAction SilentlyContinue)
    if ($vivant -and $dernier -gt (Get-Date).AddMinutes(-60)) { exit 0 }
    Remove-Item $verrou -Force
}
Set-Content -Path $verrou -Value $PID
$env:PYTHONIOENCODING = "utf-8"   # accents lisibles dans le journal
try {
    # 1) mes listes contre la méta et mon libre  2) tournoi de la méta (quel deck est le meilleur en théorie)
    foreach ($passe in @(@("--adv", "tout"), @("--tournoi"))) {
        $args_py = @("-u", "`"$simu\simuler.py`"") + $passe + @("--num", "500")
        $p = Start-Process -FilePath "py" -ArgumentList $args_py -WorkingDirectory $racine -NoNewWindow -PassThru `
             -RedirectStandardOutput "$journal.tmp" -RedirectStandardError "$journal.err"
        try { $p.PriorityClass = "BelowNormal" } catch {}
        $p.WaitForExit()
        $sortie = Get-Content "$journal.tmp", "$journal.err" -Encoding UTF8 -ErrorAction SilentlyContinue |
                  Where-Object { $_ -match "\] |INDICATEUR|CLASSEMENT|pondéré|pire|^ ?\d+\. |ÉCHEC|introuvable|Error" }
        if ($sortie) { Add-Content -Path $journal -Value ("--- " + (Get-Date -Format "HH:mm") + " " + ($passe -join " ")) -Encoding UTF8
                       Add-Content -Path $journal -Value $sortie -Encoding UTF8 }
    }
} finally {
    Remove-Item $verrou, "$journal.tmp", "$journal.err" -Force -ErrorAction SilentlyContinue
}
