param([switch]$MeasureDesktop)
$ErrorActionPreference = 'Stop'
$repo = 'Pebin-Joseph/ComplexityLens'
$testRoot = Join-Path $env:RUNNER_TEMP 'complexitylens-benchmark'
$appDir = Join-Path $env:LOCALAPPDATA 'Programs/ComplexityLens'
$registration = 'HKCU:/Software/Microsoft/Windows/CurrentVersion/Uninstall/ComplexityLens'
if ((Test-Path $appDir) -or (Test-Path $registration)) {
    throw 'Run this benchmark on a Windows VM without ComplexityLens installed.'
}
New-Item -ItemType Directory $testRoot -Force | Out-Null
$metadata = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor
$results = [ordered]@{
    windows = $metadata.Caption
    build = $metadata.BuildNumber
    cpu = $cpu.Name
    logicalProcessors = $cpu.NumberOfLogicalProcessors
    lifecycle = @()
    measurements = @()
}
$port = 39650
foreach ($version in 'v1.0.0', 'v1.1.0') {
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/tags/$version"
    $asset = $release.assets | Where-Object name -eq 'ComplexityLens-Setup-x64.exe'
    $setup = Join-Path $testRoot "$version.exe"
    Invoke-WebRequest $asset.browser_download_url -OutFile $setup
    if ('sha256:' + (Get-FileHash $setup).Hash.ToLowerInvariant() -ne $asset.digest) {
        throw "Installer checksum mismatch for $version."
    }
    $install = Start-Process $setup -ArgumentList '/S' -Wait -PassThru
    if ($install.ExitCode -ne 0 -or !(Test-Path "$appDir/ComplexityLens.exe")) {
        throw "Installation failed for $version."
    }
    try {
        $smoke = Start-Process "$appDir/ComplexityLens.exe" -ArgumentList '--verify-model' -Wait -PassThru
        if ($smoke.ExitCode -ne 0) { throw "Installed model smoke test failed for $version." }
        Write-Host "$version installed model smoke test passed."
        if ($MeasureDesktop) {
          foreach ($trial in 1..3) {
            $port++
            $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = "--remote-debugging-port=$port"
            $profile = Join-Path $testRoot "$version-$trial"
            $entry = node "$PSScriptRoot/measure-desktop.cjs" "$appDir/ComplexityLens.exe" $profile $port
            if ($LASTEXITCODE) { throw "Desktop measurement unavailable for $version." }
            $result = $entry | ConvertFrom-Json
            $result | Add-Member -NotePropertyName version -NotePropertyValue $version
            $results.measurements += $result
            $results | ConvertTo-Json -Depth 5 | Set-Content benchmark-results.json
            $entry
          }
        }
    } finally {
        if ($MeasureDesktop) { Remove-Item Env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS -ErrorAction SilentlyContinue }
        $remove = Start-Process "$appDir/Uninstall.exe" -ArgumentList '/S' -Wait -PassThru
        if ($remove.ExitCode -or (Test-Path "$appDir/ComplexityLens.exe") -or (Test-Path $registration)) {
            throw "Uninstall failed for $version."
        }
    }
    $results.lifecycle += @{ version = $version; install = 'pass'; model = 'pass'; uninstall = 'pass' }
    $results | ConvertTo-Json -Depth 5 | Set-Content benchmark-results.json
    Write-Host "$version install, model and uninstall checks passed."
}
