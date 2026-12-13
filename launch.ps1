param(
    [string]$PythonPath,
    [switch]$NoBrowser,
    [int]$Port = 8765
)

$ErrorActionPreference = 'Stop'
$projectDirectory = $PSScriptRoot
Set-Location -LiteralPath $projectDirectory
$env:PYTHONDONTWRITEBYTECODE = '1'

function Test-ProjectPython([string]$Executable, [string[]]$Prefix) {
    if (!$Executable) { return $false }
    try {
        & $Executable @Prefix -c 'import sys; sys.exit(not (sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32))' 2>$null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

$pythonPrefix = @()
if ($PythonPath) {
    if (!(Test-ProjectPython $PythonPath @())) { throw 'The supplied Python path must point to 64-bit Python 3.12.' }
} else {
    $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pyLauncher -and (Test-ProjectPython $pyLauncher.Source @('-3.12'))) {
        $PythonPath = $pyLauncher.Source
        $pythonPrefix = @('-3.12')
    } elseif ($pythonCommand -and $pythonCommand.Source -notlike '*\Microsoft\WindowsApps\python.exe' -and (Test-ProjectPython $pythonCommand.Source @())) {
        $PythonPath = $pythonCommand.Source
    } else {
        $runtimeApp = Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object Version -Descending | Select-Object -First 1
        if ($runtimeApp) {
            $runtimePython = Join-Path $runtimeApp.InstallLocation 'dependencies\python\python.exe'
            if ((Test-Path -LiteralPath $runtimePython) -and (Test-ProjectPython $runtimePython @())) {
                $PythonPath = $runtimePython
            }
        }
        if (!$PythonPath) {
            $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
            if ($nodeCommand -and $nodeCommand.Source -like '*\OpenAI.CodexPrimaryRuntime*\dependencies\node\bin\node.exe') {
                $runtimeRoot = Split-Path (Split-Path (Split-Path $nodeCommand.Source))
                $runtimePython = Join-Path $runtimeRoot 'python\python.exe'
                if (Test-ProjectPython $runtimePython @()) { $PythonPath = $runtimePython }
            }
        }
    }
}
if (!$PythonPath) { throw 'Install 64-bit Python 3.12 from python.org, then open Start ComplexityLens again.' }

$dependencyDirectory = Join-Path $projectDirectory '.runtime'
$wheelDirectory = Join-Path $projectDirectory 'wheels'
$env:PYTHONPATH = $dependencyDirectory
$packagesReady = $false
try {
    $installedVersions = & $PythonPath @pythonPrefix -c 'import numpy, onnxruntime, tokenizers; print(numpy.__version__, onnxruntime.__version__, tokenizers.__version__)' 2>$null
    $packagesReady = $installedVersions -eq '2.5.5 1.24.4 0.22.2'
} catch {
    $packagesReady = $false
}
if (!$packagesReady) {
    Write-Host 'Installing local Python dependencies. This runs once and uses the bundled wheels.'
    & $PythonPath @pythonPrefix -m pip install --disable-pip-version-check --no-index --no-cache-dir --upgrade --find-links $wheelDirectory --target $dependencyDirectory -r (Join-Path $projectDirectory 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Offline dependency installation failed. See the setup section in README.md.' }
}

$appOptions = @('--port', $Port)
if (!$NoBrowser) { $appOptions += '--open' }
& $PythonPath @pythonPrefix (Join-Path $projectDirectory 'app.py') @appOptions
exit $LASTEXITCODE
