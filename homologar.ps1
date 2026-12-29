[CmdletBinding()]
param(
    [ValidateSet("auto","3.12","3.11")][string] $PythonVersion = "auto",
    [switch] $Docker,
    [switch] $Index,
    [string] $OutputDirectory
)
$ErrorActionPreference = "Stop"
if ($PSVersionTable.PSVersion.Major -lt 7) { throw "Use PowerShell 7 (pwsh)." }
$PSNativeCommandUseErrorActionPreference = $false
$Packages = Join-Path $PSScriptRoot "pacotes"
$Manifest = Get-Content -LiteralPath (Join-Path $Packages "manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json -AsHashtable
$Versions = if ($PythonVersion -eq "auto") { @("3.12","3.11") } else { @($PythonVersion) }
if (!$OutputDirectory) {
    $OutputDirectory = Join-Path $PSScriptRoot ("resultado-" + (Get-Date -Format "yyyyMMdd-HHmmss-fff"))
}
if (Test-Path -LiteralPath $OutputDirectory) { throw "Escolha uma pasta nova para os resultados." }
$Script = Join-Path $PSScriptRoot "workstation/homologate.py"
foreach ($Version in $Versions) {
    $File = "kit-" + $Version + ".zip"
    if (!$Manifest.ContainsKey($File)) { continue }
    $Bundle = Join-Path $Packages $File
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Bundle).Hash -ne $Manifest[$File]) {
        throw "Integridade invalida. Obtenha novamente o arquivo aprovado."
    }
    foreach ($Candidate in @("py","python","python3")) {
        $Command = Get-Command $Candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (!$Command -or ($Candidate -eq "py" -and !$IsWindows) -or $Command.Source -like "*\Microsoft\WindowsApps\python*.exe") { continue }
        $Options = @()
        if ($Candidate -eq "py") { $Options += "-$Version" }
        $Options += @("-I","-X","utf8")
        & $Command.Source @Options -c "import sys,platform,venv; sys.exit(0 if '.'.join(map(str,sys.version_info[:2]))==sys.argv[1] and (sys.platform!='win32' or platform.machine().lower() in ('amd64','x86_64') and sys.maxsize>2**32) else 1)" $Version 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
        $Options += @($Script,$Bundle,$OutputDirectory)
        if ($Docker) { $Options += "--docker" }
        if ($Index) { $Options += "--index" }
        & $Command.Source @Options
        exit $LASTEXITCODE
    }
}
throw "Use Python 3.12 ou 3.11 x64 com venv e Git no PATH. Nenhum programa foi instalado globalmente."
