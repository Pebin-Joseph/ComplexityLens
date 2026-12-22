param([string]$Compiler = 'makensis.exe')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $root = (Resolve-Path 'dist/ComplexityLens').Path
    $bootstrap = 'build/MicrosoftEdgeWebview2Setup.exe'
    if (!(Test-Path $bootstrap)) {
        Invoke-WebRequest 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $bootstrap
    }
    $signature = Get-AuthenticodeSignature $bootstrap
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike 'CN=Microsoft Corporation,*') {
        throw 'Could not verify the Microsoft WebView2 installer.'
    }
    $manifest = Get-ChildItem $root -Recurse -Force | Sort-Object FullName -Descending | ForEach-Object {
        $operation = if ($_.PSIsContainer) { 'RMDir' } else { 'Delete' }
        $operation + ' "$INSTDIR' + $_.FullName.Substring($root.Length) + '"'
    }
    $manifest | Set-Content 'build/uninstall-files.nsh' -Encoding UTF8
    & $Compiler /V2 setup.nsi
    if ($LASTEXITCODE -ne 0) { throw 'Setup compilation failed.' }
} finally {
    Pop-Location
}
