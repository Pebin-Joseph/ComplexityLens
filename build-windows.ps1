param(
    [string]$Python = 'python',
    [string]$BuildDirectory = (Join-Path $PSScriptRoot 'build'),
    [string]$DistDirectory = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $options = @(
        '--noconfirm', '--windowed', '--onedir', '--name', 'ComplexityLens',
        '--distpath', $DistDirectory, '--workpath', $BuildDirectory, '--specpath', $BuildDirectory,
        '--icon', (Join-Path $PSScriptRoot 'static/complexitylens.ico'),
        '--hidden-import', 'webview.platforms.winforms',
        '--hidden-import', 'webview.platforms.edgechromium',
        '--add-data', ($PSScriptRoot + '/static;static'),
        '--add-data', ($PSScriptRoot + '/models;models'),
        (Join-Path $PSScriptRoot 'desktop.py')
    )
    & $Python -m PyInstaller @options
    if ($LASTEXITCODE -ne 0) { throw 'ComplexityLens packaging failed.' }
} finally {
    Pop-Location
}
