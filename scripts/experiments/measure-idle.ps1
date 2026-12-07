# ============================================================================
# measure-idle.ps1
# ----------------------------------------------------------------------------
# Cout energetique de fond du protocole (gossip, heartbeats, relais) : R2-8.
#
# CE QUE LE SCRIPT FAIT (sur UN telephone, membre du cluster, PAS le super-peer)
# 1. Fenetre 1 : -Minutes min, cluster forme, AUCUN transfert (label idle_cluster)
# 2. Fenetre 2 : service MobiCloud arrete (« application fermee »), -Minutes min
#    (label idle_app_off), puis le service est redemarre automatiquement
# 3. Recupere measurements.csv et affiche la difference de courant moyen
#
# La difference fenetre 1 - fenetre 2 = cout du protocole au repos. Les deux
# fenetres sont mesurees par le meme instrument (echantillonnage batterie dans
# l'application), dont le cout propre s'annule dans la difference.
#
# CONDITIONS
# - Telephone DEBRANCHE, en debogage sans fil (adb connect <ip>:<port>).
# - Ecran allume a luminosite fixe ou eteint, mais identique pour les 2 fenetres.
# - Aucun upload sur le cluster pendant la mesure (ne pas la lancer en meme temps
#   que run-experiment.ps1 ou collect-events.ps1).
#
# USAGE
#   .\scripts\experiments\measure-idle.ps1 -Serial 192.168.1.20:5555 -Minutes 20
# ============================================================================

param(
    [Parameter(Mandatory = $true)][string]$Serial,
    [int]$Minutes = 20,
    [string]$OutDir = "measurements",
    [string]$Package = "com.mobicloud"
)

$ErrorActionPreference = "Stop"
$Receiver = "$Package/com.mobicloud.data.instrumentation.ExperimentCommandReceiver"
$RemoteCsv = "/sdcard/Android/data/$Package/files/measurements/measurements.csv"

$battery = (& adb -s $Serial shell dumpsys battery) -join "`n"
if ($battery -match "(AC|USB|Wireless) powered: true") {
    throw "Le telephone est en charge : debrancher le cable et passer en debogage sans fil."
}

function Invoke-Idle {
    param([string]$Label, [bool]$StopService)
    $stop = if ($StopService) { "true" } else { "false" }
    & adb -s $Serial logcat -c | Out-Null
    & adb -s $Serial shell am broadcast -n $Receiver -a com.mobicloud.action.MEASURE_IDLE `
        --es label $Label --ei duration_s ($Minutes * 60) --ez stop_service $stop | Out-Null
    Write-Host "[$(Get-Date -Format HH:mm:ss)] Fenetre $Label : $Minutes min (service arrete : $stop)"
    $limit = (Get-Date).AddMinutes($Minutes + 5)
    $shown = 0
    while ((Get-Date) -lt $limit) {
        Start-Sleep -Seconds 15
        $lines = @(& adb -s $Serial logcat -d -v time | Where-Object { $_ -match "MobiCloud:EXP" })
        for ($i = $shown; $i -lt $lines.Count; $i++) {
            Write-Host $lines[$i]
            if ($lines[$i] -match "IDLE $Label (DONE|ERROR|STOPPED|BUSY)") { return }
        }
        $shown = $lines.Count
    }
    Write-Host "Fenetre $Label sans fin signalee" -ForegroundColor Yellow
}

Invoke-Idle "idle_cluster" $false
Invoke-Idle "idle_app_off" $true

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$safe = $Serial -replace '[^A-Za-z0-9]', '_'
$local = Join-Path $OutDir "$safe`_measurements.csv"
& adb -s $Serial pull $RemoteCsv $local | Out-Null

$rows = Import-Csv $local | Where-Object { $_.operation -eq "IDLE" }
$on = $rows | Where-Object { $_.label -eq "idle_cluster" } | Select-Object -Last 1
$off = $rows | Where-Object { $_.label -eq "idle_app_off" } | Select-Object -Last 1
if ($on -and $off -and $on.avg_current_ma -and $off.avg_current_ma) {
    $delta = [double]$on.avg_current_ma - [double]$off.avg_current_ma
    Write-Host ""
    Write-Host ("Courant moyen : cluster forme {0} mA, application arretee {1} mA" -f $on.avg_current_ma, $off.avg_current_ma)
    Write-Host ("Cout de fond du protocole : {0:N1} mA ({1} J sur {2} min contre {3} J)" -f $delta,
        ([double]$on.energy_mj / 1000).ToString("N1"), $Minutes, ([double]$off.energy_mj / 1000).ToString("N1"))
}
Write-Host "CSV : $local"
