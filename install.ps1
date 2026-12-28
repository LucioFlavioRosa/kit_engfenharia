[CmdletBinding()]
param(
    [switch] $Dependencies,
    [switch] $DryRun,
    [ValidateSet("install","rollback","uninstall")][string] $Action = "install",
    [string] $Prefix,
    [string] $Wheelhouse
)
$ErrorActionPreference = "Stop"
$Options = @("-I", (Join-Path $PSScriptRoot 'workstation/bootstrap.py'), "--action", $Action)
if ($DryRun) { $Options += "--dry-run" }
if ($Prefix) { $Options += @("--prefix", $Prefix) }
if ($Wheelhouse) { $Options += @("--wheelhouse", $Wheelhouse) }

function Find-KitPython {
    foreach ($Candidate in @("py","python3","python")) {
        if (Get-Command $Candidate -CommandType Application -ErrorAction SilentlyContinue) {
            $PythonOptions = @()
            if ($Candidate -eq "py") { $PythonOptions = @("-3") }
            & $Candidate @PythonOptions -I -c "import sys,venv; assert sys.version_info >= (3,11)" 2>$null
            if ($LASTEXITCODE -eq 0) {
                & $Candidate @PythonOptions @Options
                exit $LASTEXITCODE
            }
        }
    }
}

Find-KitPython
if ($Dependencies -and -not $DryRun) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id Python.Python.3.12 --exact --scope user
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $env:Path = [Environment]::GetEnvironmentVariable("Path","User") + ";" + $env:Path
        Find-KitPython
    }
}
throw "Python 3.11+ com venv ausente. Autorize -Dependencies para usar WinGet ou reabra o terminal e repita."
