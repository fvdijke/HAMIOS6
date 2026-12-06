# HAMIOS 6 - lokaal gebouwde HAMIOS6.exe aan de release in fvdijke/HAMIOS toevoegen.
#
# Gebruik (in de repo, na het bouwen van de EXE zoals altijd):
#   powershell -ExecutionPolicy Bypass -File packaging\windows\release_windows.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\windows\release_windows.ps1 -Exe dist\HAMIOS6.exe -Notes notes.md
#
# - tag = "v<VERSION>" (of "v<VERSION>-<CHANNEL>" bij een testversie) uit modules/version.py, of -Tag
# - bestaat de release nog niet (CI nog bezig), dan wordt hij als concept gemaakt
# - uploadt HAMIOS6.exe (overschrijft een eerdere upload van dezelfde release)
# - -Notes: release notes uit een bestand zetten (anders blijven ze zoals ze zijn)
# - publiceert de release zodra alle vijf de bestanden er zijn; anders blijft hij
#   concept en publiceert de CI-workflow hem straks (wie als laatste klaar is)
#
# Nodig: GitHub CLI (winget install GitHub.cli) en `gh auth login`.
param(
    [string]$Exe = "dist\HAMIOS6.exe",
    [string]$Tag = "",
    [string]$Notes = "",
    [string]$Repo = "fvdijke/HAMIOS"
)
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")

$versionPy = Get-Content (Join-Path $root "modules\version.py") -Raw
$version = [regex]::Match($versionPy, '(?m)^VERSION\s*=\s*"([^"]+)"').Groups[1].Value
$channel = [regex]::Match($versionPy, '(?m)^CHANNEL\s*=\s*"([^"]*)"').Groups[1].Value
if (-not $Tag) { $Tag = if ($channel) { "v$version-$channel" } else { "v$version" } }

$exePath = if ([IO.Path]::IsPathRooted($Exe)) { $Exe } else { Join-Path $root $Exe }
if (-not (Test-Path $exePath)) { throw "EXE niet gevonden: $exePath" }
if ((Split-Path $exePath -Leaf) -ne "HAMIOS6.exe") { throw "Het bestand moet HAMIOS6.exe heten (links en tellers rekenen daarop)" }

Write-Host "Release $Tag in $Repo  (versie $version)"
# Windows PowerShell 5.1 maakt van stderr van een programma een fout; met "Stop" zou
# "release not found" het script afbreken. Hier is dat juist een verwacht antwoord.
$ErrorActionPreference = "Continue"
gh release view $Tag -R $Repo 2>&1 | Out-Null
$exists = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = "Stop"
if (-not $exists) {
    Write-Host "Release bestaat nog niet: concept maken"
    $title = ("HAMIOS $version $channel").Trim()
    if ($Tag -eq "v$version") {
        gh release create $Tag -R $Repo --draft --title $title --notes "$title - release notes volgen."
    } else {
        gh release create $Tag -R $Repo --draft --prerelease --title $title --notes "$title - release notes volgen."
    }
    if ($LASTEXITCODE -ne 0) { throw "gh release create mislukt" }
}
if ($Notes) {
    gh release edit $Tag -R $Repo --notes-file $Notes
    if ($LASTEXITCODE -ne 0) { throw "release notes zetten mislukt" }
}

gh release upload $Tag -R $Repo --clobber $exePath
if ($LASTEXITCODE -ne 0) { throw "upload mislukt" }
Write-Host "HAMIOS6.exe geupload"

$want = @("HAMIOS6.exe", "HAMIOS6-macOS-arm64.dmg", "HAMIOS6-macOS-intel.dmg",
          "HAMIOS6-linux-x86_64.AppImage", "HAMIOS6-linux-arm64.AppImage")
$have = gh release view $Tag -R $Repo --json assets --jq ".assets[].name"
$missing = $want | Where-Object { $have -notcontains $_ }
if ($missing) {
    Write-Host "Release blijft concept; CI is nog bezig met: $($missing -join ', ')"
    Write-Host "CI publiceert de release zodra die klaar is."
} else {
    if ($Tag -eq "v$version") { gh release edit $Tag -R $Repo --draft=false --latest }
    else { gh release edit $Tag -R $Repo --draft=false }
    Write-Host "Alle vijf de bestanden staan erin: release $Tag gepubliceerd"
}
