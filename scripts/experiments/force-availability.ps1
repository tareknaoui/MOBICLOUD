# ============================================================================
# force-availability.ps1
# ----------------------------------------------------------------------------
# Paliers de parite sur le banc (reponse a R1-5).
#
# Sur 7 telephones toujours allumes, la disponibilite observee reste haute et la
# parite au minimum. Ce script impose, sur le telephone qui envoie, la
# disponibilite que ParityPolicy recoit pour chaque hote. Build DEBUG seulement ;
# le forcage est en memoire et disparait au redemarrage de l'application.
#
# PALIERS ATTENDUS (1 emetteur, 6 hotes, cible 0,999, k = 2) :
#   -Default 0.99 -> m = 1     -Default 0.95 -> m = 2
#   -Default 0.90 -> m = 3     -Default 0.80 -> m = 4, cible non atteinte
# La parite choisie est la colonne n de measurements.csv (n = nombre de fragments
# de parite).
#
# USAGE
#   .\scripts\experiments\force-availability.ps1 -Serial SERIAL -Default 0.95
#   .\scripts\experiments\force-availability.ps1 -Serial SERIAL -PerNode "3f2a9c01=0.6,a487f978=0.95" -Default 0.99
#   .\scripts\experiments\force-availability.ps1 -Serial SERIAL -Clear
# Puis lancer la campagne avec run-experiment.ps1 (k = 2), un label par palier.
# ============================================================================
param(
    [Parameter(Mandatory = $true)][string]$Serial,
    [string]$Default = "",
    [string]$PerNode = "",
    [switch]$Clear,
    [string]$Package = "com.mobicloud"
)
$ErrorActionPreference = "Stop"

$receiver = "$Package/com.mobicloud.data.instrumentation.ExperimentCommandReceiver"

if ($Clear) {
    adb -s $Serial shell am broadcast -n $receiver -a com.mobicloud.action.CLEAR_AVAILABILITY | Out-Null
} else {
    if ($Default -eq "" -and $PerNode -eq "") { throw "Donner -Default et/ou -PerNode, ou -Clear." }
    $cmd = @("shell", "am", "broadcast", "-n", $receiver, "-a", "com.mobicloud.action.FORCE_AVAILABILITY")
    if ($PerNode -ne "") { $cmd += @("--es", "availability", "'$PerNode'") }
    if ($Default -ne "") { $cmd += @("--es", "default", $Default) }
    adb -s $Serial @cmd | Out-Null
}

# Confirmation : ligne AVAILABILITY du journal (FORCED, CLEARED, ERROR ou refus hors debug)
Start-Sleep -Milliseconds 500
# Pas de "logcat -s" : le tag contient ':' et logcat le lirait comme un niveau de log.
adb -s $Serial logcat -d | Select-String "MobiCloud:EXP.*AVAILABILITY" | Select-Object -Last 1
