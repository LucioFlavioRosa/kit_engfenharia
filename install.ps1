[CmdletBinding()]
param(
    [switch] $Dependencies,
    [switch] $DryRun,
    [ValidateSet("install","rollback","uninstall")][string] $Action = "install",
    [string] $Prefix,
    [string] $Wheelhouse
)
$ErrorActionPreference = "Stop"
# Mantenha esta mensagem em ASCII para o Windows PowerShell 5.1.
if ($PSVersionTable.PSVersion.Major -lt 7) {
    throw "Este instalador requer PowerShell 7 ou superior. Abra o pwsh e repita o comando. Se ele nao estiver disponivel, solicite o PowerShell 7 ou use a versao portatil aprovada."
}
$Marker = Join-Path $PSScriptRoot 'python-version.txt'
$Required = "any"
$Preferred = "3.12"
if (Test-Path -LiteralPath $Marker -PathType Leaf) {
    $Required = (Get-Content -LiteralPath $Marker -Raw -Encoding ascii).Trim()
    if ($Required -notmatch '^3\.(1[1-9]|[2-9][0-9])$') {
        throw "Versao de Python do pacote invalida."
    }
    $Preferred = $Required
}
$Options = @("-I", "-X", "utf8", (Join-Path $PSScriptRoot 'workstation/bootstrap.py'), "--action", $Action)
if ($DryRun) { $Options += "--dry-run" }
if ($Prefix) { $Options += @("--prefix", $Prefix) }
if ($Wheelhouse) { $Options += @("--wheelhouse", $Wheelhouse) }

$Multi = Test-Path -LiteralPath (Join-Path $PSScriptRoot 'plataformas.json') -PathType Leaf

function Find-KitPython {
    $Versions = if ($Multi) { @("3.12","3.11") } else { @($Required) }
    foreach ($Wanted in $Versions) {
        $Candidates = @("python","py","python3")
        if ($Wanted -ne "any") { $Candidates = @("python$Wanted") + $Candidates }
        foreach ($Candidate in $Candidates) {
            $Exe = Get-Command $Candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $Exe) { continue }
            $PythonOptions = @()
            if ($Candidate -eq "py") {
                $PythonOptions = if ($Wanted -eq "any") { "-3" } else { "-$Wanted" }
            }
            & $Exe.Source @PythonOptions -I -c "import sys,venv; v=sys.version_info; sys.exit(not (v >= (3,11) and sys.argv[1] in ('any', f'{v.major}.{v.minor}')))" $Wanted 2>$null
            if ($LASTEXITCODE -ne 0) { continue }
            if ($Multi) {
                & $Exe.Source @PythonOptions -I -X utf8 (Join-Path $PSScriptRoot 'workstation/bootstrap.py') --check-runtime
                if ($LASTEXITCODE -ne 0) { continue }
            }
            & $Exe.Source @PythonOptions @Options
            exit $LASTEXITCODE
        }
    }
}

Find-KitPython
if ($Dependencies -and -not $DryRun) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id "Python.Python.$Preferred" --exact --scope user
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $env:Path = [Environment]::GetEnvironmentVariable("Path","User") + ";" + $env:Path
        Find-KitPython
    }
}
if ($Multi) { throw "Selecione um Python 3.12 ou 3.11 de 64 bits com venv compativel com o pacote." }
if ($Required -ne "any") {
    throw "O pacote requer Python $Required com venv. Selecione essa versao ou use um ZIP compativel."
}
throw "Python 3.11+ com venv ausente. Autorize -Dependencies para usar WinGet ou reabra o terminal e repita."
