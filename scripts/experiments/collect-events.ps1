# ============================================================================
# collect-events.ps1
# ----------------------------------------------------------------------------
# Mesure du gossip sur le banc : trafic et convergence (reponse a R2-6 / R2-4).
#
# CE QUE LE SCRIPT FAIT
# 1. Mesure le decalage d'horloge entre le PC et chaque telephone (offsets.csv)
# 2. Note le debut de la fenetre de mesure, attend -DurationS secondes
#    (pendant ce temps : uploads avec run-experiment.ps1 dans un autre terminal,
#    ou depuis l'application), puis note la fin (window.csv)
# 3. Recupere events.csv (et events.1.csv apres rotation) de chaque telephone
# 4. Lance analyze-gossip.py
#
# Le journal contient une ligne GOSSIP_TRAFFIC par minute et par telephone, une
# ligne DHT_ENTRY_CREATED a l'origine de chaque entree, et une ligne
# DHT_ENTRY_LEARNED sur chaque telephone qui l'apprend par le gossip.
#
# USAGE
#   .\scripts\experiments\collect-events.ps1 -DurationS 1800
#   .\scripts\experiments\collect-events.ps1 -DurationS 600 -Devices SERIAL1,SERIAL2,SERIAL3
# ============================================================================
param(
    [int]$DurationS = 1800,
    [string[]]$Devices = @(),
    [string]$OutDir = "measurements\gossip",
    [string]$Package = "com.mobicloud"
)
$ErrorActionPreference = "Stop"
$RemoteDir = "/sdcard/Android/data/$Package/files/measurements"

function Get-HostEpochMs { [long]([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()) }

$connected = @(& adb devices | Select-String -Pattern "\tdevice$" | ForEach-Object { ($_ -split "\t")[0] })
if ($Devices.Count -eq 0) { $Devices = $connected }
foreach ($d in $Devices) { if ($connected -notcontains $d) { throw "Telephone $d non connecte (adb devices)." } }
if ($Devices.Count -lt 2) { throw "Il faut au moins 2 telephones." }
Write-Host "Telephones : $($Devices -join ', ')"

$runId = Get-Date -Format "yyyyMMdd-HHmmss"
$dir = Join-Path $OutDir $runId
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# --- Horloges (resolution 1 s) ----------------------------------------------
$offsets = @("serial,offset_ms")
foreach ($s in $Devices) {
    $before = Get-HostEpochMs
    $deviceS = [long]((& adb -s $s shell date +%s).Trim())
    $after = Get-HostEpochMs
    $offsets += "$s,$($deviceS * 1000 - [long](($before + $after) / 2))"
}
$offsets | Set-Content -Encoding utf8 (Join-Path $dir "offsets.csv")

# --- Fenetre de mesure -------------------------------------------------------
$start = Get-HostEpochMs
Write-Host "Fenetre de mesure : $DurationS s (fin vers $((Get-Date).AddSeconds($DurationS).ToString('HH:mm:ss')))"
Write-Host "Lancer les uploads maintenant (run-experiment.ps1 ou application)."
Start-Sleep -Seconds $DurationS
# Une minute de plus : la derniere fenetre GOSSIP_TRAFFIC est ecrite au tour suivant.
Start-Sleep -Seconds 65
$end = Get-HostEpochMs
@("start_ms,end_ms", "$start,$end") | Set-Content -Encoding utf8 (Join-Path $dir "window.csv")

# --- Journaux ----------------------------------------------------------------
foreach ($s in $Devices) {
    $safe = $s -replace '[^A-Za-z0-9]', '_'
    & adb -s $s pull "$RemoteDir/events.csv" (Join-Path $dir "events_$safe.csv") 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Host "Pas de journal sur $s (application pas a jour ?)" -ForegroundColor Yellow }
    & adb -s $s pull "$RemoteDir/events.1.csv" (Join-Path $dir "events_${safe}__1.csv") 2>$null | Out-Null
}
Write-Host "Resultats : $dir"
python (Join-Path $PSScriptRoot "analyze-gossip.py") $dir
